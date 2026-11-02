"""Mostra cadastro e cobertura real sem rede ou IA."""
from app.dataset_scope import load_scope
from app.destinations import load_destinations


def main():
    scope = load_scope()
    if scope is None:
        print("Nenhum recorte configurado.")
        return
    items = [item for item in load_destinations() if item['data_kind'] == 'official_snapshot']
    available = {item.get('country_slug') for item in items}
    limited = {item.get('country_slug') for item in items if item.get('coverage_status') == 'limited'}
    print(scope["label"])
    print(scope["criterion"])
    print(f"Cadastro: {len(scope['countries'])} | Disponíveis: {len(available)} | Pendentes: {len(scope['countries']) - len(available)}")
    print(f'Entre os disponíveis, cobertura limitada: {len(limited)}')
    for item in scope["countries"]:
        print(f"{item['name_pt']}: " + ("cobertura limitada" if item['slug'] in limited else "disponível" if item['slug'] in available else "pendente de documentos"))
    print("Sem consultas externas ou chamadas de IA. Nenhum arquivo foi alterado.")


if __name__ == "__main__":
    main()
