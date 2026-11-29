"""
quick_eval_msft.py
==================
Mo phong nhanh hieu qua giao dich tren 222 phien MSFT:
  - Buy & Hold (baseline)
  - Luat cu  : MA Crossover (RSI<30/RSI>70) + confidence goc
  - Luat moi : MATrendRSI  (RSI<40, SELL chi ngay gay MA hoac RSI>70)

Quy tac:
  - Von ban dau $10,000, long-only, khong don bay, khong mua chong.
  - BUY  → mua toan bo von theo gia Close phien do.
  - SELL → ban het theo gia Close phien do.
  - Cuoi ky: neu con giu → tat toan theo gia Close phien cuoi.
"""

from datetime import datetime, timedelta

import pandas as pd
import numpy as np
import alpaca_trade_api as tradeapi
from alpaca_trade_api.rest import TimeFrame

# ── Tham so ───────────────────────────────────────────────────
API_KEY     = "PKD6H3DGQMRYL5YVLXDKQMIE3I"
API_SECRET  = "35xdSMZWVZhndBGLSFfqdfzqByNkwNZd9E4b4p416omN"
BASE_URL    = "https://paper-api.alpaca.markets"
SYMBOL      = "MSFT"
DAYS        = 365
SHORT_WIN   = 10
LONG_WIN    = 30
RSI_PERIOD  = 14
OLD_OVERSOLD   = 30;  OLD_OVERBOUGHT = 70
NEW_OVERSOLD   = 40;  NEW_OVERBOUGHT = 70
INIT_CAPITAL   = 10_000.0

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

# ── 2. Chi bao ────────────────────────────────────────────────
df["MA_short"] = df["close"].rolling(SHORT_WIN).mean()
df["MA_long"]  = df["close"].rolling(LONG_WIN).mean()

delta = df["close"].diff()
gain  = (delta.where(delta > 0, 0.0)).rolling(RSI_PERIOD).mean()
loss  = (-delta.where(delta < 0, 0.0)).rolling(RSI_PERIOD).mean()
rs    = gain / loss.replace(0, float("nan"))
df["RSI"] = (100 - 100/(1+rs)).where(loss != 0, 100.0).where(gain.notna())

# ── 3. Sinh tin hieu ──────────────────────────────────────────
sig_old = []
sig_new = []

for i in range(len(df)):
    ms  = df["MA_short"].iloc[i]
    ml  = df["MA_long"].iloc[i]
    rsi = df["RSI"].iloc[i]

    if pd.isna(ms) or pd.isna(ml) or pd.isna(rsi):
        sig_old.append("HOLD"); sig_new.append("HOLD"); continue

    # --- Luat cu ---
    ma_act = "HOLD"
    if i > 0:
        ms_p = df["MA_short"].iloc[i-1]
        ml_p = df["MA_long"].iloc[i-1]
        if not (pd.isna(ms_p) or pd.isna(ml_p)):
            if ms > ml and ms_p <= ml_p:   ma_act = "BUY"
            elif ms < ml and ms_p >= ml_p: ma_act = "SELL"

    rsi_act = "HOLD"
    if rsi < OLD_OVERSOLD:   rsi_act = "BUY"
    elif rsi > OLD_OVERBOUGHT: rsi_act = "SELL"

    if ma_act != "HOLD" and rsi_act != "HOLD":
        rsi_conf = 0.80 if (rsi < OLD_OVERSOLD-10 or rsi > OLD_OVERBOUGHT+10) else 0.65
        ma_conf  = 0.70
        old = (rsi_act if rsi_conf > ma_conf else ma_act) if ma_act != rsi_act else ma_act
    elif ma_act != "HOLD": old = ma_act
    elif rsi_act != "HOLD": old = rsi_act
    else: old = "HOLD"
    sig_old.append(old)

    # --- Luat moi ---
    if i == 0 or pd.isna(df["MA_short"].iloc[i-1]) or pd.isna(df["MA_long"].iloc[i-1]):
        if ms > ml and rsi < NEW_OVERSOLD:    new = "BUY"
        elif rsi > NEW_OVERBOUGHT:             new = "SELL"
        else:                                  new = "HOLD"
    else:
        ms_p = df["MA_short"].iloc[i-1]
        ml_p = df["MA_long"].iloc[i-1]
        if ms > ml and rsi < NEW_OVERSOLD:                 new = "BUY"
        elif (ms_p >= ml_p and ms < ml) or rsi > NEW_OVERBOUGHT: new = "SELL"
        else:                                               new = "HOLD"
    sig_new.append(new)

df["sig_old"] = sig_old
df["sig_new"] = sig_new

# ── 4. Ham chay backtest ──────────────────────────────────────
def backtest(df, signal_col, init_cap=INIT_CAPITAL):
    cash     = init_cap
    shares   = 0.0
    in_trade = False
    buy_price= 0.0
    buy_date = None
    trades   = []          # (buy_date, buy_px, sell_date, sell_px)
    equity_curve = []

    for idx, row in df.iterrows():
        sig   = row[signal_col]
        close = row["close"]

        if not in_trade and sig == "BUY":
            shares    = cash / close
            buy_price = close
            buy_date  = idx
            cash      = 0.0
            in_trade  = True

        elif in_trade and sig == "SELL":
            cash     = shares * close
            trades.append((buy_date, buy_price, idx, close))
            shares   = 0.0
            in_trade = False

        equity = cash + shares * close
        equity_curve.append(equity)

    # Tat toan cuoi ky neu con giu
    if in_trade:
        last_close = df["close"].iloc[-1]
        last_idx   = df.index[-1]
        cash       = shares * last_close
        trades.append((buy_date, buy_price, last_idx, last_close))

    final_cap = cash
    # Max drawdown
    eq = pd.Series(equity_curve, index=df.index)
    roll_max  = eq.cummax()
    drawdown  = (eq - roll_max) / roll_max * 100
    max_dd    = drawdown.min()

    # Win rate
    wins = sum(1 for t in trades if t[3] > t[1])
    win_rate = (wins / len(trades) * 100) if trades else 0.0

    total_ret = (final_cap - init_cap) / init_cap * 100
    return total_ret, max_dd, win_rate, len(trades), final_cap, trades

# ── 5. Chay 3 chien luoc ─────────────────────────────────────
# Buy & Hold
bh_first = df["close"].iloc[0]
bh_last  = df["close"].iloc[-1]
bh_ret   = (bh_last - bh_first) / bh_first * 100
bh_cap   = INIT_CAPITAL * (1 + bh_ret/100)

# Tinh max drawdown Buy & Hold
bh_eq    = df["close"] / bh_first * INIT_CAPITAL
bh_roll  = bh_eq.cummax()
bh_dd    = ((bh_eq - bh_roll) / bh_roll * 100).min()

ret_old, dd_old, wr_old, n_old, cap_old, trades_old = backtest(df, "sig_old")
ret_new, dd_new, wr_new, n_new, cap_new, trades_new = backtest(df, "sig_new")

# ── 6. In Phan 1: Bang so sanh ────────────────────────────────
W = 92
print()
print("=" * W)
print(f"  MO PHONG NHANH — HIEU QUA GIAO DICH TREN {SYMBOL} ({len(df)} PHIEN)")
print(f"  Von ban dau: ${INIT_CAPITAL:,.0f}  |  Tu {df.index[0].date()} den {df.index[-1].date()}")
print("=" * W)
print(f"  {'Chien_luoc':<18} {'Total_Return%':>14} {'Max_Drawdown%':>14} {'Win_Rate%':>10} {'So_lenh':>8} {'Von_cuoi_$':>12}")
print("  " + "─" * (W-2))

def fmt_ret(r): return f"{r:>+.2f}%"

rows = [
    ("Buy & Hold",  bh_ret,  bh_dd,  None,   1,     bh_cap),
    ("Luat cu",     ret_old, dd_old, wr_old, n_old, cap_old),
    ("Luat moi",    ret_new, dd_new, wr_new, n_new, cap_new),
]
for name, ret, dd, wr, n, cap in rows:
    wr_s = f"{wr:>9.1f}%" if wr is not None else "       N/A"
    print(f"  {name:<18} {fmt_ret(ret):>14} {dd:>13.2f}% {wr_s:>10} {n:>8} ${cap:>11,.2f}")

print("  " + "─" * (W-2))

# ── 7. In Phan 2: Chi tiet lenh Luat moi ─────────────────────
print()
print("=" * W)
print(f"  CHI TIET TUNG LENH KHEP KIN — LUAT MOI ({len(trades_new)} giao dich)")
print(f"  BUY: MA_short>MA_long & RSI<{NEW_OVERSOLD} | SELL: MA cat xuong HOAC RSI>{NEW_OVERBOUGHT}")
print("=" * W)
print(f"  {'#':>3}  {'Ngay_mua':<13} {'Gia_mua':>9} {'Ngay_ban':<13} {'Gia_ban':>9} {'Lai_lo%':>9}  Ket_qua")
print("  " + "─" * (W-2))

for i, (bd, bp, sd, sp) in enumerate(trades_new, 1):
    pnl = (sp - bp) / bp * 100
    kq  = "WIN ✓" if pnl > 0 else ("HOA" if pnl == 0 else "LOSS ✗")
    is_last = (i == len(trades_new) and df["sig_new"].iloc[-1] != "SELL")
    close_note = " (tat toan cuoi ky)" if is_last else ""
    print(f"  {i:>3}  {bd.strftime('%Y-%m-%d'):<13} ${bp:>8.2f} {sd.strftime('%Y-%m-%d'):<13} ${sp:>8.2f} {pnl:>+8.2f}%  {kq}{close_note}")

print("  " + "─" * (W-2))

if trades_new:
    wins  = [t for t in trades_new if t[3] > t[1]]
    loses = [t for t in trades_new if t[3] < t[1]]
    avg_win  = np.mean([(t[3]-t[1])/t[1]*100 for t in wins])  if wins  else 0
    avg_loss = np.mean([(t[3]-t[1])/t[1]*100 for t in loses]) if loses else 0
    print(f"  Thang: {len(wins)} | Thua: {len(loses)} | Win rate: {wr_new:.1f}%")
    print(f"  Lai TB moi lenh thang : +{avg_win:.2f}%")
    print(f"  Lo  TB moi lenh thua  : {avg_loss:.2f}%")

print()
print("=" * W)
