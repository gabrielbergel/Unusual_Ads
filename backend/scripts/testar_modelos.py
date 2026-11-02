"""Consulta explícita de modelos; não gera texto nem confirma quota gratuita."""
import os
import requests
from dotenv import load_dotenv
from app.config import BACKEND_DIR


def main():
    load_dotenv(BACKEND_DIR / ".env")
    key = os.getenv("GOOGLE_API_KEY", "").strip() or os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise SystemExit("Configure a chave no .env local antes de consultar os modelos.")
    try:
        response = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                                headers={"x-goog-api-key": key}, timeout=(10, 30))
        response.raise_for_status()
        for model in response.json().get("models", []):
            print(model["name"])
    except requests.RequestException:
        raise SystemExit("Não foi possível consultar o provedor. Confira chave e conectividade.")


if __name__ == "__main__":
    main()
