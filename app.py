import yfinance as yf
import pandas as pd
import streamlit as st
from news_fetcher import fetch_news
from sentiment_analyzer import analyze_sentiment
from collections import defaultdict

from plotly.subplots import make_subplots
import plotly.graph_objects as go


# -------- Stock downloader: supports period OR start/end --------
def get_stock_data(ticker, period=None, start=None, end=None):
    if period and not (start or end):
        df = yf.download(ticker, period=period, progress=False)
    else:
        # yfinance end is exclusive; add a day so the chosen end date is included
        if start is None or end is None:
            end = pd.Timestamp.today().normalize()
            start = end - pd.Timedelta(days=7)
        df = yf.download(
            ticker,
            start=pd.to_datetime(start),
            end=pd.to_datetime(end) + pd.Timedelta(days=1),
            progress=False,
        )

    # Flatten possible MultiIndex columns
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    # Index → column and normalize dates for clean merging
    df = df.reset_index()
    df["Date"] = pd.to_datetime(df["Date"]).dt.normalize()

    # Daily % change
    df["DailyChangePct"] = df["Close"].pct_change() * 100
    return df


st.title("📊 AI-Powered Stock Sentiment Dashboard")

ticker = st.text_input("Enter stock ticker (e.g., AAPL)", "AAPL")

# ----- Time range selector (presets + custom) -----
range_choice = st.selectbox(
    "Select time range",
    ["5 Days", "1 Month", "3 Months", "6 Months", "YTD", "1 Year", "2 Years", "5 Years", "Max", "Custom Range"],
    index=1
)

period_map = {
    "5 Days": "5d",
    "1 Month": "1mo",
    "3 Months": "3mo",
    "6 Months": "6mo",
    "YTD": "ytd",
    "1 Year": "1y",
    "2 Years": "2y",
    "5 Years": "5y",
    "Max": "max",
}

use_custom = (range_choice == "Custom Range")
start_date, end_date = None, None
if use_custom:
    default_start = (pd.Timestamp.today().normalize() - pd.Timedelta(days=30)).date()
    default_end = pd.Timestamp.today().normalize().date()
    picked = st.date_input("Custom date range", (default_start, default_end))
    if isinstance(picked, tuple) and len(picked) == 2:
        start_date, end_date = picked
    else:
        start_date, end_date = default_start, default_end

# ---- Fetch data & render ----
if ticker:
    st.subheader("🔍 Fetching data...")

    # Approximate NewsAPI window (cap ~30 days for free tier)
    if use_custom:
        days_back = max(3, min(30, (pd.to_datetime(end_date) - pd.to_datetime(start_date)).days + 1))
    else:
        approx_days = {"5d": 5, "1mo": 30, "3mo": 90, "6mo": 180, "ytd": 200, "1y": 365, "2y": 730, "5y": 1825, "max": 30}
        days_back = approx_days.get(period_map[range_choice], 30)

    # Pull headlines
    headlines = fetch_news(ticker, days_back=days_back)

    # Pull stock data
    if use_custom:
        stock_df = get_stock_data(
            ticker,
            start=pd.to_datetime(start_date),
            end=pd.to_datetime(end_date),
        )
    else:
        stock_df = get_stock_data(ticker, period=period_map[range_choice])

    if headlines:
        st.success(f"Fetched {len(headlines)} headlines.")

        # ---------------------------
        # Score sentiment per headline
        # ---------------------------
        sentiment_data = []
        daily_sentiments = defaultdict(list)

        for title, timestamp in headlines:
            date_str = timestamp[:10]  # "YYYY-MM-DD"
            score = analyze_sentiment(title)  # ~ -1..1
            sentiment_data.append((date_str, title, score))
            daily_sentiments[date_str].append(score)

        # ---------------------------
        # Build daily sentiment DataFrame
        # ---------------------------
        sentiment_df = pd.DataFrame(
            [(d, sum(scores) / len(scores)) for d, scores in daily_sentiments.items()],
            columns=["Date", "AvgSentiment"]
        )
        sentiment_df["Date"] = pd.to_datetime(sentiment_df["Date"]).dt.normalize()

        # ---------------------------
        # NEW: User-selectable fill strategy for missing days
        # ---------------------------
        st.subheader("🧰 Sentiment Fill Strategy")
        fill_choice = st.selectbox(
            "When there is no news for a trading day, fill sentiment with:",
            ["Neutral (0)", "Forward-fill last known", "No fill (show gaps)"],
            index=0
        )

        # Align sentiment to every trading day in stock_df
        all_dates = pd.to_datetime(stock_df["Date"]).dt.normalize()
        sentiment_df = (
            sentiment_df.set_index("Date")
                        .reindex(all_dates)       # put sentiment on each trading day
                        .rename_axis("Date")
                        .reset_index()
        )

        if fill_choice == "Neutral (0)":
            sentiment_df["AvgSentiment"] = sentiment_df["AvgSentiment"].fillna(0.0)
        elif fill_choice == "Forward-fill last known":
            sentiment_df["AvgSentiment"] = sentiment_df["AvgSentiment"].ffill().fillna(0.0)
        else:
            # keep NaNs → Plotly will render gaps in the line
            pass

        # ---------------------------
        # Merge & visualize (dual y-axes, selection disabled)
        # ---------------------------
        merged_df = pd.merge(
            stock_df.sort_values("Date"),
            sentiment_df.sort_values("Date"),
            on="Date",
            how="left"
        )

        if merged_df.empty:
            st.info("No overlapping dates between prices and headlines for the selected range.")
        else:
            st.subheader("📆 Sentiment vs. Daily Return")

            fig = make_subplots(specs=[[{"secondary_y": True}]])
            # Left y-axis: Daily % change
            if "DailyChangePct" in merged_df.columns:
                fig.add_trace(
                    go.Scatter(
                        x=merged_df["Date"],
                        y=merged_df["DailyChangePct"],
                        name="Daily % Change",
                        mode="lines+markers"
                    ),
                    secondary_y=False
                )
            # Right y-axis: Sentiment (-1..1)
            if "AvgSentiment" in merged_df.columns:
                fig.add_trace(
                    go.Scatter(
                        x=merged_df["Date"],
                        y=merged_df["AvgSentiment"],
                        name="Avg Sentiment",
                        mode="lines+markers",
                        connectgaps=(fill_choice != "No fill (show gaps)")
                    ),
                    secondary_y=True
                )

            fig.update_yaxes(title_text="Daily % Change", secondary_y=False)
            fig.update_yaxes(title_text="Sentiment (−1 to 1)", secondary_y=True)
            fig.update_layout(
                title="Sentiment vs. Returns",
                legend=dict(orientation="h"),
                dragmode=False,      # disables lasso/box selection
                selectdirection=None # disables selection box entirely
            )

            st.plotly_chart(fig, use_container_width=True)

        # ---------------------------
        # Headlines list
        # ---------------------------
        st.subheader("📰 Headlines and Sentiment")
        for date, title, score in sorted(sentiment_data, key=lambda x: x[0], reverse=True)[:10]:
            ten_scale = int(score * 10)  # 0–10 style, floored
            st.markdown(f"**{date}** — {title}")
            st.write(f"Sentiment Score: {ten_scale}/10")

    else:
        st.warning("No news articles found.")
