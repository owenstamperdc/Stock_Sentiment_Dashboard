import requests
from datetime import datetime, timedelta

API_KEY = "61ee9a56388f427498e8e8b7230a3a38"  # consider moving to an env var

def fetch_news(ticker, days_back):
    query = ticker
    to_date = datetime.now()
    from_date = to_date - timedelta(days=days_back)

    url = (
        "https://newsapi.org/v2/everything?"
        f"q={query}&from={from_date.strftime('%Y-%m-%d')}&to={to_date.strftime('%Y-%m-%d')}"
        f"&language=en&sortBy=publishedAt&pageSize=50&apiKey={API_KEY}"
    )

    response = requests.get(url)
    data = response.json()

    if response.status_code != 200 or "articles" not in data:
        print("Error fetching news:", data)
        return []

    return [(article["title"], article["publishedAt"]) for article in data.get("articles", [])]


# Quick local test (optional)
if __name__ == "__main__":
    news = fetch_news("TSLA", 4)
    for title, date in news[:5]:
        print(f"{date[0:10]} - {title}")
