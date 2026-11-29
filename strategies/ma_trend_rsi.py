"""
strategies/ma_trend_rsi.py
==========================
Chien luoc gop MATrendRSI — Luat moi (Nguoi B):
  MA lam bo loc xu huong, RSI lam thoi diem vao lenh.

Luat:
  BUY  : MA_short > MA_long  VA  RSI < 30
  SELL : MA_short <= MA_long  HOAC  RSI > 70
  HOLD : con lai

Khac voi luat cu:
  - Khong gan tay confidence (0.70 / 0.80) — truyen confidence=1.0 de biet day la signal thuc su
  - Khong loc avg_confidence < 0.5 ben trong strategy nay
  - RSI xu ly an toan loss==0 (tranh chia cho 0 / NaN)

Tuong thich voi TradingBot (Nguoi A/C): gan vao self.strategies nhu binh thuong.
Tuong thich voi backtest.py (Nguoi D): import va goi generate_signals(df, symbol).
"""
from datetime import datetime
from typing import List

import pandas as pd

from models import TradingSignal
from .base import TradingStrategy


class MATrendRSIStrategy(TradingStrategy):
    """MA xu huong + RSI thoi diem — Luat moi khong loc confidence."""

    def __init__(
        self,
        short_window: int = 10,
        long_window: int = 30,
        rsi_period: int = 14,
        oversold: float = 40,   # RSI<40 — Luat moi chinh thuc (rong hon <30 de co du lenh)
        overbought: float = 70,
    ):
        super().__init__("MATrendRSI")
        if short_window >= long_window:
            raise ValueError("short_window phai < long_window")
        self.short_window = short_window
        self.long_window  = long_window
        self.rsi_period   = rsi_period
        self.oversold     = oversold
        self.overbought   = overbought

    # ── RSI (xu ly an toan loss==0) ───────────────────────────
    def _rsi(self, prices: pd.Series) -> pd.Series:
        delta = prices.diff()
        gain  = delta.where(delta > 0, 0.0).rolling(self.rsi_period).mean()
        loss  = (-delta.where(delta < 0, 0.0)).rolling(self.rsi_period).mean()
        # loss == 0 → RSI = 100 (gia tang lien tuc, khong co phien giam)
        rs    = gain / loss.replace(0, float("nan"))
        return (100 - 100 / (1 + rs)).where(loss != 0, 100.0).where(gain.notna())

    # ── Signal ────────────────────────────────────────────────
    def generate_signals(self, data: pd.DataFrame, symbol: str) -> List[TradingSignal]:
        min_rows = self.long_window + self.rsi_period + 2
        if len(data) < min_rows:
            return []

        df = data.copy()
        df["_ms"]  = df["close"].rolling(self.short_window).mean()
        df["_ml"]  = df["close"].rolling(self.long_window).mean()
        df["_rsi"] = self._rsi(df["close"])

        row  = df.iloc[-1]
        prev = df.iloc[-2]
        ms, ml, rsi = row["_ms"], row["_ml"], row["_rsi"]
        ms_p, ml_p  = prev["_ms"], prev["_ml"]

        if any(pd.isna(x) for x in [ms, ml, rsi, ms_p, ml_p]):
            return []

        price = float(row["close"])

        # ── Luat moi (da cap nhat) ─────────────────────────────
        # BUY : MA_short > MA_long  VA  RSI < oversold(40)
        if ms > ml and rsi < self.oversold:
            action = "BUY"
            reason = (f"MATrend+RSI: MA_short={ms:.2f} > MA_long={ml:.2f} "
                      f"& RSI={rsi:.1f} < {self.oversold}")

        # SELL: (prev MA_short >= prev MA_long VA latest MA_short < latest MA_long)
        #       HOAC RSI > overbought(70)
        # → Chi bao SELL dung ngay gay xu huong MA (crossover xuong) hoac RSI overbought
        elif (ms_p >= ml_p and ms < ml) or rsi > self.overbought:
            action = "SELL"
            parts  = []
            if ms_p >= ml_p and ms < ml:
                parts.append(f"MA cat xuong: {ms:.2f} < {ml:.2f} (prev {ms_p:.2f}>={ml_p:.2f})")
            if rsi > self.overbought:
                parts.append(f"RSI={rsi:.1f} > {self.overbought}")
            reason = "MATrend+RSI: " + " | ".join(parts)

        # HOLD: tat ca con lai (ke ca dang trong downtrend nhung khong phai ngay gay)
        else:
            return []

        return [TradingSignal(
            symbol    = symbol,
            action    = action,
            price     = price,
            quantity  = self._calculate_quantity(price),
            timestamp = datetime.now(),
            reason    = reason,
            confidence= 1.0,
        )]
