"""Atualiza o snapshot local de manchetes, sem chave ou IA."""
from app.news import update_news


def main():
    result = update_news()
    if result["status"] != "ok":
        print(result["message"])
        return 1
    print("Fonte: Agência Brasil / EBC — Internacional")
    print(f"Manchetes coletadas: {result['count']}")
    print(f"Coletado em: {result['collected_at']}")
    print("Nenhuma chamada de IA foi realizada. Recarregue a página inicial.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
