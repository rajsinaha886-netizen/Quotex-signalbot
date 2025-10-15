from flask import Flask, request, jsonify
import requests
import pandas as pd
import time
import os

app = Flask(__name__)

def ema(series, period):
    return series.ewm(span=period, adjust=False).mean()

def rsi(series, period=14):
    delta = series.diff()
    up = delta.clip(lower=0)
    down = -1 * delta.clip(upper=0)
    ma_up = up.rolling(window=period, min_periods=period).mean()
    ma_down = down.rolling(window=period, min_periods=period).mean()
    rs = ma_up / ma_down.replace(0, 1e-9)
    return 100 - (100 / (1 + rs))

def fetch_twelvedata(symbol: str, interval: str = "1min", outputsize: int = 200):
    url = "https://api.twelvedata.com/time_series"
    params = {"symbol": symbol, "interval": interval, "outputsize": outputsize, "format": "JSON"}
    r = requests.get(url, params=params, timeout=10)
    r.raise_for_status()
    data = r.json()
    if "values" not in data:
        raise RuntimeError(f"Unexpected response: {data}")
    values = data["values"]
    df = pd.DataFrame(values)
    df["time"] = pd.to_datetime(df["datetime"])
    df = df.sort_values("time").reset_index(drop=True)
    for col in ["open", "high", "low", "close"]:
        df[col] = df[col].astype(float)
    return df

@app.route("/signal", methods=["GET"])
def signal():
    symbol = request.args.get("symbol", "EUR/USD")
    tf = request.args.get("tf", "1m")
    outputsize = int(request.args.get("limit", 100))
    try:
        df = fetch_twelvedata(symbol, tf, outputsize)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    close = df["close"].astype(float)
    ema9 = ema(close, 9).iloc[-1]
    ema21 = ema(close, 21).iloc[-1]
    rsi_val = rsi(close, 14).iloc[-1]

    signal = "HOLD"
    reason = "No clear condition."
    if ema9 > ema21 and rsi_val < 70:
        signal = "BUY"
        reason = f"EMA9({ema9:.4f}) > EMA21({ema21:.4f}) & RSI({rsi_val:.2f}) < 70"
    elif ema9 < ema21 and rsi_val > 30:
        signal = "SELL"
        reason = f"EMA9({ema9:.4f}) < EMA21({ema21:.4f}) & RSI({rsi_val:.2f}) > 30"

    return jsonify({
        "symbol": symbol, "timeframe": tf, "signal": signal, "reason": reason,
        "ema9": round(float(ema9), 6), "ema21": round(float(ema21), 6),
        "rsi": round(float(rsi_val), 4), "timestamp": int(time.time())
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 8080)), debug=False)
