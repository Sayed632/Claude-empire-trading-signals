"""
macro_data.py
==============
Gathers the macro 'mood' of the market before Strategy A / Strategy B
decide anything. Combines:
  1. GIFT Nifty premium/discount (pre-market direction signal)
  2. FII / DII net flow (institutional money direction)
  3. News sentiment (VADER on top financial RSS feeds)
  4. Known upcoming events (Budget, RBI policy, expiry days)

Run this standalone to see a printed "Market Mood" report.
Other scripts import get_market_mood() to get a MacroContext object.
"""

import re
import json
import os
import requests
import feedparser
from datetime import datetime, timedelta
from dataclasses import dataclass, field

GIFTNIFTY_CACHE_FILE = "giftnifty_cache.json"

try:
    from nltk.sentiment.vader import SentimentIntensityAnalyzer
    import nltk
    try:
        nltk.data.find("sentiment/vader_lexicon.zip")
    except LookupError:
        nltk.download("vader_lexicon", quiet=True)
    VADER_OK = True
except Exception:
    VADER_OK = False


NSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "*/*",
}

NEWS_FEEDS = [
    "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "https://www.moneycontrol.com/rss/marketreports.xml",
    "https://www.business-standard.com/rss/markets-106.rss",
]

# Recurring / known macro events you can extend manually.
# Format: (date_string YYYY-MM-DD, label)
KNOWN_EVENTS = [
    ("2026-08-06", "RBI Monetary Policy Meeting"),
    ("2026-08-28", "Monthly F&O Expiry"),
    ("2027-02-01", "Union Budget"),
]


@dataclass
class MacroContext:
    giftnifty_bias: str = "UNKNOWN"       # BULLISH / BEARISH / FLAT / UNKNOWN
    giftnifty_points: float = 0.0
    fii_net_cr: float = 0.0               # net FII flow in crores (+ve = buying)
    dii_net_cr: float = 0.0
    news_sentiment: float = 0.0           # -1 (very negative) to +1 (very positive)
    news_headlines: list = field(default_factory=list)
    upcoming_events: list = field(default_factory=list)
    market_mood: str = "NEUTRAL"          # final combined verdict
    warnings: list = field(default_factory=list)


def get_giftnifty_manual_cache():
    """
    Checks for a manually-entered GIFT Nifty bias (from giftnifty_manual.py)
    for today's date. Returns (bias_str, 0.0) if found and fresh, else None.
    """
    if not os.path.exists(GIFTNIFTY_CACHE_FILE):
        return None
    try:
        with open(GIFTNIFTY_CACHE_FILE, "r") as f:
            data = json.load(f)
        if data.get("date") == datetime.now().strftime("%Y-%m-%d"):
            return data.get("bias", "UNKNOWN"), 0.0
        return None  # stale (yesterday's or older)
    except Exception:
        return None


def get_giftnifty_bias():
    """
    First checks for a manually-entered bias for today (see giftnifty_manual.py).
    If not found, falls back to scraping Moneycontrol's global indices page
    (unreliable — most sources render this value via JavaScript).
    Returns (bias_str, points_diff) or ("UNKNOWN", 0.0) if unavailable.
    """
    manual = get_giftnifty_manual_cache()
    if manual is not None:
        return manual

    try:
        session = requests.Session()
        session.headers.update(NSE_HEADERS)

        # Previous Nifty close (spot index)
        r1 = session.get(
            "https://www.nseindia.com",
            timeout=10,
        )
        r2 = session.get(
            "https://www.nseindia.com/api/equity-stockIndices?index=NIFTY%2050",
            timeout=10,
        )
        r2.raise_for_status()
        nifty_data = r2.json()
        prev_close = nifty_data["data"][0]["previousClose"]

        # GIFT Nifty value from Moneycontrol global indices page
        r3 = session.get(
            "https://www.moneycontrol.com/markets/global-indices/",
            timeout=10,
        )
        r3.raise_for_status()
        match = re.search(r"GIFT NIFTY.*?([\d,]+\.\d+)", r3.text, re.DOTALL)
        if not match:
            return "UNKNOWN", 0.0

        gift_value = float(match.group(1).replace(",", ""))
        diff = gift_value - prev_close

        if diff > 25:
            return "BULLISH", diff
        elif diff < -25:
            return "BEARISH", diff
        else:
            return "FLAT", diff

    except Exception:
        return "UNKNOWN", 0.0


def get_fii_dii_flows():
    """
    Fetches yesterday's FII/DII net buy/sell figures from NSE's public API.
    Returns (fii_net_cr, dii_net_cr) or (0.0, 0.0) if unavailable.
    """
    try:
        session = requests.Session()
        session.headers.update(NSE_HEADERS)
        session.get("https://www.nseindia.com", timeout=10)

        r = session.get(
            "https://www.nseindia.com/api/fiidiiTradeReact",
            timeout=10,
        )
        r.raise_for_status()
        data = r.json()

        fii_net = 0.0
        dii_net = 0.0
        for row in data:
            category = row.get("category", "")
            net = float(row.get("netValue", 0) or 0)
            if "FII" in category.upper():
                fii_net = net
            elif "DII" in category.upper():
                dii_net = net

        return fii_net, dii_net

    except Exception:
        return 0.0, 0.0


def get_news_sentiment(max_headlines=15):
    """
    Pulls recent headlines from financial RSS feeds and scores overall
    sentiment using VADER. Returns (score, headlines_list).
    score ranges -1 (very negative) to +1 (very positive).
    """
    headlines = []
    for feed_url in NEWS_FEEDS:
        try:
            parsed = feedparser.parse(feed_url)
            for entry in parsed.entries[:10]:
                title = entry.get("title", "").strip()
                if title:
                    headlines.append(title)
        except Exception:
            continue

    headlines = headlines[:max_headlines]

    if not headlines or not VADER_OK:
        return 0.0, headlines

    analyzer = SentimentIntensityAnalyzer()
    scores = [analyzer.polarity_scores(h)["compound"] for h in headlines]
    avg_score = sum(scores) / len(scores) if scores else 0.0
    return avg_score, headlines


def get_upcoming_events(days_ahead=7):
    """Returns known events falling within the next `days_ahead` days."""
    today = datetime.now().date()
    upcoming = []
    for date_str, label in KNOWN_EVENTS:
        event_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        delta = (event_date - today).days
        if 0 <= delta <= days_ahead:
            upcoming.append(f"{label} ({event_date.strftime('%d %b')}, in {delta}d)")
    return upcoming


def compute_market_mood(ctx):
    """
    Combines all signals into one simple verdict:
    BULLISH / BEARISH / CAUTIOUS / NEUTRAL
    """
    score = 0

    if ctx.giftnifty_bias == "BULLISH":
        score += 1
    elif ctx.giftnifty_bias == "BEARISH":
        score -= 1

    if ctx.fii_net_cr > 500:
        score += 1
    elif ctx.fii_net_cr < -500:
        score -= 1

    if ctx.dii_net_cr > 500:
        score += 0.5
    elif ctx.dii_net_cr < -500:
        score -= 0.5

    if ctx.news_sentiment > 0.15:
        score += 1
    elif ctx.news_sentiment < -0.15:
        score -= 1

    if ctx.upcoming_events:
        ctx.warnings.append("Major event within 7 days — expect extra volatility.")

    if score >= 1.5:
        return "BULLISH"
    elif score <= -1.5:
        return "BEARISH"
    elif ctx.upcoming_events:
        return "CAUTIOUS"
    else:
        return "NEUTRAL"


def get_market_mood():
    """Main entry point: builds and returns a full MacroContext object."""
    ctx = MacroContext()

    ctx.giftnifty_bias, ctx.giftnifty_points = get_giftnifty_bias()
    if ctx.giftnifty_bias == "UNKNOWN":
        ctx.warnings.append("GIFT Nifty data unavailable (site may be blocking requests).")

    ctx.fii_net_cr, ctx.dii_net_cr = get_fii_dii_flows()
    if ctx.fii_net_cr == 0.0 and ctx.dii_net_cr == 0.0:
        ctx.warnings.append("FII/DII data unavailable today.")

    ctx.news_sentiment, ctx.news_headlines = get_news_sentiment()

    ctx.upcoming_events = get_upcoming_events()

    ctx.market_mood = compute_market_mood(ctx)

    return ctx


def print_report(ctx):
    print("=" * 50)
    print("MARKET MOOD REPORT —", datetime.now().strftime("%d %b %Y, %I:%M %p"))
    print("=" * 50)
    print(f"GIFT Nifty bias   : {ctx.giftnifty_bias} ({ctx.giftnifty_points:+.1f} pts)")
    print(f"FII net flow      : ₹{ctx.fii_net_cr:+.0f} Cr")
    print(f"DII net flow      : ₹{ctx.dii_net_cr:+.0f} Cr")
    print(f"News sentiment    : {ctx.news_sentiment:+.2f} (-1 to +1)")
    print(f"Overall mood      : {ctx.market_mood}")
    if ctx.upcoming_events:
        print("\nUpcoming events:")
        for e in ctx.upcoming_events:
            print(" -", e)
    if ctx.warnings:
        print("\nWarnings:")
        for w in ctx.warnings:
            print(" ! ", w)
    if ctx.news_headlines:
        print("\nSample headlines used:")
        for h in ctx.news_headlines[:5]:
            print(" -", h)
    print("=" * 50)


if __name__ == "__main__":
    context = get_market_mood()
    print_report(context)
