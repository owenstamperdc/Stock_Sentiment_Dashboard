from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

analyzer = SentimentIntensityAnalyzer()

def analyze_sentiment(text):
    score = analyzer.polarity_scores(text)["compound"]
    return score

print(analyze_sentiment("2025-08-05 - Tesla, Musk sued by shareholders over Robotaxi claims"))