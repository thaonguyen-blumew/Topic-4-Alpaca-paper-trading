"""
show_ma_rsi_example.py
======================
Tai du lieu MSFT tu Alpaca, tinh MA va RSI DUNG CONG THUC GOC trong du an,
sau do tim va in 2 vi du dep de chup anh lam slide:
  - Vi du 1: Ngay MA_short giao cat MA_long (BUY hoac SELL)
  - Vi du 2: Ngay RSI vuot nguong (<30 hoac >70)
In dung 5 dong lien tiep (2 truoc, ngay tin hieu, 2 sau), can le thang hang.

Cong thuc lay tu:
  strategies/ma_crossover.py  → rolling(short_window).mean() / rolling(long_window).mean()
  strategies/rsi.py           → delta.where(delta>0,0).rolling(14).mean() / loss rolling
"""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import alpaca_trade_api as tradeapi
from alpaca_trade_api.rest import TimeFrame

# ── Cau hinh ──────────────────────────────────────────────────
API_KEY     = "PKD6H3DGQMRYL5YVLXDKQMIE3I"
API_SECRET  = "35xdSMZWVZhndBGLSFfqdfzqByNkwNZd9E4b4p416omN"
BASE_URL    = "https://paper-api.alpaca.markets"
SYMBOL      = "MSFT"
DAYS        = 365
SHORT_WIN   = 10    # ma_crossover.py: short_window=10
LONG_WIN    = 30    # ma_crossover.py: long_window=30
RSI_PERIOD  = 14    # rsi.py: period=14
OVERSOLD    = 30    # rsi.py: oversold=30
OVERBOUGHT  = 70    # rsi.py: overbought=70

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

df = bars[["open", "high", "low", "close", "volume"]].dropna().sort_index().copy()
df.index = pd.to_datetime(df.index)

# ── 2. Tinh MA (cong thuc tu ma_crossover.py) ────────────────
df["MA_short"] = df["close"].rolling(SHORT_WIN).mean()
df["MA_long"]  = df["close"].rolling(LONG_WIN).mean()

# ── 3. Tinh RSI (cong thuc tu rsi.py) ────────────────────────
delta = df["close"].diff()
gain  = (delta.where(delta > 0, 0)).rolling(window=RSI_PERIOD).mean()
loss  = (-delta.where(delta < 0, 0)).rolling(window=RSI_PERIOD).mean()
rs    = gain / loss
df["RSI"] = (100 - (100 / (1 + rs))).where(loss != 0, 100.0).where(gain.notna())

# ── 4. Sinh tin hieu tung phien ───────────────────────────────
sig_ma  = ["—"] * len(df)
sig_rsi = ["—"] * len(df)

for i in range(1, len(df)):
    ms_now  = df["MA_short"].iloc[i]
    ml_now  = df["MA_long"].iloc[i]
    ms_prev = df["MA_short"].iloc[i - 1]
    ml_prev = df["MA_long"].iloc[i - 1]
    rsi     = df["RSI"].iloc[i]

    # Signal MA (cong thuc goc ma_crossover.py)
    if pd.notna(ms_now) and pd.notna(ml_now) and pd.notna(ms_prev) and pd.notna(ml_prev):
        if ms_now > ml_now and ms_prev <= ml_prev:
            sig_ma[i] = "BUY  ↑"
        elif ms_now < ml_now and ms_prev >= ml_prev:
            sig_ma[i] = "SELL ↓"
        else:
            sig_ma[i] = "HOLD"

    # Signal RSI (cong thuc goc rsi.py)
    if pd.notna(rsi):
        if rsi < OVERSOLD:
            sig_rsi[i] = f"BUY  (RSI<{OVERSOLD})"
        elif rsi > OVERBOUGHT:
            sig_rsi[i] = f"SELL (RSI>{OVERBOUGHT})"
        else:
            sig_rsi[i] = "HOLD"

df["Signal_MA"]  = sig_ma
df["Signal_RSI"] = sig_rsi

# ── 5. Tim ngay co tin hieu dep ───────────────────────────────
# Chi lay nhung phien da co du du lieu (MA_long khong NaN)
valid = df.dropna(subset=["MA_short", "MA_long", "RSI"])

# Tim ngay MA crossover (uu tien BUY)
ma_buy_days  = valid[valid["Signal_MA"] == "BUY  ↑"]
ma_sell_days = valid[valid["Signal_MA"] == "SELL ↓"]
ma_day = ma_buy_days.index[-1] if not ma_buy_days.empty else (
         ma_sell_days.index[-1] if not ma_sell_days.empty else None)

# Tim ngay RSI (uu tien oversold BUY de dep hon)
rsi_buy_days  = valid[valid["Signal_RSI"].str.startswith("BUY")]
rsi_sell_days = valid[valid["Signal_RSI"].str.startswith("SELL")]
rsi_day = rsi_buy_days.index[-1] if not rsi_buy_days.empty else (
          rsi_sell_days.index[-1] if not rsi_sell_days.empty else None)

# ── 6. Ham in bang 5 dong ─────────────────────────────────────
HDR = (f"{'Date':<13}"
       f"{'Close':>8}"
       f"{'MA_short':>11}"
       f"{'MA_long':>10}"
       f"{'RSI':>8}"
       f"  {'Signal_MA':<13}"
       f"{'Signal_RSI'}")
SEP = "─" * 80

def print_5rows(center_idx, label, note):
    all_idx = df.index.tolist()
    pos     = all_idx.index(center_idx)
    rows    = all_idx[max(0, pos - 2): pos + 3]

    print(f"\n{'━'*80}")
    print(f"  VÍ DỤ {label}")
    print(f"  {note}")
    print(f"{'━'*80}")
    print(HDR)
    print(SEP)

    for idx in rows:
        r   = df.loc[idx]
        date_str = idx.strftime("%Y-%m-%d")
        close    = f"{r['close']:.2f}"
        ma_s     = f"{r['MA_short']:.2f}" if pd.notna(r["MA_short"]) else "   N/A"
        ma_l     = f"{r['MA_long']:.2f}"  if pd.notna(r["MA_long"])  else "   N/A"
        rsi_str  = f"{r['RSI']:.2f}"      if pd.notna(r["RSI"])      else "  N/A"
        s_ma     = r["Signal_MA"]
        s_rsi    = r["Signal_RSI"]

        marker = " ◄◄◄" if idx == center_idx else ""

        # To dam dong tin hieu bang dau *
        if idx == center_idx:
            print(f"* {date_str:<11}"
                  f"  {close:>8}"
                  f"  {ma_s:>9}"
                  f"  {ma_l:>9}"
                  f"  {rsi_str:>6}"
                  f"  {s_ma:<15}"
                  f"{s_rsi}{marker}")
        else:
            print(f"  {date_str:<11}"
                  f"  {close:>8}"
                  f"  {ma_s:>9}"
                  f"  {ma_l:>9}"
                  f"  {rsi_str:>6}"
                  f"  {s_ma:<15}"
                  f"{s_rsi}")
    print(SEP)

# ── 7. In ket qua ─────────────────────────────────────────────
print(f"\n{'='*80}")
print(f"  DU LIEU LICH SU MSFT — CÔNG THỨC MA & RSI GỐC DỰ ÁN")
print(f"  MA_short={SHORT_WIN}  |  MA_long={LONG_WIN}  |  RSI_period={RSI_PERIOD}")
print(f"  Nguon: Alpaca IEX  |  Phien tai: {len(df)}  |  Tu {df.index[0].date()} den {df.index[-1].date()}")
print(f"{'='*80}")

if ma_day is not None:
    r = df.loc[ma_day]
    note = (f"MA_short={r['MA_short']:.2f}  {'>' if 'BUY' in r['Signal_MA'] else '<'}  "
            f"MA_long={r['MA_long']:.2f}  →  {r['Signal_MA'].strip()}")
    print_5rows(ma_day, "1 — MA CROSSOVER (công thức ma_crossover.py)", note)
else:
    print("\n  [!] Khong tim duoc ngay MA crossover trong du lieu hien co.")

if rsi_day is not None:
    r = df.loc[rsi_day]
    note = f"RSI = {r['RSI']:.2f}  →  {r['Signal_RSI'].strip()}"
    print_5rows(rsi_day, "2 — RSI SIGNAL (công thức rsi.py)", note)
else:
    print("\n  [!] Khong tim duoc ngay RSI signal trong du lieu hien co.")

print(f"\n{'='*80}")
print(f"  Chu thich:")
print(f"  *  = Dong co tin hieu (dong duoc danh dau)")
print(f"  MA_short = rolling({SHORT_WIN}).mean()   [ma_crossover.py]")
print(f"  MA_long  = rolling({LONG_WIN}).mean()   [ma_crossover.py]")
print(f"  RSI      = 100 - 100/(1+RS), RS=avg_gain/avg_loss, period={RSI_PERIOD}  [rsi.py]")
print(f"{'='*80}\n")
