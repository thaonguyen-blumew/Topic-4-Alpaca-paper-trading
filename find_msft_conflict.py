"""
find_msft_conflict.py
=====================
Quet toan bo lich su MSFT (Alpaca IEX, 252 phien) voi cong thuc goc:
  ma_crossover.py : MA_short=rolling(10), MA_long=rolling(30)
  rsi.py          : RSI period=14, oversold=30, overbought=70

Tim cac ngay MAU THUAN theo thu tu uu tien:
  Loai 1 (TRUC TIEP) : Signal_MA va Signal_RSI nguoc chieu nhau
  Loai 2 (XU HUONG)  : MA_short < MA_long (xu giam) nhung RSI < 30 (BUY)
                        MA_short > MA_long (xu tang) nhung RSI > 70 (SELL)

Phan A: Bang toi da 5 ngay mau thuan ro nhat
Phan B: 1 ngay mau thuan ro nhat, in dung format log cua bot
"""

import logging
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import alpaca_trade_api as tradeapi
from alpaca_trade_api.rest import TimeFrame

# ── Tham so (lay tu cac file goc) ────────────────────────────
API_KEY     = "PKD6H3DGQMRYL5YVLXDKQMIE3I"
API_SECRET  = "35xdSMZWVZhndBGLSFfqdfzqByNkwNZd9E4b4p416omN"
BASE_URL    = "https://paper-api.alpaca.markets"
SYMBOL      = "MSFT"
DAYS        = 365
SHORT_WIN   = 10   # ma_crossover.py
LONG_WIN    = 30   # ma_crossover.py
RSI_PERIOD  = 14   # rsi.py
OVERSOLD    = 30   # rsi.py
OVERBOUGHT  = 70   # rsi.py
CONF_MA     = 0.70 # ma_crossover.py: confidence=0.7
CONF_RSI_STR= 0.80 # rsi.py: conf=0.8 khi rsi < oversold-10 hoac > overbought+10
CONF_RSI_WK = 0.65 # rsi.py: conf=0.65 otherwise

# ── 1. Tai du lieu ────────────────────────────────────────────
api = tradeapi.REST(API_KEY, API_SECRET, base_url=BASE_URL, api_version="v2")
end   = datetime.now()
start = end - timedelta(days=DAYS)

bars = api.get_bars(
    SYMBOL, TimeFrame.Day,
    start=start.strftime("%Y-%m-%d"),
    end=end.strftime("%Y-%m-%d"),
    adjustment="raw", feed="iex",
).df.rename(columns=str.lower)

df = bars[["open","high","low","close","volume"]].dropna().sort_index().copy()
df.index = pd.to_datetime(df.index)

# ── 2. Tinh MA (cong thuc ma_crossover.py) ───────────────────
df["MA_short"] = df["close"].rolling(SHORT_WIN).mean()
df["MA_long"]  = df["close"].rolling(LONG_WIN).mean()

# ── 3. Tinh RSI (cong thuc rsi.py) ───────────────────────────
delta = df["close"].diff()
gain  = (delta.where(delta > 0, 0)).rolling(window=RSI_PERIOD).mean()
loss  = (-delta.where(delta < 0, 0)).rolling(window=RSI_PERIOD).mean()
rs    = gain / loss
df["RSI"] = (100 - (100 / (1 + rs))).where(loss != 0, 100.0).where(gain.notna())

# ── 4. Sinh tin hieu tung phien (goc ma_crossover + rsi) ─────
sig_ma   = []
sig_rsi  = []
conf_ma  = []
conf_rsi = []

for i in range(len(df)):
    ms  = df["MA_short"].iloc[i]
    ml  = df["MA_long"].iloc[i]
    rsi = df["RSI"].iloc[i]

    # Signal MA
    if i == 0 or pd.isna(ms) or pd.isna(ml):
        sig_ma.append("—"); conf_ma.append(None)
    else:
        ms_p = df["MA_short"].iloc[i-1]
        ml_p = df["MA_long"].iloc[i-1]
        if pd.isna(ms_p) or pd.isna(ml_p):
            sig_ma.append("—"); conf_ma.append(None)
        elif ms > ml and ms_p <= ml_p:
            sig_ma.append("BUY"); conf_ma.append(CONF_MA)
        elif ms < ml and ms_p >= ml_p:
            sig_ma.append("SELL"); conf_ma.append(CONF_MA)
        else:
            sig_ma.append("HOLD"); conf_ma.append(None)

    # Signal RSI (rsi.py)
    if pd.isna(rsi):
        sig_rsi.append("—"); conf_rsi.append(None)
    elif rsi < OVERSOLD:
        sig_rsi.append("BUY")
        conf_rsi.append(CONF_RSI_STR if rsi < OVERSOLD - 10 else CONF_RSI_WK)
    elif rsi > OVERBOUGHT:
        sig_rsi.append("SELL")
        conf_rsi.append(CONF_RSI_STR if rsi > OVERBOUGHT + 10 else CONF_RSI_WK)
    else:
        sig_rsi.append("HOLD"); conf_rsi.append(None)

df["Signal_MA"]   = sig_ma
df["Signal_RSI"]  = sig_rsi
df["Conf_MA"]     = conf_ma
df["Conf_RSI"]    = conf_rsi

# ── 5. Loc cac phien co mau thuan ────────────────────────────
valid = df.dropna(subset=["MA_short", "MA_long", "RSI"]).copy()

conflicts = []

for idx, row in valid.iterrows():
    s_ma  = row["Signal_MA"]
    s_rsi = row["Signal_RSI"]
    ms    = row["MA_short"]
    ml    = row["MA_long"]
    rsi   = row["RSI"]

    loai = None
    score = 0  # diem de xep hang do ro cua mau thuan

    # Loai 1: Truc tiep nguoc chieu
    if s_ma in ("BUY","SELL") and s_rsi in ("BUY","SELL") and s_ma != s_rsi:
        loai  = "Loai 1: MA=" + s_ma + " vs RSI=" + s_rsi
        score = 3

    # Loai 2: Xu huong MA giam nhung RSI BUY
    elif ms < ml and rsi < OVERSOLD:
        loai  = "Loai 2: XuGiam + RSI<30(BUY)"
        score = 2 + (OVERSOLD - rsi) / 30   # RSI cang thap cang ro

    # Loai 2: Xu huong MA tang nhung RSI SELL
    elif ms > ml and rsi > OVERBOUGHT:
        loai  = "Loai 2: XuTang + RSI>70(SELL)"
        score = 2 + (rsi - OVERBOUGHT) / 30

    if loai:
        conflicts.append({
            "Date":          idx.strftime("%Y-%m-%d"),
            "Close":         round(row["close"], 2),
            "MA_short":      round(ms, 2),
            "MA_long":       round(ml, 2),
            "RSI":           round(rsi, 2),
            "Signal_MA":     s_ma,
            "Signal_RSI":    s_rsi,
            "Loai_mau_thuan": loai,
            "_score":        score,
            "_conf_ma":      row["Conf_MA"],
            "_conf_rsi":     row["Conf_RSI"],
            "_idx":          idx,
        })

conflicts.sort(key=lambda x: -x["_score"])
top5 = conflicts[:5]

# ── 6. In Phan A ──────────────────────────────────────────────
W = 110
print("\n" + "=" * W)
print("  PHAN A — TOP 5 NGAY MAU THUAN MSFT (cong thuc goc du an)")
print("  MA_short=rolling(10) | MA_long=rolling(30) | RSI period=14")
print("=" * W)

HDR = (f"  {'Date':<13}"
       f"{'Close':>8}"
       f"{'MA_short':>10}"
       f"{'MA_long':>9}"
       f"{'RSI':>7}"
       f"  {'Sig_MA':<7}"
       f"{'Sig_RSI':<8}"
       f"  Loai_mau_thuan")
print(HDR)
print("  " + "─" * (W-2))

for c in top5:
    print(f"  {c['Date']:<13}"
          f"{c['Close']:>8.2f}"
          f"{c['MA_short']:>10.2f}"
          f"{c['MA_long']:>9.2f}"
          f"{c['RSI']:>7.2f}"
          f"  {c['Signal_MA']:<7}"
          f"{c['Signal_RSI']:<8}"
          f"  {c['Loai_mau_thuan']}")

print("  " + "─" * (W-2))
print(f"  Tong so ngay mau thuan tim duoc: {len(conflicts)}")

# ── 7. In Phan B — format log bot ─────────────────────────────
best = conflicts[0]
idx  = best["_idx"]

# Xac dinh dong log chinh xac theo format cua trading_bot.py
# Format: "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
ts = idx.strftime("%Y-%m-%d") + " 09:31:00,000"

conf_ma_val  = best["_conf_ma"]  or CONF_MA
conf_rsi_val = best["_conf_rsi"] or CONF_RSI_WK

if best["Signal_MA"] in ("BUY","SELL"):
    sign_ma  = ">" if best["Signal_MA"] == "BUY" else "<"
    log_ma   = (f"{ts} - TradingBot - INFO - "
                f"[MovingAverageCrossover] {best['Signal_MA']} {SYMBOL} "
                f"conf={conf_ma_val:.2f} | "
                f"MA crossover: {best['MA_short']:.2f} {sign_ma} {best['MA_long']:.2f}")
else:
    log_ma = None

if best["Signal_RSI"] in ("BUY","SELL"):
    cmp   = "<" if best["Signal_RSI"] == "BUY" else ">"
    zone  = "oversold" if best["Signal_RSI"] == "BUY" else "overbought"
    thr   = OVERSOLD if best["Signal_RSI"] == "BUY" else OVERBOUGHT
    log_rsi = (f"{ts} - TradingBot - INFO - "
               f"[RSI] {best['Signal_RSI']} {SYMBOL} "
               f"conf={conf_rsi_val:.2f} | "
               f"RSI={best['RSI']:.1f} {cmp} {thr} ({zone})")
else:
    # Loai 2: RSI phat tin hieu nhung MA khong phat
    if best["RSI"] < OVERSOLD:
        cval = CONF_RSI_STR if best["RSI"] < OVERSOLD - 10 else CONF_RSI_WK
        log_rsi = (f"{ts} - TradingBot - INFO - "
                   f"[RSI] BUY {SYMBOL} "
                   f"conf={cval:.2f} | "
                   f"RSI={best['RSI']:.1f} < {OVERSOLD} (oversold)")
    elif best["RSI"] > OVERBOUGHT:
        cval = CONF_RSI_STR if best["RSI"] > OVERBOUGHT + 10 else CONF_RSI_WK
        log_rsi = (f"{ts} - TradingBot - INFO - "
                   f"[RSI] SELL {SYMBOL} "
                   f"conf={cval:.2f} | "
                   f"RSI={best['RSI']:.1f} > {OVERBOUGHT} (overbought)")
    else:
        log_rsi = None

trend = "GIAM (MA_short < MA_long)" if best["MA_short"] < best["MA_long"] else "TANG (MA_short > MA_long)"

print("\n" + "=" * W)
print(f"  PHAN B — NGAY MAU THUAN RO NHAT: {best['Date']}")
print(f"  Close=${best['Close']:.2f} | MA_short={best['MA_short']:.2f} | MA_long={best['MA_long']:.2f} | RSI={best['RSI']:.2f}")
print(f"  Xu huong MA: {trend}")
print(f"  Loai: {best['Loai_mau_thuan']}")
print("=" * W)
print()
print("  LOG BOT (format chinh xac trading_bot.py):")
print("  " + "─" * (W-2))
if log_ma:
    print(f"  {log_ma}")
if log_rsi:
    print(f"  {log_rsi}")

# Tinh ket qua bot se xu ly (theo _process_signals / execute_signal_group)
all_sigs = []
if best["Signal_MA"] in ("BUY","SELL"):
    all_sigs.append((best["Signal_MA"], conf_ma_val, "MovingAverageCrossover"))
if best["Signal_RSI"] in ("BUY","SELL"):
    all_sigs.append((best["Signal_RSI"], conf_rsi_val, "RSI"))
elif best["RSI"] < OVERSOLD:
    cval = CONF_RSI_STR if best["RSI"] < OVERSOLD - 10 else CONF_RSI_WK
    all_sigs.append(("BUY", cval, "RSI"))
elif best["RSI"] > OVERBOUGHT:
    cval = CONF_RSI_STR if best["RSI"] > OVERBOUGHT + 10 else CONF_RSI_WK
    all_sigs.append(("SELL", cval, "RSI"))

from collections import defaultdict
groups = defaultdict(list)
for action, conf, src in all_sigs:
    groups[action].append((conf, src))

if len(groups) > 1:
    winner = max(groups, key=lambda a: sum(c for c,_ in groups[a])/len(groups[a]))
    loser  = [k for k in groups if k != winner][0]
    win_conf = sum(c for c,_ in groups[winner])/len(groups[winner])
    los_conf = sum(c for c,_ in groups[loser])/len(groups[loser])
    print()
    print(f"  BOT XU LY MAU THUAN (_process_signals):")
    print(f"  → {winner} avg_conf={win_conf:.2f}  vs  {loser} avg_conf={los_conf:.2f}")
    print(f"  → Chon: {winner}  (conf cao hon)  |  Bo qua: {loser}")
elif len(groups) == 1:
    winner = list(groups.keys())[0]
    win_conf = sum(c for c,_ in groups[winner])/len(groups[winner])
    # Loai 2: xu huong MA khong phat, RSI phat
    trend_signal = "SELL" if best["MA_short"] > best["MA_long"] else "BUY"
    print()
    print(f"  BOT XU LY MAU THUAN:")
    print(f"  → RSI phat {winner} conf={win_conf:.2f} | Xu huong MA ({trend}) khuyen {trend_signal}")
    print(f"  → Mau thuan ngam: bot thuc thi {winner} du xu huong MA trai chieu")

print("  " + "─" * (W-2))
print(f"\n{'='*W}\n")
