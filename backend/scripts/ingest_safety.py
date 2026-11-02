"""Teste de coleta de um país, independente da base usada no site."""
import argparse
import json
from pathlib import Path
import tempfile

from app.config import DATA_DIR
from app.fcdo_collector import collect_country


def save_snapshot(snapshot, destination):
    """Escreve atomicamente para não deixar um JSON pela metade."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent,
            prefix=destination.stem + "-", suffix=".tmp", delete=False
        ) as stream:
            temporary = Path(stream.name)
            json.dump(snapshot, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Coleta documentos FCDO de um país.")
    parser.add_argument("--country", default="lebanon", help="Identificador na URL GOV.UK; padrão: lebanon")
    args = parser.parse_args()
    try:
        snapshot = collect_country(args.country)
    except ValueError as exc:
        parser.error(str(exc))
    destination = DATA_DIR / "fcdo" / f"{args.country}.json"
    save_snapshot(snapshot, destination)
    labels = {"ok": "OK", "partial": "PARCIAL", "unavailable": "INDISPONÍVEL"}
    print("País:", snapshot["country"] or args.country)
    print("Coleta:", labels[snapshot["collection_status"]])
    print("Páginas coletadas:", len(snapshot["pages"]))
    print("Alertas oficiais:", len(snapshot["official_warnings"]))
    print("Atualizado na fonte:", snapshot["source_dates"]["updated_at"] or "Não informado")
    print("Coletado em:", snapshot["collected_at"])
    for key, page in snapshot["pages"].items():
        print(f"  {key}: {len(page['text'])} caracteres, {len(page['sections'])} seções")
    for error in snapshot["errors"]:
        print(f"  Falha: {error['page']} ({error['type']})")
    print("Arquivo:", destination.resolve())
    print("A base exibida no site não foi substituída.")
    return 0 if snapshot["collection_status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
