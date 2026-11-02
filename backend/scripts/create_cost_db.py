import pandas as pd
from app.config import DATA_DIR

def create_cost_database():
    # Dados aproximados (Fonte baseada em índices do Numbeo/PriceOfTravel 2024)
    # Daily Cost em USD (Dólares)
    data = [
        {"country": "Afghanistan", "daily_cost_usd": 20, "tier": "Very Cheap"},
        {"country": "Albania", "daily_cost_usd": 45, "tier": "Cheap"},
        {"country": "Algeria", "daily_cost_usd": 30, "tier": "Very Cheap"},
        {"country": "Andorra", "daily_cost_usd": 120, "tier": "Expensive"},
        {"country": "Angola", "daily_cost_usd": 100, "tier": "Expensive"}, # Luanda é cara
        {"country": "Argentina", "daily_cost_usd": 35, "tier": "Cheap"},
        {"country": "Australia", "daily_cost_usd": 150, "tier": "Very Expensive"},
        {"country": "Brazil", "daily_cost_usd": 55, "tier": "Moderate"},
        {"country": "Canada", "daily_cost_usd": 130, "tier": "Very Expensive"},
        {"country": "China", "daily_cost_usd": 60, "tier": "Moderate"},
        {"country": "Colombia", "daily_cost_usd": 35, "tier": "Cheap"},
        {"country": "Egypt", "daily_cost_usd": 30, "tier": "Very Cheap"},
        {"country": "France", "daily_cost_usd": 140, "tier": "Very Expensive"},
        {"country": "Germany", "daily_cost_usd": 120, "tier": "Expensive"},
        {"country": "India", "daily_cost_usd": 25, "tier": "Very Cheap"},
        {"country": "Indonesia", "daily_cost_usd": 30, "tier": "Very Cheap"},
        {"country": "Italy", "daily_cost_usd": 130, "tier": "Expensive"},
        {"country": "Japan", "daily_cost_usd": 100, "tier": "Expensive"},
        {"country": "Mexico", "daily_cost_usd": 50, "tier": "Moderate"},
        {"country": "Morocco", "daily_cost_usd": 45, "tier": "Cheap"},
        {"country": "Portugal", "daily_cost_usd": 90, "tier": "Moderate"},
        {"country": "Russia", "daily_cost_usd": 60, "tier": "Moderate"},
        {"country": "South Africa", "daily_cost_usd": 70, "tier": "Moderate"},
        {"country": "Spain", "daily_cost_usd": 100, "tier": "Expensive"},
        {"country": "Thailand", "daily_cost_usd": 40, "tier": "Cheap"},
        {"country": "Turkey", "daily_cost_usd": 45, "tier": "Cheap"},
        {"country": "United Kingdom", "daily_cost_usd": 160, "tier": "Very Expensive"},
        {"country": "United States", "daily_cost_usd": 200, "tier": "Very Expensive"},
        {"country": "Vietnam", "daily_cost_usd": 30, "tier": "Very Cheap"},
    ]

    df = pd.DataFrame(data)
    
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    output_path = DATA_DIR / "costs.csv"
    
    df.to_csv(output_path, index=False)
    print(f"✅ Banco de dados de custos criado com sucesso!")
    print(f"📁 Salvo em: {output_path}")
    print("\nAmostra:")
    print(df.head())

if __name__ == "__main__":
    create_cost_database()