"""
backtest_all_symbols.py
Backtest 5 mã: AAPL, GOOGL, TSLA, NVDA, MSFT
Kế thừa logic từ quick_eval_msft.py + MATrendRSIStrategy
"""
import os, sys
from dotenv import load_dotenv
import pandas as pd
import numpy as np
import alpaca_trade_api as tradeapi
from alpaca_trade_api.rest import TimeFrame

load_dotenv()

API_KEY    = os.getenv("ALPACA_API_KEY",    "PKD6H3DGQMRYL5YVLXDKQMIE3I")
API_SECRET = os.getenv("ALPACA_SECRET_KEY", "35xdSMZWVZhndBGLSFfqdfzqByNkwNZd9E4b4p416omN")
BASE_URL   = "https://paper-api.alpaca.markets"

SYMBOLS    = ["AAPL", "GOOGL", "TSLA", "NVDA", "MSFT"]
INIT_CAP   = 10_000.0
START_DATE = "2025-11-21"
END_DATE   = "2026-11-20"
SHORT_WIN  = 10
LONG_WIN   = 30
RSI_PERIOD = 14

# ── OLD rule params ────────────────────────────────────────────────────────
OLD_OVERSOLD   = 30
OLD_OVERBOUGHT = 70
OLD_MA_CONF    = 0.70

# ── NEW rule params ────────────────────────────────────────────────────────
NEW_OVERSOLD   = 40
NEW_OVERBOUGHT = 70

api = tradeapi.REST(API_KEY, API_SECRET, base_url=BASE_URL, api_version="v2")

# ══════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════

def fetch_bars(symbol: str) -> pd.DataFrame:
    bars = api.get_bars(
        symbol, TimeFrame.Day,
        start=START_DATE,
        end=END_DATE,
        adjustment="raw", feed="iex",
    ).df
    bars.index = pd.to_datetime(bars.index, utc=True).normalize()
    bars.index.name = "date"
    return bars[["close"]].copy()


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["ma_short"] = df["close"].rolling(SHORT_WIN).mean()
    df["ma_long"]  = df["close"].rolling(LONG_WIN).mean()
    # RSI — dùng rolling SMA (giống quick_eval_msft.py, Wilder gốc)
    delta  = df["close"].diff()
    gain   = (delta.where(delta > 0, 0.0)).rolling(RSI_PERIOD).mean()
    loss   = (-delta.where(delta < 0, 0.0)).rolling(RSI_PERIOD).mean()
    rs     = gain / loss.replace(0, float("nan"))
    df["rsi"] = (100 - 100 / (1 + rs)).where(loss != 0, 100.0).where(gain.notna())
    return df.dropna(subset=["ma_short", "ma_long", "rsi"]).reset_index()


# ── OLD rule signal (MA crossover + RSI thresholds + confidence) ───────────
def old_signal_series(df: pd.DataFrame):
    sigs = []
    for i in range(len(df)):
        ms, ml, rsi = df["ma_short"].iloc[i], df["ma_long"].iloc[i], df["rsi"].iloc[i]
        candidates = []
        # MA crossover
        if i > 0:
            pms, pml = df["ma_short"].iloc[i-1], df["ma_long"].iloc[i-1]
            if pms < pml and ms >= ml:
                candidates.append(("BUY",  OLD_MA_CONF))
            elif pms >= pml and ms < ml:
                candidates.append(("SELL", OLD_MA_CONF))
        # RSI
        if rsi < OLD_OVERSOLD:
            conf = 0.80 if rsi < 20 else 0.65
            candidates.append(("BUY",  conf))
        elif rsi > OLD_OVERBOUGHT:
            candidates.append(("SELL", 0.65))
        # pick highest avg confidence
        if not candidates:
            sigs.append("HOLD")
        else:
            buys  = [c for s, c in candidates if s == "BUY"]
            sells = [c for s, c in candidates if s == "SELL"]
            avg_buy  = np.mean(buys)  if buys  else -1
            avg_sell = np.mean(sells) if sells else -1
            if avg_buy >= avg_sell and avg_buy >= 0.5:
                sigs.append("BUY")
            elif avg_sell > avg_buy and avg_sell >= 0.5:
                sigs.append("SELL")
            else:
                sigs.append("HOLD")
    return sigs


# ── NEW rule signal (MATrendRSI) ───────────────────────────────────────────
def new_signal_series(df: pd.DataFrame):
    sigs = []
    for i in range(len(df)):
        ms, ml, rsi = df["ma_short"].iloc[i], df["ma_long"].iloc[i], df["rsi"].iloc[i]
        if i > 0:
            pms, pml = df["ma_short"].iloc[i-1], df["ma_long"].iloc[i-1]
            ma_crossdown = (pms >= pml) and (ms < ml)
        else:
            ma_crossdown = False
        # NEW BUY: uptrend AND oversold
        if ms > ml and rsi < NEW_OVERSOLD:
            sigs.append("BUY")
        # NEW SELL: MA crosses down OR overbought
        elif ma_crossdown or rsi > NEW_OVERBOUGHT:
            sigs.append("SELL")
        else:
            sigs.append("HOLD")
    return sigs


# ══════════════════════════════════════════════════════════════════════════
# Simulation engine
# ══════════════════════════════════════════════════════════════════════════

def simulate(df: pd.DataFrame, signals: list, label: str):
    """Returns (total_return_pct, max_dd_pct, win_rate_pct, n_closed, final_cap, trades)"""
    cap      = INIT_CAP
    holding  = False
    shares   = 0.0
    buy_price = 0.0
    buy_date  = None
    trades   = []
    peak     = INIT_CAP
    max_dd   = 0.0
    closes   = df["close"].tolist()
    dates    = df["date"].tolist()
    last_idx = len(df) - 1
    sell_reason = ""

    for i, sig in enumerate(signals):
        price = closes[i]
        date  = dates[i]

        if not holding and sig == "BUY":
            shares    = cap / price
            buy_price = price
            buy_date  = date
            holding   = True

        elif holding and (sig == "SELL" or i == last_idx):
            if i == last_idx and sig != "SELL":
                reason = "Tat toan cuoi ky"
            elif sig == "SELL":
                # determine reason
                if i > 0:
                    pms = df["ma_short"].iloc[i-1]
                    pml = df["ma_long"].iloc[i-1]
                    ms  = df["ma_short"].iloc[i]
                    ml  = df["ma_long"].iloc[i]
                    rsi = df["rsi"].iloc[i]
                    if (pms >= pml) and (ms < ml):
                        reason = "MA cat xuong"
                    elif rsi > NEW_OVERBOUGHT:
                        reason = "RSI>70"
                    else:
                        reason = "SELL"
                else:
                    reason = "SELL"
            else:
                reason = "Tat toan cuoi ky"

            sell_price = price
            pnl_pct    = (sell_price - buy_price) / buy_price * 100
            cap        = shares * sell_price
            trades.append({
                "buy_date":  buy_date,
                "buy_price": buy_price,
                "sell_date": date,
                "sell_price": sell_price,
                "pnl_pct":   pnl_pct,
                "reason":    reason,
            })
            holding = False
            shares  = 0.0

        # track drawdown on portfolio value
        port_val = (shares * price) if holding else cap
        if port_val > peak:
            peak = port_val
        dd = (peak - port_val) / peak * 100
        if dd > max_dd:
            max_dd = dd

    wins = [t for t in trades if t["pnl_pct"] > 0]
    win_rate = len(wins) / len(trades) * 100 if trades else float("nan")
    total_return = (cap - INIT_CAP) / INIT_CAP * 100
    return total_return, max_dd, win_rate, len(trades), cap, trades


def buy_and_hold(df: pd.DataFrame):
    buy_p  = df["close"].iloc[0]
    sell_p = df["close"].iloc[-1]
    ret    = (sell_p - buy_p) / buy_p * 100
    # drawdown
    prices = df["close"].tolist()
    peak   = prices[0]
    max_dd = 0.0
    for p in prices:
        if p > peak:
            peak = p
        dd = (peak - p) / peak * 100
        if dd > max_dd:
            max_dd = dd
    cap_end = INIT_CAP * (1 + ret / 100)
    return ret, max_dd, cap_end


# ══════════════════════════════════════════════════════════════════════════
# Run all symbols
# ══════════════════════════════════════════════════════════════════════════

results = {}   # symbol -> dict of stats
all_trades_new = {}  # symbol -> list of trades (Luat moi)

print("\nĐang tải dữ liệu từ Alpaca IEX...", flush=True)
for sym in SYMBOLS:
    raw = fetch_bars(sym)
    df  = add_indicators(raw)
    n   = len(df)

    old_sigs = old_signal_series(df)
    new_sigs = new_signal_series(df)

    bh_ret, bh_dd, bh_cap      = buy_and_hold(df)
    old_ret, old_dd, old_wr, old_n, old_cap, _ = simulate(df, old_sigs, "old")
    new_ret, new_dd, new_wr, new_n, new_cap, new_trades = simulate(df, new_sigs, "new")

    results[sym] = {
        "n":       n,
        "bh":      (bh_ret,  bh_dd,  float("nan"), 1,     bh_cap),
        "old":     (old_ret, old_dd, old_wr,       old_n, old_cap),
        "new":     (new_ret, new_dd, new_wr,       new_n, new_cap),
    }
    all_trades_new[sym] = new_trades
    print(f"  {sym:5s} OK — {n} phiên hiệu lực")

# ══════════════════════════════════════════════════════════════════════════
# Print
# ══════════════════════════════════════════════════════════════════════════

W = 95
DIV = "─" * W

def pct(v):
    if np.isnan(v):
        return "   N/A  "
    return f"{v:+7.2f}%"

def money(v):
    return f"${v:>10,.2f}"

def wr(v):
    if np.isnan(v):
        return "  N/A "
    return f"{v:5.1f}%"

STRATEGY_LABEL = {
    "bh":  "Buy & Hold",
    "old": "Luat cu   ",
    "new": "Luat moi  ",
}

# ── BẢNG 1 ────────────────────────────────────────────────────────────────
print(f"\n{'=' * W}")
print(f"  BẢNG 1 — KẾT QUẢ BACKTEST TỪNG MÃ  |  251 phiên nến ngày (Alpaca IEX)")
print(f"  Vốn/mã: ${INIT_CAP:,.0f}  |  Luật cũ: RSI<30/70 + confidence  |  Luật mới: RSI<40, SELL MA↓/RSI>70")
print(f"{'=' * W}")
HDR = f"  {'Symbol':<6} {'Chien_luoc':<11} {'Total_Return%':>14} {'Max_Drawdown%':>14} {'Win_Rate%':>10} {'So_lenh':>8} {'Von_cuoi_$':>12}"
print(HDR)

for sym in SYMBOLS:
    r = results[sym]
    print(f"  {DIV}")
    for key in ["bh", "old", "new"]:
        ret, dd, wrate, nleg, cap = r[key]
        sl = STRATEGY_LABEL[key]
        print(f"  {sym:<6} {sl:<11} {pct(ret):>14} {pct(-dd):>14} {wr(wrate):>10} {nleg:>8} {money(cap):>12}")

print(f"  {DIV}")

# ── BẢNG 2 ────────────────────────────────────────────────────────────────
print(f"\n{'=' * W}")
print(f"  BẢNG 2 — TRUNG BÌNH TOÀN DANH MỤC 5 MÃ  |  Tổng vốn đầu tư: $50,000")
print(f"{'=' * W}")

totals = {"bh": [], "old": [], "new": []}
for sym in SYMBOLS:
    r = results[sym]
    for key in ["bh", "old", "new"]:
        ret, dd, wrate, nleg, cap = r[key]
        totals[key].append((ret, dd, wrate, nleg, cap))

print(f"  {'Chien_luoc':<11} {'Tong_Von_cuoi_$':>16} {'Tong_Return%':>13} {'Avg_MaxDD%':>11} {'Avg_WinRate%':>13} {'Tong_lenh':>10}")
print(f"  {DIV}")
for key in ["bh", "old", "new"]:
    vals = totals[key]
    total_cap  = sum(v[4] for v in vals)
    total_ret  = (total_cap - 50_000) / 50_000 * 100
    avg_dd     = np.mean([v[1] for v in vals])
    wr_vals    = [v[2] for v in vals if not np.isnan(v[2])]
    avg_wr     = np.mean(wr_vals) if wr_vals else float("nan")
    total_legs = sum(v[3] for v in vals)
    sl = STRATEGY_LABEL[key]
    print(f"  {sl:<11} {money(total_cap):>16} {pct(total_ret):>13} {pct(-avg_dd):>11} {wr(avg_wr):>13} {total_legs:>10}")

print(f"  {DIV}")

# ── BẢNG 3 ────────────────────────────────────────────────────────────────
print(f"\n{'=' * W}")
print(f"  BẢNG 3 — CHI TIẾT LỆNH LUẬT MỚI  |  AAPL, GOOGL, TSLA, NVDA")
print(f"  BUY: MA10>MA30 & RSI<40  |  SELL: MA cắt xuống / RSI>70 / Tất toán cuối kỳ")
print(f"{'=' * W}")
HDR3 = f"  {'#':>3} {'Symbol':<6} {'Ngay_mua':<12} {'Gia_mua':>9} {'Ngay_ban':<12} {'Gia_ban':>9} {'Lai_lo%':>8} {'Ket_qua':<8} Ly_do_ban"
print(HDR3)
print(f"  {DIV}")

trade_idx = 0
for sym in ["AAPL", "GOOGL", "TSLA", "NVDA"]:
    trades = all_trades_new[sym]
    if not trades:
        print(f"  {'---':>3} {sym:<6}  (không có lệnh khép kín)")
        continue
    for t in trades:
        trade_idx += 1
        bd = pd.Timestamp(t["buy_date"]).strftime("%Y-%m-%d")  if hasattr(t["buy_date"],  "strftime") else str(t["buy_date"])[:10]
        sd = pd.Timestamp(t["sell_date"]).strftime("%Y-%m-%d") if hasattr(t["sell_date"], "strftime") else str(t["sell_date"])[:10]
        win = "WIN ✓" if t["pnl_pct"] > 0 else "LOSS ✗"
        sign = "+" if t["pnl_pct"] >= 0 else ""
        print(
            f"  {trade_idx:>3} {sym:<6} {bd:<12} ${t['buy_price']:>8.2f} {sd:<12} ${t['sell_price']:>8.2f} "
            f"{sign}{t['pnl_pct']:>6.2f}% {win:<8} {t['reason']}"
        )

print(f"  {DIV}")
print()
