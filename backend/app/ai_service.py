"""Compatibilidade com amostras antigas; geração só usa snapshots oficiais completos."""


def analisar_risco_com_ia(nome_pais, relatorio_bruto):
    return {"risk_score": 0, "theme": "gray", "label": "Interpretação indisponível",
            "analysis": "Este país usa uma amostra antiga. Faça uma coleta oficial completa para gerar um resumo atualizado da base."}
