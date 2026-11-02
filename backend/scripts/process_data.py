import pandas as pd
from app.config import DATA_DIR

def merge_data():
    print("🔄 Iniciando fusão de dados (Data Lake)...")
    
    # 1. Carrega Segurança (JSON)
    try:
        safety_df = pd.read_json(DATA_DIR / "uk_safety_data.json")
    except ValueError:
        print("❌ Erro: Arquivo de segurança vazio ou não encontrado.")
        return

    # 2. Carrega Custos (CSV)
    try:
        costs_df = pd.read_csv(DATA_DIR / "costs.csv")
    except FileNotFoundError:
        print("❌ Erro: Arquivo de custos não encontrado.")
        return

    # 3. Merge (Cruzamento) usando o nome do país
    # how="inner" -> Só mantém países que existem nos DOIS arquivos
    merged_df = pd.merge(safety_df, costs_df, on="country", how="inner")
    
    if merged_df.empty:
        print("⚠️ Atenção: O cruzamento gerou uma tabela vazia.")
        print("Motivo: Nenhum país do CSV de custos foi encontrado no JSON de segurança.")
        print("Verifique se você rodou o scraper completo (sem o limite [:5]).")
    else:
        output_path = DATA_DIR / "final_dataset.json"
        
        # CORREÇÃO AQUI:
        # Usamos o próprio .to_json do Pandas.
        # date_format='iso' converte os Timestamps para strings (ex: "2023-10-25T14:30:00")
        merged_df.to_json(output_path, orient="records", indent=4, force_ascii=False, date_format="iso")
            
        print(f"✅ Fusão concluída! {len(merged_df)} países cruzados.")
        print(f"📁 Dataset mestre salvo em: {output_path}")
        
        # Mostra uma amostra das colunas mais importantes
        print("\n--- Amostra do Dataset Final ---")
        print(merged_df[['country', 'tier', 'summary']].head())

if __name__ == "__main__":
    merge_data()