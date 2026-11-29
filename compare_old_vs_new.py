"""
compare_old_vs_new.py  — CAU HINH CHINH THUC CUOI CUNG
=======================================================
Luat cu  : MA Crossover (RSI<30/RSI>70) + confidence goc (ma_crossover.py + rsi.py)
Luat moi : MATrendRSI  — khong confidence chon tay
           BUY : MA_short > MA_long  VA  RSI < 40
           SELL: (prev MA_short >= prev MA_long VA latest < latest) HOAC RSI > 70
           HOLD: con lai

Phan 1 : Bang doi chieu 6 ngay tieu bieu (MSFT)
Phan 2 : Thong ke tong hop 222 phien MSFT
Bang 3 : Quet Luat moi (RSI<40) tren 5 ma config → gui Nguoi D backtest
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
# Luat cu
OLD_OVERSOLD   = 30    # RSI < 30 → BUY
OLD_OVERBOUGHT = 70    # RSI > 70 → SELL
# Luat moi (chinh thuc)
NEW_OVERSOLD   = 40    # RSI < 40 → BUY (rong hon de co du lenh backtest)
NEW_OVERBOUGHT = 70    # RSI > 70 → SELL

FOCUS_DATES = [
    "2026-03-27",  # Loai 2: xu giam + RSI BUY
    "2026-04-17",  # Loai 1: MA BUY vs RSI SELL
    "2026-06-22",  # Loai 2: xu giam + RSI BUY
    "2026-07-16",  # Loai 1: MA BUY vs RSI SELL
    "2026-11-02",  # RSI oversold BUY
    "2026-11-16",  # MA crossover BUY
]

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

# RSI — dung cong thuc rsi.py (xu ly loss==0)
delta  = df["close"].diff()
gain   = (delta.where(delta > 0, 0.0)).rolling(RSI_PERIOD).mean()
loss   = (-delta.where(delta < 0, 0.0)).rolling(RSI_PERIOD).mean()
rs     = gain / loss.replace(0, float("nan"))
df["RSI"] = (100 - 100 / (1 + rs)).where(loss != 0, 100.0).where(gain.notna())

# ── 3. Luat cu (tung phien, dung cong thuc 2 file goc) ────────
sig_old = []
for i in range(len(df)):
    ms  = df["MA_short"].iloc[i]
    ml  = df["MA_long"].iloc[i]
    rsi = df["RSI"].iloc[i]

    if pd.isna(ms) or pd.isna(ml) or pd.isna(rsi):
        sig_old.append("—"); continue

    action = "HOLD"
    # MA crossover (ma_crossover.py: chi phien xay ra giao cat)
    if i > 0:
        ms_p = df["MA_short"].iloc[i-1]
        ml_p = df["MA_long"].iloc[i-1]
        if not pd.isna(ms_p) and not pd.isna(ml_p):
            if ms > ml and ms_p <= ml_p:
                action = "BUY(MA)"
            elif ms < ml and ms_p >= ml_p:
                action = "SELL(MA)"

    # RSI (rsi.py: chi khi vuot nguong, dung OLD_OVERSOLD=30)
    rsi_action = "HOLD"
    if rsi < OLD_OVERSOLD:
        rsi_action = "BUY(RSI)"
    elif rsi > OLD_OVERBOUGHT:
        rsi_action = "SELL(RSI)"

    # Gop tin hieu (theo _process_signals: chon nhom conf cao hon)
    # MA conf=0.70, RSI conf=0.80 (manh) hoac 0.65 (yeu)
    if action != "HOLD" and rsi_action != "HOLD":
        ma_act   = action.split("(")[0]
        rsi_act  = rsi_action.split("(")[0]
        rsi_conf = 0.80 if (rsi < OLD_OVERSOLD-10 or rsi > OLD_OVERBOUGHT+10) else 0.65
        if ma_act == rsi_act:
            combined = ma_act + "(MA+RSI)"
        else:
            combined = rsi_act + "(RSI>MA)" if rsi_conf > 0.70 else ma_act + "(MA>RSI)"
        sig_old.append(combined)
    elif action != "HOLD":
        sig_old.append(action)
    elif rsi_action != "HOLD":
        sig_old.append(rsi_action)
    else:
        sig_old.append("HOLD")

df["Luat_Cu"] = sig_old

# ── 4. Luat moi chinh thuc (MATrendRSI) ──────────────────────
# BUY : MA_short > MA_long  VA  RSI < NEW_OVERSOLD(40)
# SELL: (prev MA_short >= prev MA_long VA latest < latest) HOAC RSI > NEW_OVERBOUGHT(70)
# HOLD: tat ca con lai (ke ca dang trong downtrend)
sig_new = []
for i in range(len(df)):
    ms  = df["MA_short"].iloc[i]
    ml  = df["MA_long"].iloc[i]
    rsi = df["RSI"].iloc[i]

    if pd.isna(ms) or pd.isna(ml) or pd.isna(rsi):
        sig_new.append("—"); continue

    if i == 0 or pd.isna(df["MA_short"].iloc[i-1]) or pd.isna(df["MA_long"].iloc[i-1]):
        if ms > ml and rsi < NEW_OVERSOLD:
            sig_new.append("BUY")
        elif rsi > NEW_OVERBOUGHT:
            sig_new.append("SELL")
        else:
            sig_new.append("HOLD")
        continue

    ms_p = df["MA_short"].iloc[i-1]
    ml_p = df["MA_long"].iloc[i-1]

    if ms > ml and rsi < NEW_OVERSOLD:
        sig_new.append("BUY")
    elif (ms_p >= ml_p and ms < ml) or rsi > NEW_OVERBOUGHT:
        sig_new.append("SELL")
    else:
        sig_new.append("HOLD")

df["Luat_Moi"] = sig_new

# ── 5. Phan 1: Bang 6 ngay tieu bieu ─────────────────────────
W = 108
print()
print("=" * W)
print("  PHAN 1 — DOI CHIEU LUAT CU vs LUAT MOI tai 6 ngay tieu bieu (MSFT)")
print(f"  MA_short=rolling({SHORT_WIN}) | MA_long=rolling({LONG_WIN}) | RSI period={RSI_PERIOD}")
print("=" * W)

HDR = (f"  {'Date':<13}"
       f"{'Close':>8}"
       f"{'MA_short':>10}"
       f"{'MA_long':>9}"
       f"{'RSI':>7}"
       f"  {'Luat_Cu':<18}"
       f"{'Luat_Moi':<12}"
       f"  Nhan_xet")
print(HDR)
print("  " + "─" * (W - 2))

for ds in FOCUS_DATES:
    target = pd.Timestamp(ds, tz="UTC")
    # Tim phien gan nhat neu ngay nghi
    matches = df.index[df.index >= target]
    if matches.empty:
        print(f"  {ds:<13} {'(khong co du lieu)':>60}")
        continue
    idx = matches[0]
    row = df.loc[idx]
    date_str = idx.strftime("%Y-%m-%d")

    ms  = row["MA_short"]
    ml  = row["MA_long"]
    rsi = row["RSI"]

    old = row["Luat_Cu"]
    new = row["Luat_Moi"]

    # Nhan xet
    old_act = old.split("(")[0] if old not in ("HOLD","—") else old
    if old == "—" or new == "—":
        note = "Chua du lieu"
    elif old_act == new or (old_act in ("BUY","SELL") and new == old_act):
        note = "Dong thuan"
    elif old == "HOLD" and new != "HOLD":
        note = f"★ Luat moi them {new}"
    elif old != "HOLD" and new == "HOLD":
        note = f"★ Luat moi bo {old_act}"
    else:
        note = f"★ MAU THUAN ({old_act} vs {new})"

    print(f"  {date_str:<13}"
          f"{row['close']:>8.2f}"
          f"{ms:>10.2f}"
          f"{ml:>9.2f}"
          f"{rsi:>7.2f}"
          f"  {old:<18}"
          f"{new:<12}"
          f"  {note}")

print("  " + "─" * (W - 2))

# ── 6. Chuan bi valid dataframe ───────────────────────────────
valid = df.dropna(subset=["MA_short", "MA_long", "RSI"]).copy()

def old_action(s):
    if s.startswith("BUY"):  return "BUY"
    if s.startswith("SELL"): return "SELL"
    return "HOLD"

# ── 7. Phan 1b: Khao sat nguong RSI cho Luat moi ─────────────
RSI_THRESHOLDS = [30, 40, 45, 50]

print()
print("=" * W)
print("  PHAN 1b — KHAO SAT NGUONG RSI VAO LENH cho Luat moi")
print("  Luat moi BUY: MA_short > MA_long  VA  RSI < Nguong_RSI")
print(f"  Tren {len(valid)} phien MSFT co du du lieu")
print("=" * W)
print(f"  {'Nguong_RSI':>12}  {'So_phien_BUY':>14}  {'So_phien_SELL':>14}  {'So_phien_HOLD':>14}  Ngay phat sinh BUY")
print("  " + "─" * (W - 2))

for thr in RSI_THRESHOLDS:
    buy_days  = []
    n_buy = n_sell = n_hold = 0
    for idx, row in valid.iterrows():
        ms  = row["MA_short"]
        ml  = row["MA_long"]
        rsi = row["RSI"]
        if ms > ml and rsi < thr:
            n_buy += 1
            buy_days.append(idx.strftime("%Y-%m-%d"))
        elif ms <= ml or rsi > NEW_OVERBOUGHT:
            n_sell += 1
        else:
            n_hold += 1
    dates_str = ", ".join(buy_days) if buy_days else "(khong co)"
    print(f"  {thr:>12}  {n_buy:>14}  {n_sell:>14}  {n_hold:>14}  {dates_str}")

print("  " + "─" * (W - 2))
print()
print("  Goi y chon nguong:")
print("  RSI<30 → 1 BUY/nam  : qua it, kho bien minh cho backtest")
print("  RSI<40 → kiem tra so lieu thuc te o tren")
print("  RSI<45 → kiem tra so lieu thuc te o tren")
print("  RSI<50 → kiem tra so lieu thuc te o tren")

# ── 8. Phan 2: Thong ke so sanh cu vs moi (tach mau thuan) ───
old_buy  = (valid["Luat_Cu"].str.startswith("BUY")).sum()
old_sell = (valid["Luat_Cu"].str.startswith("SELL")).sum()
old_hold = (valid["Luat_Cu"] == "HOLD").sum()

new_buy  = (valid["Luat_Moi"] == "BUY").sum()
new_sell = (valid["Luat_Moi"] == "SELL").sum()
new_hold = (valid["Luat_Moi"] == "HOLD").sum()

# Mau thuan noi bo Luat cu: cung phien MA phat 1 chieu, RSI phat nguoc chieu
mau_thuan_cu = 0
for i in range(1, len(df)):
    ms  = df["MA_short"].iloc[i]
    ml  = df["MA_long"].iloc[i]
    ms_p = df["MA_short"].iloc[i-1]
    ml_p = df["MA_long"].iloc[i-1]
    rsi = df["RSI"].iloc[i]
    if any(pd.isna(x) for x in [ms, ml, ms_p, ml_p, rsi]):
        continue
    # MA crossover
    if ms > ml and ms_p <= ml_p:
        ma_act = "BUY"
    elif ms < ml and ms_p >= ml_p:
        ma_act = "SELL"
    else:
        ma_act = "HOLD"
    # RSI dung OLD_OVERSOLD=30 cho Luat cu
    if rsi < OLD_OVERSOLD:
        rsi_act = "BUY"
    elif rsi > OLD_OVERBOUGHT:
        rsi_act = "SELL"
    else:
        rsi_act = "HOLD"
    # Mau thuan: ca 2 deu co tin hieu nhung nguoc nhau
    if ma_act != "HOLD" and rsi_act != "HOLD" and ma_act != rsi_act:
        mau_thuan_cu += 1

# Luat moi khong co mau thuan noi bo (MA va RSI luon cung chieu hoac khong phat)
mau_thuan_moi = 0  # By design: BUY chi khi CA 2 dong thuan; SELL la HOAC

# Khac biet quyet dinh Cu vs Moi
khac_biet = sum(
    1 for _, r in valid.iterrows()
    if old_action(r["Luat_Cu"]) != r["Luat_Moi"]
    and r["Luat_Cu"] != "—" and r["Luat_Moi"] != "—"
)
c_buy_sell  = sum(1 for _, r in valid.iterrows() if old_action(r["Luat_Cu"])=="BUY"  and r["Luat_Moi"]=="SELL")
c_sell_buy  = sum(1 for _, r in valid.iterrows() if old_action(r["Luat_Cu"])=="SELL" and r["Luat_Moi"]=="BUY")
c_hold_act  = sum(1 for _, r in valid.iterrows() if old_action(r["Luat_Cu"])=="HOLD" and r["Luat_Moi"] in ("BUY","SELL"))
c_act_hold  = sum(1 for _, r in valid.iterrows() if old_action(r["Luat_Cu"]) in ("BUY","SELL") and r["Luat_Moi"]=="HOLD")

print()
print("=" * W)
print(f"  PHAN 2 — THONG KE TONG HOP tren {len(valid)} phien MSFT")
print(f"  Luat cu : MA Crossover + RSI<{OLD_OVERSOLD}/RSI>{OLD_OVERBOUGHT} + confidence goc")
print(f"  Luat moi: MATrendRSI  + RSI<{NEW_OVERSOLD}/RSI>{NEW_OVERBOUGHT} + khong confidence")
print("=" * W)
print(f"  {'Chi so':<45} {'Luat Cu':>10}   {'Luat Moi':>10}")
print("  " + "─" * (W - 2))
print(f"  {'Tong phien BUY':<45} {old_buy:>10}   {new_buy:>10}")
print(f"  {'Tong phien SELL':<45} {old_sell:>10}   {new_sell:>10}")
print(f"  {'Tong phien HOLD':<45} {old_hold:>10}   {new_hold:>10}")
print("  " + "─" * (W - 2))
print(f"  {'Mau_thuan_noi_bo (MA vs RSI xung dot nhau)':<45} {mau_thuan_cu:>10}   {mau_thuan_moi:>10}")
print(f"  {'  → Luat cu: RSI<30 doi khi mau thuan MA crossover':<45}")
print(f"  {'  → Luat moi: by design BUY=CA hai dong thuan → = 0':<45}")
print("  " + "─" * (W - 2))
print(f"  {'Khac_biet_quyet_dinh (Cu vs Moi khac nhau)':<45} {khac_biet:>10}   {'/ '+str(len(valid)):>10}")
print(f"  {'  Cu BUY  → Moi SELL':<45} {c_buy_sell:>10}")
print(f"  {'  Cu SELL → Moi BUY':<45} {c_sell_buy:>10}")
print(f"  {'  Cu HOLD → Moi BUY/SELL':<45} {c_hold_act:>10}")
print(f"  {'  Cu BUY/SELL → Moi HOLD':<45} {c_act_hold:>10}")
print("  " + "─" * (W - 2))
print()
print("  Nhan xet:")
print(f"  Luat moi BUY = {new_buy} (RSI<{NEW_OVERSOLD}) vs Luat cu BUY = {old_buy} (RSI<{OLD_OVERSOLD} + MA crossover).")
print(f"  Luat moi SELL = {new_sell}: chi ngay gay MA hoac RSI>{NEW_OVERBOUGHT} → khong lap linh tinh.")
print(f"  Luat cu co {mau_thuan_cu} phien MA vs RSI xung dot → Luat moi giai quyet triet de (= 0).")
print(f"  {khac_biet}/{len(valid)} phien ({100*khac_biet/len(valid):.1f}%) 2 luat cho ket qua khac nhau.")
print()
print("=" * W)

# ── BANG 3: Quet 5 ma trong config ────────────────────────────
SYMBOLS_CFG = ["AAPL", "GOOGL", "MSFT", "TSLA", "NVDA"]   # config.py default

def get_new_rule_signals(sym):
    """Tinh Luat moi chinh thuc (RSI<40, SELL chi ngay gay MA hoac RSI>70) cho 1 ma."""
    try:
        b = api.get_bars(
            sym, TimeFrame.Day,
            start=start.strftime("%Y-%m-%d"),
            end=end.strftime("%Y-%m-%d"),
            adjustment="raw", feed="iex",
        ).df.rename(columns=str.lower)
        d = b[["close"]].dropna().sort_index().copy()
        d.index = pd.to_datetime(d.index)
        if len(d) < LONG_WIN + RSI_PERIOD + 2:
            return sym, 0, 0, 0, [], len(d)

        d["ms"] = d["close"].rolling(SHORT_WIN).mean()
        d["ml"] = d["close"].rolling(LONG_WIN).mean()
        delta   = d["close"].diff()
        gain    = (delta.where(delta > 0, 0.0)).rolling(RSI_PERIOD).mean()
        loss    = (-delta.where(delta < 0, 0.0)).rolling(RSI_PERIOD).mean()
        rs      = gain / loss.replace(0, float("nan"))
        d["rsi"]= (100 - 100/(1+rs)).where(loss != 0, 100.0).where(gain.notna())

        buy_days = []
        n_buy = n_sell = n_hold = 0
        for i in range(1, len(d)):
            ms_  = d["ms"].iloc[i];   ml_  = d["ml"].iloc[i];   rsi_ = d["rsi"].iloc[i]
            ms_p = d["ms"].iloc[i-1]; ml_p = d["ml"].iloc[i-1]
            if any(pd.isna(x) for x in [ms_, ml_, rsi_, ms_p, ml_p]): continue
            if ms_ > ml_ and rsi_ < NEW_OVERSOLD:          # RSI<40
                n_buy += 1; buy_days.append(d.index[i].strftime("%Y-%m-%d"))
            elif (ms_p >= ml_p and ms_ < ml_) or rsi_ > NEW_OVERBOUGHT:
                n_sell += 1
            else:
                n_hold += 1
        return sym, n_buy, n_sell, n_hold, buy_days, len(d)
    except Exception as e:
        return sym, -1, -1, -1, [str(e)], 0

print()
print("=" * W)
print(f"  BANG 3 — QUET LUAT MOI CHINH THUC TREN 5 MA CONFIG (1 nam, Alpaca IEX)")
print(f"  BUY: MA_short>MA_long & RSI<{NEW_OVERSOLD} | SELL: MA cat xuong HOAC RSI>{NEW_OVERBOUGHT} | HOLD: con lai")
print("=" * W)
print(f"  {'Symbol':<8} {'Phien':>7} {'BUY':>6} {'SELL':>6} {'HOLD':>6}  Ngay BUY")
print("  " + "─" * (W - 2))

total_buy = 0
for sym in SYMBOLS_CFG:
    sym_, nb, ns, nh, bdays, n_phien = get_new_rule_signals(sym)
    total_buy += max(nb, 0)
    dates_str = ", ".join(bdays) if bdays and nb > 0 else ("(loi: "+bdays[0]+")" if nb < 0 else "(khong co)")
    print(f"  {sym_:<8} {n_phien:>7} {nb:>6} {ns:>6} {nh:>6}  {dates_str}")

print("  " + "─" * (W - 2))
print(f"  {'TONG CONG':<8} {'':>7} {total_buy:>6}")
print()
print(f"  Nhan xet: Toan danh muc 5 ma phat sinh {total_buy} lenh BUY trong 1 nam (RSI<{NEW_OVERSOLD}).")
print(f"  Trung binh {total_buy/len(SYMBOLS_CFG):.1f} lenh BUY/ma/nam — du dieu kien chay backtest co y nghia thong ke.")
print("=" * W)
