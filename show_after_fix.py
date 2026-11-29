"""
show_after_fix.py
Slide: SAU KHI SỬA LUẬT (MATrendRSI, RSI < 40, bỏ confidence)
Mã MSFT — dữ liệu Alpaca IEX
"""
# ── Dữ liệu 4 ngày tiêu biểu (lấy từ kết quả compare_old_vs_new.py) ──────
DAYS = [
    {
        "date": "2026-03-27 09:30:00",
        "close": 356.86,
        "ma_short": 381.17,
        "ma_long":  393.92,
        "rsi":        8.70,
        "signal":   "HOLD",
        "reason":   "Downtrend (MA10<MA30) → chặn bắt đáy RSI=8.70",
    },
    {
        "date": "2026-04-17 09:30:00",
        "close": 422.75,
        "ma_short": 389.48,
        "ma_long":  386.82,
        "rsi":       93.24,
        "signal":   "SELL",
        "reason":   "RSI=93.24 > 70 → 1 lệnh SELL duy nhất, hết xung đột MA",
    },
    {
        "date": "2026-07-16 09:30:00",
        "close": 401.12,
        "ma_short": 389.04,
        "ma_long":  388.82,
        "rsi":       78.88,
        "signal":   "SELL",
        "reason":   "RSI=78.88 > 70 → 1 lệnh SELL duy nhất, không bị BUY đè",
    },
    {
        "date": "2026-11-02 09:30:00",
        "close": 507.00,
        "ma_short": 526.65,
        "ma_long":  523.42,
        "rsi":       27.52,
        "signal":   "BUY",
        "reason":   "MA10>MA30 (Uptrend) & RSI=27.52 < 40 → BUY hợp lệ",
    },
]

W = 76  # chiều rộng khung

def box(text, width=W):
    print("┌" + "─" * (width - 2) + "┐")
    print("│" + text.center(width - 2) + "│")
    print("└" + "─" * (width - 2) + "┘")

def divider(width=W):
    print("─" * width)

# ══════════════════════════════════════════════════════════════════════════
print()
box("SAU KHI SỬA LUẬT  —  MATrendRSI  (RSI < 40, bỏ confidence)")
box("KHỐI 1 — LOG BOT SAU KHI SỬA  |  Mã: MSFT")

print()
print(f"  {'Điều kiện':20s}  BUY : MA_short > MA_long  AND  RSI < 40")
print(f"  {'':20s}  SELL: MA cắt xuống  HOẶC  RSI > 70")
print(f"  {'':20s}  HOLD: tất cả trường hợp còn lại")
print()

for d in DAYS:
    # Tái tạo đúng format log bot (không dùng logger để tránh bị đảo thứ tự)
    ts = d["date"]
    sig_color = d["signal"]
    print(
        f"  {ts} [INFO] trading_bot | MSFT | Close={d['close']:>7.2f} | "
        f"MA10={d['ma_short']:>7.2f} | MA30={d['ma_long']:>7.2f} | "
        f"RSI={d['rsi']:>5.2f} | Signal={sig_color:<4s} | {d['reason']}"
    )

print()
divider()

# ══════════════════════════════════════════════════════════════════════════
print()
box("KHỐI 2 — BẢNG TÓM TẮT  |  222 phiên MSFT  (Alpaca IEX)")

H = f"  {'Chỉ số':<28s} {'Luật cũ (RSI<30)':>18s} {'Luật mới (RSI<40)':>19s}"
print()
print(H)
divider()

rows = [
    ("Tong_BUY",           35,  5),
    ("Tong_SELL",          42, 43),
    ("Tong_HOLD",         145, 174),
    ("Mau_thuan_noi_bo",    2,  0),
]

ICONS = {35: "", 5: "✅ giảm 7x", 42: "", 43: "",
         145: "", 174: "✅ tăng", 2: "", 0: "✅ triệt tiêu"}

for label, old, new in rows:
    icon = ICONS.get(new, "")
    arrow = "→"
    print(f"  {label:<28s} {old:>18d} {arrow}  {new:<6d}  {icon}")

divider()
print(f"\n  Khac_biet_quyet_dinh : 38 / 222 phiên (17.1%) hai luật cho kết quả khác nhau")
print()
