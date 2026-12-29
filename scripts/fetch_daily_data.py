#!/usr/bin/env python3
"""
RANJAN TRADE DESK — Daily NSE Swing Scanner & News Updater
Runs automatically via GitHub Actions every weekday at 4:00 PM IST.
Fetches high-liquidity NSE stocks (Nifty 50 + Liquid Next 50/Midcaps),
computes Top 10 Support & Top 10 Breakout setups, live index pulse,
and Indian market news RSS, and saves data/market_data.json.
"""

from datetime import datetime, timezone, timedelta
import json
import os
import re
import html
import yfinance as yf
import pandas as pd
import feedparser

IST = timezone(timedelta(hours=5, minutes=30))

# Curated high-liquidity NSE equity universe (symbol -> sector)
NSE_UNIVERSE = {
    "RELIANCE": "Energy", "TCS": "IT", "HDFCBANK": "Banking", "ICICIBANK": "Banking",
    "BHARTIARTL": "Telecom", "INFY": "IT", "SBIN": "PSU Bank", "LICI": "Insurance",
    "ITC": "FMCG", "HINDUNILVR": "FMCG", "LT": "Infra", "BAJFINANCE": "NBFC",
    "HCLTECH": "IT", "MARUTI": "Auto", "SUNPHARMA": "Pharma", "ADANIENT": "Conglomerate",
    "KOTAKBANK": "Banking", "TITAN": "Consumer", "ONGC": "Energy", "TATAMOTORS": "Auto",
    "NTPC": "Power", "AXISBANK": "Banking", "DMART": "Retail", "ADANIPORTS": "Infra",
    "ULTRACEMCO": "Cement", "ASIANPAINT": "Consumer", "COALINDIA": "Mining", "BAJAJFINSV": "NBFC",
    "POWERGRID": "Power", "WIPRO": "IT", "M&M": "Auto", "BAJAJ-AUTO": "Auto",
    "JSWSTEEL": "Metals", "TATASTEEL": "Metals", "HAL": "Defence", "BEL": "Defence",
    "TRENT": "Retail", "HINDALCO": "Metals", "GRASIM": "Cement", "TECHM": "IT",
    "SBILIFE": "Insurance", "HDFCLIFE": "Insurance", "DRREDDY": "Pharma", "CIPLA": "Pharma",
    "EICHERMOT": "Auto", "SHRIRAMFIN": "NBFC", "INDUSINDBK": "Banking", "BPCL": "Energy",
    "BRITANNIA": "FMCG", "HEROMOTOCO": "Auto", "APOLLOHOSP": "Healthcare", "DIVISLAB": "Pharma",
    "TATACONSUM": "FMCG", "PFC": "Power Finance", "RECLTD": "Power Finance", "BANKBARODA": "PSU Bank",
    "PNB": "PSU Bank", "CANBK": "PSU Bank", "BHEL": "Capital Goods", "SIEMENS": "Capital Goods",
    "ABB": "Capital Goods", "DLF": "Realty", "GODREJPROP": "Realty", "INDIGO": "Aviation",
    "DIXON": "Electronics", "BHARATFORG": "Defence", "TVSMOTOR": "Auto", "ZOMATO": "Internet",
    "JIOFIN": "NBFC", "VEDL": "Metals", "LUPIN": "Pharma", "AUROPHARMA": "Pharma",
    "CHOLAFIN": "NBFC", "CGPOWER": "Capital Goods", "POLYCAB": "Cables", "CUMMINSIND": "Capital Goods"
}

PULSE_TICKERS = [
    ("^NSEI", "NIFTY 50", ""),
    ("^BSESN", "SENSEX", ""),
    ("^NSEBANK", "BANK NIFTY", ""),
    ("INR=X", "USD/INR", ""),
    ("GC=F", "GOLD (USD)", "$"),
    ("BZ=F", "BRENT", "$"),
]

RSS_FEEDS = [
    ("Economic Times", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
    ("Livemint", "https://www.livemint.com/rss/markets"),
]


def compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, pd.NA)
    return 100.0 - (100.0 / (1.0 + rs))


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high_low = df["High"] - df["Low"]
    high_close = (df["High"] - df["Close"].shift(1)).abs()
    low_close = (df["Low"] - df["Close"].shift(1)).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()


def fetch_pulse() -> list[dict]:
    pulse = []
    for ticker, label, prefix in PULSE_TICKERS:
        try:
            df = yf.download(ticker, period="5d", interval="1d", progress=False, auto_adjust=False)
            if df is None or df.empty:
                continue
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            closes = df["Close"].dropna()
            if len(closes) == 0:
                continue
            last_val = float(closes.iloc[-1])
            prev_val = float(closes.iloc[-2]) if len(closes) >= 2 else last_val
            chg_pct = ((last_val - prev_val) / prev_val * 100.0) if prev_val else 0.0
            pulse.append({
                "label": label,
                "value": f"{prefix}{last_val:,.2f}",
                "changePct": round(chg_pct, 2),
            })
        except Exception as exc:
            print(f"[WARN] Pulse {ticker} failed: {exc}")
    return pulse


def scan_nse_stocks() -> tuple[list[dict], list[dict]]:
    tickers = [f"{sym}.NS" for sym in NSE_UNIVERSE.keys()]
    print(f"Downloading 6mo daily OHLCV for {len(tickers)} liquid NSE stocks...")
    raw = yf.download(
        tickers,
        period="6mo",
        interval="1d",
        group_by="ticker",
        progress=False,
        auto_adjust=False,
        threads=True,
    )

    support_candidates = []
    breakout_candidates = []

    for sym, sector in NSE_UNIVERSE.items():
        tkr = f"{sym}.NS"
        try:
            df = raw[tkr] if isinstance(raw.columns, pd.MultiIndex) else raw
            df = df.dropna(subset=["Open", "High", "Low", "Close", "Volume"])
            if len(df) < 60:
                continue

            close = df["Close"]
            high = df["High"]
            low = df["Low"]
            opn = df["Open"]
            vol = df["Volume"]

            ema21 = close.ewm(span=21, adjust=False).mean()
            ema55 = close.ewm(span=55, adjust=False).mean()
            rsi = compute_rsi(close, 14)
            atr = compute_atr(df, 14)
            vol_sma20 = vol.rolling(20).mean()

            c = float(close.iloc[-1])
            o = float(opn.iloc[-1])
            h = float(high.iloc[-1])
            l = float(low.iloc[-1])
            v = float(vol.iloc[-1])
            e21 = float(ema21.iloc[-1])
            e55 = float(ema55.iloc[-1])
            r14 = float(rsi.iloc[-1]) if pd.notna(rsi.iloc[-1]) else 50.0
            a14 = float(atr.iloc[-1]) if pd.notna(atr.iloc[-1]) else c * 0.02
            vavg = float(vol_sma20.iloc[-1]) if pd.notna(vol_sma20.iloc[-1]) else v

            turnover_cr = round((c * v) / 1e7)
            if c < 50 or turnover_cr < 25:
                continue  # Strict ₹25 Cr+ daily liquidity filter

            vol_ratio = round(v / vavg, 2) if vavg > 0 else 1.0
            high20_prev = float(high.iloc[-21:-1].max())
            low20_prev = float(low.iloc[-21:-1].min())

            # --- BREAKOUT CANDIDATE ---
            if c >= high20_prev * 0.985 and e21 >= e55 * 0.995 and 52.0 <= r14 <= 78.0:
                entry = round(c * 1.003, 1)
                sl = round(max(entry - a14 * 1.5, entry * 0.94), 1)
                risk = max(0.5, entry - sl)
                target = round(entry + risk * 2.2, 1)
                setup_lbl = "20D High Breakout" if c > high20_prev else "Near 20D Breakout"
                if vol_ratio >= 1.8:
                    setup_lbl += " + Vol Spike"
                score = (vol_ratio * 25.0) + (15.0 if c > high20_prev else 0.0) + min(turnover_cr / 100.0, 20.0)
                breakout_candidates.append({
                    "id": f"b_{sym}",
                    "symbol": sym,
                    "sector": sector,
                    "type": "BREAKOUT",
                    "setup": setup_lbl,
                    "cmp": round(c, 1),
                    "turnoverCr": int(turnover_cr),
                    "volRatio": vol_ratio,
                    "entry": entry,
                    "sl": sl,
                    "target": target,
                    "rsi": round(r14, 1),
                    "_score": score,
                })

            # --- SUPPORT / REVERSAL CANDIDATE ---
            near_ema55 = abs(l - e55) / e55 <= 0.025 or (l <= e55 <= c * 1.015)
            near_low20 = l <= low20_prev * 1.025
            if (near_ema55 or near_low20) and 28.0 <= r14 <= 54.0:
                entry = round(c * 1.004, 1)
                sl = round(min(l, e55) - a14 * 0.6, 1)
                if sl >= entry * 0.99:
                    sl = round(entry * 0.96, 1)
                risk = max(0.5, entry - sl)
                target = round(entry + risk * 2.2, 1)
                setup_lbl = "55 EMA Support" if near_ema55 else "20D Support Zone"
                if c > o:
                    setup_lbl += " Bounce"
                score = (15.0 if c > o else 0.0) + (15.0 if near_ema55 else 5.0) + (vol_ratio * 15.0) + min(turnover_cr / 100.0, 20.0)
                support_candidates.append({
                    "id": f"s_{sym}",
                    "symbol": sym,
                    "sector": sector,
                    "type": "SUPPORT",
                    "setup": setup_lbl,
                    "cmp": round(c, 1),
                    "turnoverCr": int(turnover_cr),
                    "volRatio": vol_ratio,
                    "entry": entry,
                    "sl": sl,
                    "target": target,
                    "rsi": round(r14, 1),
                    "_score": score,
                })
        except Exception as exc:
            print(f"[WARN] Skipped {sym}: {exc}")

    support_candidates.sort(key=lambda x: x["_score"], reverse=True)
    breakout_candidates.sort(key=lambda x: x["_score"], reverse=True)

    for item in support_candidates:
        item.pop("_score", None)
    for item in breakout_candidates:
        item.pop("_score", None)

    return support_candidates[:10], breakout_candidates[:10]


def clean_html(raw_text: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw_text or "")
    txt = html.unescape(txt)
    return re.sub(r"\s+", " ", txt).strip()


def classify_news(title: str) -> tuple[str, str]:
    t = title.lower()
    cat = "Market"
    if any(k in t for k in ["rbi", "sebi", "rupee", "fed", "inflation", "gdp", "crude", "gold", "bond", "tax"]):
        cat = "Macro"
    elif any(k in t for k in ["shares", "stock", "q1", "q2", "q3", "q4", "order", "deal", "bank", "ltd", "profit", "stake"]):
        cat = "Stocks"

    sentiment = "Neutral"
    if any(k in t for k in ["jump", "surge", "rally", "gain", "rise", "high", "bull", "win", "bag", "up ", "positive", "rebound"]):
        sentiment = "Bullish"
    elif any(k in t for k in ["fall", "drop", "slide", "crash", "loss", "down ", "weak", "bear", "slump", "pressure"]):
        sentiment = "Bearish"
    return cat, sentiment


def fetch_news() -> list[dict]:
    items = []
    seen = set()
    for src_name, url in RSS_FEEDS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:8]:
                title = clean_html(entry.get("title", ""))
                if not title or title.lower() in seen:
                    continue
                seen.add(title.lower())
                summary = clean_html(entry.get("summary", entry.get("description", "")))
                if len(summary) > 220:
                    summary = summary[:217].rsplit(" ", 1)[0] + "..."
                cat, sentiment = classify_news(title)
                pub = entry.get("published", datetime.now(IST).strftime("%d %b %Y"))
                items.append({
                    "id": f"rss_{len(items)+1}",
                    "cat": cat,
                    "sentiment": sentiment,
                    "date": pub[:16],
                    "source": src_name,
                    "title": title,
                    "summary": summary or "Tap link or check market update for full details.",
                    "takeaway": "Live RSS update — price action aur 1H/1D support-resistance confirm karke hi trade plan karein.",
                    "url": entry.get("link", "")
                })
                if len(items) >= 10:
                    return items
        except Exception as exc:
            print(f"[WARN] News RSS {src_name} failed: {exc}")
    return items


def main() -> None:
    now_ist = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
    pulse = fetch_pulse()
    sup, brk = scan_nse_stocks()
    news = fetch_news()

    payload = {
        "updatedAt": now_ist,
        "mode": "LIVE",
        "pulse": pulse,
        "stocks": sup + brk,
        "news": news,
    }

    os.makedirs("data", exist_ok=True)
    out_path = os.path.join("data", "market_data.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    print(f"Saved {out_path}: {len(sup)} support, {len(brk)} breakout, {len(news)} news, {len(pulse)} pulse items.")


if __name__ == "__main__":
    main()
