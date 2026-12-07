"""Rotas HTTP e validação dos dados recebidos pela API."""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator
from .retrieval import retrieve
from .grounded_answers import answer_question
from .conversation_context import checked_history
from fastapi.middleware.cors import CORSMiddleware

from .ai_service import analisar_risco_com_ia
from .config import cors_origins
from .destinations import find_destination, load_destinations
from .report_summary import summarize_report
from .news import load_news
from .weather import get_weather
from .us_advisories import combined_report

app = FastAPI(
    title="Unusual Ads API",
    description="Consulta de destinos, documentos oficiais, resumos, notícias e previsão do tempo.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(), allow_credentials=False,
    allow_methods=["*"], allow_headers=["*"],
)


@app.get("/api/news")
def get_news():
    return load_news()


@app.get("/api/destinations")
def get_all_destinations():
    return [{key: item.get(key) for key in (
        "country", "display_name", "search_names", "data_kind", "daily_cost_usd", "tier",
        "freshness", "last_update_failed", "country_slug", "coverage_status", "coverage_note"
    )} for item in load_destinations()]


@app.get("/api/v1/destination/{country_name}")
def get_destination_analysis(country_name: str):
    item = find_destination(country_name)
    if item is None:
        raise HTTPException(status_code=404, detail="Destino não encontrado na base local.")
    # Consultar o destino apenas lê a base local; a geração ocorre na rota /summary.
    if item["official_report"] is None:
        item["ai_safety"] = analisar_risco_com_ia(item["country"], item.get("summary", ""))
    return item


@app.post("/api/v1/destination/{country_name}/summary")
def get_destination_summary(country_name: str):
    item = find_destination(country_name)
    if item is None:
        raise HTTPException(status_code=404, detail="Destino não encontrado na base local.")
    if item["official_report"] is None:
        return {"status": "unavailable", "message": "Faça uma coleta oficial completa para este país antes de gerar o resumo."}
    return summarize_report(combined_report(item))


@app.get("/api/v1/destination/{country_name}/weather")
def destination_weather(country_name: str):
    item = find_destination(country_name)
    if item is None:
        raise HTTPException(status_code=404, detail="Destino não encontrado na base local.")
    return get_weather(item.get("country_slug"))


class RetrievalQuestion(BaseModel):
    question: str = Field(min_length=3, max_length=600, strict=True)
    top_k: int = Field(default=4, ge=1, le=8, strict=True)

    @field_validator("question")
    @classmethod
    def valid_question(cls, value):
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Informe uma pergunta com pelo menos 3 caracteres.")
        return value


@app.post("/api/v1/destination/{country_name}/retrieve")
def retrieve_destination_sources(country_name: str, body: RetrievalQuestion):
    country = find_destination(country_name)
    if country is None:
        raise HTTPException(status_code=404, detail="Destino não encontrado na base local.")
    return retrieve(country, body.question, body.top_k)


class ChatTurn(BaseModel):
    country_slug: str = Field(min_length=1, max_length=80, strict=True)
    question: str = Field(min_length=1, max_length=600, strict=True)
    reply: str = Field(min_length=1, max_length=1600, strict=True)
    follow_up: str = Field(default='', max_length=220, strict=True)


class ChatQuestion(RetrievalQuestion):
    question: str = Field(min_length=2, max_length=600, strict=True)
    provider_consent: bool = Field(strict=True)
    history: list[ChatTurn] = Field(default_factory=list, max_length=3)

    @field_validator("question")
    @classmethod
    def valid_question(cls, value):
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Escreva uma mensagem com pelo menos 2 caracteres.")
        return value

    @field_validator("provider_consent")
    @classmethod
    def requires_provider_notice(cls, value):
        if value is not True:
            raise ValueError("Confirme a ciência do envio da pergunta e dos trechos ao provedor.")
        return value


@app.post("/api/v1/destination/{country_name}/chat")
def destination_chat(country_name: str, body: ChatQuestion):
    country = find_destination(country_name)
    if country is None:
        raise HTTPException(status_code=404, detail="Destino não encontrado na base local.")
    # Ciência declarada pelo cliente; não é autenticação ou registro de aceite.
    try:
        history = checked_history([turn.model_dump() for turn in body.history], country.get('country_slug'))
    except ValueError:
        raise HTTPException(status_code=422, detail="O contexto precisa pertencer ao país selecionado e respeitar os limites de tamanho.")
    return answer_question(country, body.question, body.top_k, conversation=history)


@app.get("/api/v1/destination/{country_name}/chat-info")
def destination_chat_info(country_name: str):
    country = find_destination(country_name)
    if country is None:
        raise HTTPException(status_code=404, detail="Destino não encontrado na base local.")
    from .chat_diagnostics import chat_info
    return chat_info(country)
