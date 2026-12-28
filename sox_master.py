# -*- coding: utf-8 -*-
"""
sox_master.py — SOX 2000≈2026 통합 분석 v32.3 (Colab/GitHub Actions용, 단일 스크립트)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
v4 변경 (A/B/C/D/E 반영):
  A. 신호 마무리
     - B2(Vol_Accel, 무의미) 제거
     - 검증된 A(A3/A4/A6) 결합 '핵심 위험 스코어'
v5 변경:
  A. 버킷 D 재정의 — 희귀 capitulation → '반등 확인형 바닥'
     - D1 모멘텀반등 (DD<-10% + 5일중 3일 상승)
     - D2 RSI반등 (RSI<40 + 5일전보다 상승)
  B. 단기 고점 정교화
     - '급등 시도 실패' 패턴 감지 (하루 +8% 급등 후 되돌림)
     - 상승일 비중 5일/10일 이동평균
  C. 캘리브레이션
     - 결과 자동 CSV 기록 (sox_log.csv)
     - 과거 재현 (11/20·12/1 시점 모델 vs 실제)
  D. 목표 밴드 정교화
     - 규모 리듬 반영: 목표 밴드 12,272(1.0x) ~ 13,858(1.41x), 중앙 12,928(1.17x)
  E. 피처 확장
     - VIX 기간구조 (VIX/VIX3M, 백워데이션 = 단기 공포)
     - SOXX 자금흐름 (20일 CMF, 음수 = 유출)

섹션: [1]데이터 [2]지표 [3]파동 [4]신호 [5]검증 [6]듀얼템포 [7]시나리오
      [8]변동성프로필 [9]경로 [10]종합판정 [13]저점/고점 3단계
      [14]단기 과열/과매도 OHLC 5단계 [15]TOP3 [16]AI해설

v29: [14]를 OHLC 캔들 패턴 5단계(저점 5 / 고점 5)로 재구성 — 2000년 데이터 활용
v30: [14]를 멀티데이(2~5일) 패턴으로 확장 — 저점 18개 / 고점 18개
v31: [14] 추세 필터(MA20) + ★1~★2 노이즈 분리 + 2000 데이터 가드/캐시
     + 속도·피보나치·2000 아날로그 참고치 + 단계별 캔들 구조 비교 + AI/TOP3 연동
v32: GitHub Actions/PWA용 — 환경변수 API 키 지원 + docs/latest.json 자동 저장
v32.1: [8] 선행종목 idxmin 크래시 수정 (구간 내 전부 NaN인 종목 건너뛰기)
v32.2: 마지막 봉의 종가가 비어서 내려올 때(마감 직후) chart meta로 최신 봉 보완
       — "업데이트해도 어제 날짜"로 보이던 문제 수정
v32.3: [11] 장기 추세(MA50/MA200) · 랠리 질(야간/주간) · 거래량 + burst 트리거 6번째(거래량 1.5x)
       [12] 충격 모듈(조건부: SOX≤-2% & VIX≥+15%일 때만 1999~ 통계 출력)
"""
import warnings
warnings.filterwarnings('ignore')

import os
import json
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timezone
from pandas.tseries.holiday import (AbstractHolidayCalendar, Holiday, nearest_workday,
    USMartinLutherKingJr, USPresidentsDay, USMemorialDay, USLaborDay,
    USThanksgivingDay, GoodFriday)


# ══════════════════════════════════ CONFIG ══════════════════════════════════
CACHE_DIR    = "sox_daily_v21"
REFRESH_DATA = False
LOG_CSV      = "sox_log.csv"

TICKERS = {
    "SOX": "^SOX", "SOXX": "SOXX", "VIX": "^VIX",
    "SPY": "SPY", "TLT": "TLT", "GLD": "GLD", "HYG": "HYG",
    "NVDA": "NVDA", "AMD": "AMD", "AVGO": "AVGO", "TSM": "TSM",
    "MU": "MU", "INTC": "INTC", "QCOM": "QCOM",
    "AMAT": "AMAT", "ASML": "ASML", "LRCX": "LRCX", "KLAC": "KLAC",
    "TXN": "TXN", "ADI": "ADI", "MCHP": "MCHP", "NXPI": "NXPI",
    "MRVL": "MRVL", "ON": "ON", "GFS": "GFS", "ARM": "ARM",
    "MPWR": "MPWR", "SWKS": "SWKS", "QRVO": "QRVO", "TER": "TER",
    "ENTG": "ENTG", "MKSI": "MKSI", "COHR": "COHR", "WOLF": "WOLF",
    "LSCC": "LSCC", "ALAB": "ALAB",
}
LEADERSHIP_TICKERS = ["NVDA", "AMD", "AVGO", "TSM", "MU", "INTC", "QCOM", "KLAC"]
ALL_STOCKS = ["NVDA", "AMD", "AVGO", "TSM", "MU", "INTC", "QCOM",
              "AMAT", "ASML", "LRCX", "KLAC",
              "TXN", "ADI", "MCHP", "NXPI", "MRVL", "ON", "GFS", "ARM",
              "MPWR", "SWKS", "QRVO", "TER", "ENTG", "MKSI", "COHR",
              "WOLF", "LSCC", "ALAB"]

PIVOT_2026 = {
    "peak_1_date": "2026-06-22", "peak_1_price": 14634.72,
    "trough_1_date": "2026-07-29", "trough_1_price": 10447.49,
    "peak_2_date": "2026-10-06", "peak_2_price": 13217.82,
    "trough_2_date": "2026-11-20", "trough_2_price": None,
}

WAVES_2000 = [
    ("1차 하락", "2000-03-10", "2000-04-14"),
    ("1차 반등", "2000-04-14", "2000-04-27"),
    ("2차 하락", "2000-04-28", "2000-05-23"),
    ("2차 반등", "2000-05-23", "2000-06-21"),
    ("3차 하락", "2000-06-21", "2000-07-05"),
    ("3차 반등", "2000-07-05", "2000-07-17"),
    ("4차 하락", "2000-07-17", "2000-08-04"),
]
WAVES_2026 = [
    ("1차 하락", "2026-06-22", "2026-07-29"),
    ("1차 반등", "2026-07-29", "2026-10-06"),
    ("2차 하락", "2026-10-06", "2026-11-20"),
    ("2차 반등", "2026-11-20", None),
]

BUCKET_A_SIGNALS = [
    {"name": "Stock_SOX_Ratio(D1)×VolRatio(D10)", "conds": [("Stock_SOX_Ratio", "D1"), ("VolRatio", "D10")]},
    {"name": "Beta_60d(D9)×Gap_Vol_Ratio(D2)", "conds": [("Beta_60d", "D9"), ("Gap_Vol_Ratio", "D2")]},
    {"name": "Beta_60d(D7)×Vol_SOX(D9)", "conds": [("Beta_60d", "D7"), ("Vol_SOX", "D9")]},
    {"name": "Beta_Chg20(D10)×Beta_60d(D10)", "conds": [("Beta_Chg20", "D10"), ("Beta_60d", "D10")]},
    {"name": "Stock_SOX_Ratio(D2)×Vol_Accel(D10)", "conds": [("Stock_SOX_Ratio", "D2"), ("Vol_Accel", "D10")]},
    {"name": "Vol_SOX_Z(D7)×Vol_Accel(D1)", "conds": [("Vol_SOX_Z", "D7"), ("Vol_Accel", "D1")]},
    {"name": "VolRatio_Z(D7)×Vol_Accel(D1)", "conds": [("VolRatio_Z", "D7"), ("Vol_Accel", "D1")]},
]
# 🆕 v4 A: 검증된 핵심 A 신호 (walk-forward에서 유의했던 A3/A4/A6)
CORE_A_NAMES = {"Beta_60d(D7)×Vol_SOX(D9)", "Beta_Chg20(D10)×Beta_60d(D10)",
                "Vol_SOX_Z(D7)×Vol_Accel(D1)"}

BUCKET_B_THRESHOLDS = {"amd_drop": -15.0, "intc_drop": -15.0,
                       "spread_chg": -15.0, "big_drop": 2}
BUCKET_C_CHECKS = [
    {"name": "VolRatio 극단", "ind": "VolRatio", "extreme": ["D9", "D10"]},
    {"name": "Beta_60d 극단", "ind": "Beta_60d", "extreme": ["D9", "D10"]},
    {"name": "Range_Position 저점", "ind": "Range_Position", "extreme": ["D1", "D2", "D3"]},
]
BUCKET_D_CONFIG = {"crash_dd": -8.0, "extreme_vol": 3.0, "extreme_vix": 25.0,
                   "quiet_dd": -25.0, "quiet_vol": 3.0, "quiet_vix": 25.0,
                   "quiet_days": 15, "extreme_prox": 60}

MONITOR = ["Stock_SOX_Ratio", "VolRatio", "Beta_60d", "Gap_Vol_Ratio", "Vol_SOX",
           "Beta_Chg20", "Vol_SOX_Z", "Vol_Accel", "VolRatio_Z", "Range_Position"]

BURST_SCALE = 1.17
RALLY_SCALE_BAND = (1.00, 1.4120)   # v4 D: 목표 밴드 (1.0x ~ 1.41x)
P_GRIND_BASE = 0.55
P_BURST_BASE = 0.20
P_BREAK_BASE = 0.25
AI_MODEL = "deepseek-chat"
BURST_DAY_TH = 0.08
SIG_MULT = 0.5   # 경로 밴드 σ 배수 (0.3=타이트, 0.5=중간, 1.0=68%)


# ══════════════════════════════════ [1] 데이터 로드 ══════════════════════════════════
class NYSEMarketCalendar(AbstractHolidayCalendar):
    rules = [
        Holiday('New Years Day', month=1, day=1, observance=nearest_workday),
        USMartinLutherKingJr, USPresidentsDay, GoodFriday, USMemorialDay,
        Holiday('Juneteenth', month=6, day=19, observance=nearest_workday, start_date='2022-06-20'),
        Holiday('Independence Day', month=7, day=4, observance=nearest_workday),
        USLaborDay, USThanksgivingDay,
        Holiday('Christmas', month=12, day=25, observance=nearest_workday),
    ]

_nyse_cal = NYSEMarketCalendar()
_MARKET_HOLIDAYS = _nyse_cal.holidays(start='2020-01-01', end='2035-12-31')

def market_bdate_range(start, end=None, periods=None):
    return pd.bdate_range(start=start, end=end, periods=periods, freq='C',
                          holidays=list(_MARKET_HOLIDAYS))

# v32.2: Yahoo가 마지막 봉의 종가를 비워서 내려줄 때(마감 직후) 최신 봉을 보완
#   → 이게 없으면 장 마감 후에도 "어제 날짜"로만 계산되는 문제가 생김
def _append_live_bar(d, ticker):
    """chart API의 마지막 봉(OHLC)과 meta 현재가로 누락/불완전한 최신 봉을 채운다."""
    try:
        import requests
        _url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
        _r = requests.get(_url, params={"range": "5d", "interval": "1d"},
                          headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        _res = _r.json()["chart"]["result"][0]
        _q = _res["indicators"]["quote"][0]
        _px = _res["meta"].get("regularMarketPrice")
        if _px is None:
            return d
        _i = -1
        _day = pd.Timestamp(_res["timestamp"][_i], unit="s", tz="UTC") \
            .tz_convert("America/New_York").normalize().tz_localize(None)
        _o, _h, _l = _q["open"][_i], _q["high"][_i], _q["low"][_i]
        _v = _q["volume"][_i] if _q.get("volume") else None
        if len(d) == 0:
            return d
        if isinstance(d.columns, pd.MultiIndex):
            d.columns = d.columns.get_level_values(0)
        if getattr(d.index, "tz", None) is not None:
            d.index = d.index.tz_localize(None)
        if _day <= d.index[-1].normalize():
            _j = d.index[-1]
            if pd.isna(d.loc[_j, "Close"]):
                d.loc[_j, "Close"] = float(_px)
            if "Open" in d.columns and pd.isna(d.loc[_j, "Open"]) and _o is not None:
                d.loc[_j, "Open"] = float(_o)
            if "High" in d.columns and pd.isna(d.loc[_j, "High"]) and _h is not None:
                d.loc[_j, "High"] = float(_h)
            if "Low" in d.columns and pd.isna(d.loc[_j, "Low"]) and _l is not None:
                d.loc[_j, "Low"] = float(_l)
            if "Volume" in d.columns and pd.isna(d.loc[_j, "Volume"]) and _v is not None:
                d.loc[_j, "Volume"] = float(_v)
            if "Adj Close" in d.columns and pd.isna(d.loc[_j, "Adj Close"]):
                d.loc[_j, "Adj Close"] = float(_px)
            return d
        d.loc[_day, "Open"] = float(_o) if _o is not None else np.nan
        d.loc[_day, "High"] = float(_h) if _h is not None else np.nan
        d.loc[_day, "Low"] = float(_l) if _l is not None else np.nan
        d.loc[_day, "Close"] = float(_px)
        if "Adj Close" in d.columns:
            d.loc[_day, "Adj Close"] = float(_px)
        if "Volume" in d.columns and _v is not None:
            d.loc[_day, "Volume"] = float(_v)
        return d.sort_index()
    except Exception:
        return d


def load_ticker(ticker, cache_name=None, force_refresh=False, start="2020-01-01"):
    if cache_name is None:
        cache_name = ticker.replace("^", "").replace("-", "_").replace(".", "_")
    path = f"{CACHE_DIR}/{cache_name}.csv"
    need_refresh = force_refresh or not os.path.exists(path)
    if not need_refresh:
        try:
            if pd.read_csv(path, index_col=0, parse_dates=True).index[-1].date() < datetime.now().date():
                need_refresh = True
        except Exception:
            need_refresh = True
    if need_refresh:
        try:
            d = yf.download(ticker, start=start, progress=False, auto_adjust=True, multi_level_index=False)
            d = _append_live_bar(d, ticker)   # v32.2: 마지막 봉 종가 누락 보완
            if len(d) > 0:
                os.makedirs(CACHE_DIR, exist_ok=True)
                d.to_csv(path)
                return d
        except Exception:
            pass
    if os.path.exists(path):
        return pd.read_csv(path, index_col=0, parse_dates=True)
    return pd.DataFrame()

def get_close(d):
    if len(d) == 0:
        return None
    if isinstance(d.columns, pd.MultiIndex):
        return d["Close"].iloc[:, 0].astype(float)
    return d["Close"].astype(float) if "Close" in d.columns else d.iloc[:, 0].astype(float)


print("=" * 90)
print(f"📡 SOX 통합 분석 v32.3 — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
print("   신호(핵심A) + D검증 + 단기고점 + CSV + 밴드 + VIX/SOXX + AI")
print("=" * 90)

print("\n[1] 📥 데이터 로드...")
data = {}
for name, tk in TICKERS.items():
    d = load_ticker(tk, force_refresh=REFRESH_DATA)
    if len(d) > 0:
        c = get_close(d)
        if c is not None:
            data[name] = c

sox_ohlcv = load_ticker("^SOX", cache_name="SOX_ohlcv", force_refresh=REFRESH_DATA)
df = pd.DataFrame(data).dropna(subset=["SOX", "SOXX"])
if len(sox_ohlcv) > 0:
    if isinstance(sox_ohlcv.columns, pd.MultiIndex):
        sox_ohlcv.columns = sox_ohlcv.columns.get_level_values(0)
    for col in ["High", "Low", "Open"]:
        if col in sox_ohlcv.columns:
            df[f"SOX_{col}"] = sox_ohlcv[col].reindex(df.index).astype(float)

# 🆕 v4 E: VIX3M(기간구조) + SOXX OHLCV(자금흐름 CMF)
vix3m = load_ticker("^VIX3M", cache_name="VIX3M", force_refresh=REFRESH_DATA)
if len(vix3m) > 0:
    v3 = get_close(vix3m)
    if v3 is not None:
        df["VIX3M"] = v3.reindex(df.index).astype(float)
        df["VIX_Term"] = (df["VIX"] / df["VIX3M"] - 1) * 100   # +면 백워데이션(단기 공포)

soxx_ohlcv = load_ticker("SOXX", cache_name="SOXX_ohlcv", force_refresh=REFRESH_DATA)
if len(soxx_ohlcv) > 0:
    if isinstance(soxx_ohlcv.columns, pd.MultiIndex):
        soxx_ohlcv.columns = soxx_ohlcv.columns.get_level_values(0)
    for need in ["High", "Low", "Close", "Volume"]:
        if need not in soxx_ohlcv.columns:
            soxx_ohlcv = pd.DataFrame()
            break
    if len(soxx_ohlcv) > 0:
        h = soxx_ohlcv["High"].astype(float)
        l = soxx_ohlcv["Low"].astype(float)
        c = soxx_ohlcv["Close"].astype(float)
        v = soxx_ohlcv["Volume"].astype(float)
        hl = (h - l).replace(0, np.nan)
        mfm = ((c - l) - (h - c)) / hl
        mfv = mfm * v
        df["SOXX_CMF"] = (mfv.rolling(20).sum() / v.rolling(20).sum()).reindex(df.index)
        df["SOXX_Vol"] = v.reindex(df.index)   # v32.3: 거래량 조건용

# v31: 2000 데이터 캐시 + 가드 (로드 실패 시 크래시 방지)
_p2000 = f"{CACHE_DIR}/SOX_2000.csv"
if os.path.exists(_p2000):
    df_2000_raw = pd.read_csv(_p2000, index_col=0, parse_dates=True)
else:
    try:
        df_2000_raw = yf.download('^SOX', start='2000-01-01', end='2002-12-31',
                                  progress=False, auto_adjust=False, multi_level_index=False)
    except Exception:
        df_2000_raw = pd.DataFrame()
    if len(df_2000_raw) > 0:
        os.makedirs(CACHE_DIR, exist_ok=True)
        df_2000_raw.to_csv(_p2000)
if isinstance(df_2000_raw.columns, pd.MultiIndex):
    df_2000_raw.columns = df_2000_raw.columns.get_level_values(0)
if len(df_2000_raw) > 0 and "Close" in df_2000_raw.columns:
    df_2000 = df_2000_raw['Close'].squeeze().dropna()
else:
    df_2000 = pd.Series(dtype=float)
    print("  ⚠️ 2000년 데이터 없음 — 일부 분석(파동비교)은 기본값으로 대체됩니다")
print(f"  ✅ 2020~2026: {len(df)}일 | 2000~2002: {len(df_2000)}일 | VIX3M/CMF: "
      f"{'OK' if 'VIX_Term' in df.columns else 'X'}/{('OK' if 'SOXX_CMF' in df.columns else 'X')}")


# ══════════════════════════════════ [2] 지표 계산 ══════════════════════════════════
print("\n[2] 🔧 지표 계산...")
df["SOX_Ret"] = df["SOX"].pct_change() * 100
df["SPY_Ret"] = df["SPY"].pct_change() * 100
for s in ALL_STOCKS:
    if s in df.columns:
        df[f"{s}_Ret"] = df[s].pct_change() * 100

df["Vol_SOX"] = df["SOX_Ret"].rolling(20).std()
df["Vol_SOXX"] = df["SOXX"].pct_change().rolling(20).std() * 100
df["VolRatio"] = df["Vol_SOXX"] / df["Vol_SOX"]
for s in ALL_STOCKS:
    if f"{s}_Ret" in df.columns:
        df[f"{s}_Vol20"] = df[f"{s}_Ret"].rolling(20).std()
vol_cols = [f"{s}_Vol20" for s in ALL_STOCKS if f"{s}_Vol20" in df.columns]
df["Avg_Stock_Vol"] = df[vol_cols].mean(axis=1)

cov = df["SOX_Ret"].rolling(60).cov(df["SPY_Ret"])
var = df["SPY_Ret"].rolling(60).var()
df["Beta_60d"] = cov / var
df["Beta_Chg20"] = df["Beta_60d"] - df["Beta_60d"].shift(20)
df["Vol_SOX_Z"] = (df["Vol_SOX"] - df["Vol_SOX"].rolling(60).mean()) / df["Vol_SOX"].rolling(60).std()
df["VolRatio_Z"] = (df["VolRatio"] - df["VolRatio"].rolling(60).mean()) / df["VolRatio"].rolling(60).std()

if "SOX_Open" in df.columns:
    df["Gap"] = (df["SOX_Open"] / df["SOX"].shift(1) - 1) * 100
    df["Gap_Vol"] = df["Gap"].rolling(20).std()
    df["Gap_Vol_Ratio"] = df["Gap_Vol"].rolling(5).mean() / df["Gap_Vol"].rolling(60).mean()

df["Stock_SOX_Ratio"] = df["Avg_Stock_Vol"] / df["Vol_SOX"]
df["Vol_Accel"] = df["Vol_SOX"] - df["Vol_SOX"].shift(5)
roll_min = df["SOX"].rolling(252).min()
roll_max = df["SOX"].rolling(252).max()
df["Range_Position"] = (df["SOX"] - roll_min) / (roll_max - roll_min) * 100

def _cum_ret(x):
    return (1 + x / 100).prod() - 1

for s in LEADERSHIP_TICKERS:
    if f"{s}_Ret" in df.columns:
        df[f"{s}_Excess"] = (df[f"{s}_Ret"].rolling(20).apply(_cum_ret, raw=True) * 100
                             - df["SOX_Ret"].rolling(20).apply(_cum_ret, raw=True) * 100)
        df[f"{s}_Excess_Chg5"] = df[f"{s}_Excess"] - df[f"{s}_Excess"].shift(5)
LEAD_COLS = [f"{s}_Excess_Chg5" for s in LEADERSHIP_TICKERS if f"{s}_Excess_Chg5" in df.columns]
df["Big_Drop_Count"] = (df[LEAD_COLS] < BUCKET_B_THRESHOLDS["intc_drop"]).sum(axis=1)

df["Spread_AMD_NVDA"] = df["AMD_Excess"] - df["NVDA_Excess"]
df["Spread_Chg5"] = df["Spread_AMD_NVDA"] - df["Spread_AMD_NVDA"].shift(5)

_BD = BUCKET_D_CONFIG
df["Peak_60d"] = df["SOX"].rolling(60).max()
df["DD_60d"] = (df["SOX"] / df["Peak_60d"] - 1) * 100
df["In_Crash"] = ((df["DD_60d"] < _BD["crash_dd"]) &
                  ((df["SOX"] < df["SOX"].shift(10)) | (df["SOX"].pct_change(10) * 100 < -5))).fillna(False)
_d = 0
_days = []
for i in range(len(df)):
    _d = _d + 1 if df["In_Crash"].iloc[i] else 0
    _days.append(_d)
df["Days_In_Crash"] = _days
df["Crash_Type"] = np.where(df["In_Crash"],
    np.where((df["Vol_SOX"] > _BD["extreme_vol"]) & (df["VIX"] > _BD["extreme_vix"]), "Extreme", "Quiet"), None)
df["Vol_5d"] = df["SOX_Ret"].rolling(5).std()
df["Vol_Ratio_5_20"] = df["Vol_5d"] / df["Vol_SOX"]
df["VIX_10d_max"] = df["VIX"].rolling(10).max()
df["VIX_peak_days_ago"] = df["VIX"].rolling(10).apply(lambda x: len(x) - 1 - np.argmax(x), raw=True)
df["VIX_From_Peak"] = df["VIX_10d_max"] - df["VIX"]
df["Max_Drop_3d"] = df["SOX_Ret"].rolling(3).min()

def _extreme_bottom_score(row):
    if row["Crash_Type"] != "Extreme":
        return np.nan
    score = total = 0.0
    if pd.notna(row["DD_60d"]):
        score += np.clip((abs(row["DD_60d"]) - 20) / 20, 0, 1) * 25
    total += 25
    if pd.notna(row["VIX_peak_days_ago"]) and pd.notna(row["VIX_From_Peak"]):
        if row["VIX_peak_days_ago"] <= 5 and row["VIX_From_Peak"] >= 3:
            score += min(row["VIX_From_Peak"] / 10, 1.0) * 25
    total += 25
    if pd.notna(row["Vol_Ratio_5_20"]):
        r = row["Vol_Ratio_5_20"]
        if r < 0.7: score += 25
        elif r < 0.9: score += 18
        elif r < 1.1: score += 8
    total += 25
    if pd.notna(row["Max_Drop_3d"]):
        if row["Max_Drop_3d"] < -5: score += 15
        elif row["Max_Drop_3d"] < -3: score += 8
    total += 15
    if pd.notna(row["Days_In_Crash"]):
        score += np.clip(row["Days_In_Crash"] / 20, 0, 1) * 10
    total += 10
    return score / total * 100 if total > 0 else np.nan

df["Extreme_Prox"] = df.apply(_extreme_bottom_score, axis=1)

# 🆕 v5: 반등 확인형 바닥 감지용 지표
def calc_rsi(p, w=14):
    d = p.diff()
    g = d.where(d > 0, 0).rolling(w).mean()
    l = -d.where(d < 0, 0).rolling(w).mean()
    return 100 - 100 / (1 + g / l.replace(0, np.nan))
df["RSI"] = calc_rsi(df["SOX"])
df["Up5"] = (df["SOX_Ret"] > 0).rolling(5).mean()
df["Up10"] = (df["SOX_Ret"] > 0).rolling(10).mean()

# v27: 볼린저 %B, 스토캐스틱, 연속상승일 (저점/고점 판별용)
_sd20 = df["SOX"].rolling(20).std()
df["Boll_B"] = (df["SOX"] - (df["SOX"].rolling(20).mean() - 2*_sd20)) / (4*_sd20) * 100
_L14 = df["SOX"].rolling(14).min(); _H14 = df["SOX"].rolling(14).max()
df["StochK"] = (df["SOX"] - _L14) / (_H14 - _L14) * 100
_consec = np.zeros(len(df)); _c = 0
for _i in range(len(df)):
    _c = _c + 1 if df["SOX_Ret"].iloc[_i] > 0 else 0
    _consec[_i] = _c
df["ConsecUp"] = _consec
print("  ✅ 지표 완료")


# ══════════════════════════════════ [3] 파동 심층 비교 ══════════════════════════════════
print("\n" + "=" * 90)
print("[3] 📐 2000 vs 2026 파동 심층 비교 (실제 데이터)")
print("=" * 90)

def wave_stats(s, a, b):
    x = s.loc[a:b]
    if len(x) < 2:
        return None
    ret = x.iloc[-1] / x.iloc[0] - 1
    daily = x.pct_change().dropna()
    n = len(x)
    k = max(1, n // 3)
    first = x.iloc[k] / x.iloc[0] - 1 if k < n else ret
    return {"days": len(x) - 1, "ret": ret, "max_dd": (x / x.cummax() - 1).min(),
            "max_day": daily.max(), "min_day": daily.min(), "std": daily.std(),
            "frac_first": first / ret if abs(ret) > 1e-9 else np.nan,
            "start_price": x.iloc[0], "end_price": x.iloc[-1]}

print(f"\n{'파동':<10} | {'기간':>5} | {'등락률':>8} | {'최대낙폭':>8} | {'일별std':>7} | {'앞1/3비중':>8} | {'속도':>6}")
print("-" * 88)
w2k = {}
for name, a, b in WAVES_2000:
    w = wave_stats(df_2000, a, b)
    if w:
        w2k[name] = w
        print(f"{name:<10} | {w['days']:>4}일 | {w['ret']*100:>+7.2f}% | {w['max_dd']*100:>+7.1f}% | "
              f"{w['std']*100:>6.2f}% | {w['frac_first']*100:>+7.0f}% |")
print("-" * 88)
w26 = {}
for name, a, b in WAVES_2026:
    b_ = b if b is not None else df.index[-1].strftime("%Y-%m-%d")
    w = wave_stats(df["SOX"], a, b_)
    if w:
        w26[name] = w
        dur_ratio = ""
        if name in w2k:
            dur_ratio = f"{w['days']/w2k[name]['days']:.1f}×"
        print(f"{name:<10} | {w['days']:>4}일 | {w['ret']*100:>+7.2f}% | {w['max_dd']*100:>+7.1f}% | "
              f"{w['std']*100:>6.2f}% | {w['frac_first']*100:>+7.0f}% | {dur_ratio:>6}")

if "2차 하락" in w2k and "2차 하락" in w26:
    dur_ratio = w26["2차 하락"]["days"] / w2k["2차 하락"]["days"]
    print(f"\n  ★ 2차 하락 기간비: {w2k['2차 하락']['days']}일 → {w26['2차 하락']['days']}일 = {dur_ratio:.2f}×")
else:
    dur_ratio = 2.0
if "2차 반등" in w2k:
    rally_days_est = int(round(w2k["2차 반등"]["days"] * dur_ratio))
    print(f"  ★ 이 비율로 2차 반등 기간 추정: {w2k['2차 반등']['days']}일 × {dur_ratio:.2f} = 약 {rally_days_est}일")
else:
    rally_days_est = 39
    print(f"  ⚠️ 2000 데이터 없음 — 2차 반등 기간 추정 기본값 {rally_days_est}일 사용")

print("\n  2차 반등 누적 진행률 (0→1 정규화):")
def cumfrac(s, a, b=None):
    if len(s) == 0:
        return np.array([0.0])
    if b is None:
        b = s.index[-1].strftime("%Y-%m-%d")
    x = s.loc[a:b]
    ret = x.pct_change().dropna().values
    if len(ret) == 0:
        return np.array([0.0])
    cum = np.cumprod(1 + ret) - 1
    total = cum[-1]
    return cum / total if abs(total) > 1e-9 else cum * 0

f2k = cumfrac(df_2000, "2000-05-23", "2000-06-21")
f26 = cumfrac(df["SOX"], "2026-11-20", None)
print(f"  {'경과':>6} | {'2000':>8} | {'2026':>8}")
for i in range(1, 11):
    t = i / 10
    a = f2k[min(int(round(t * (len(f2k) - 1))), len(f2k) - 1)]
    b = f26[min(int(round(t * (len(f26) - 1))), len(f26) - 1)]
    print(f"  {t*100:>5.0f}% | {a*100:>+7.1f}% | {b*100:>+7.1f}%")

print("\n  2000 2차 반등 '정점 이후' 전개 (참고):")
if len(df_2000) > 0:
    post = df_2000.loc["2000-06-21":]
    post_ret = post / post.iloc[0] - 1
    for d in [5, 10, 20, 60, 90]:
        if d < len(post):
            print(f"    정점+{d:>2}거래일: {post_ret.iloc[d]*100:>+7.1f}%")
else:
    print("    (2000 데이터 없음 — 생략)")

# v31: 2000 vs 2026 단계별 캔들 구조 (그라인드 vs 급등)
if len(df_2000) > 0 and "SOX_Open" in df.columns and "Open" in df_2000_raw.columns:
    def _phc(oo, hh, ll, cc, a_, b_):
        xc = cc.loc[a_:b_] if b_ else cc.loc[a_:]
        if len(xc) < 2:
            return None
        xo = oo.reindex(xc.index); pb = xc.shift(1)
        bd = (xc - xo) / pb * 100
        rr = xc.pct_change() * 100
        return (len(xc), (xc.iloc[-1] / xc.iloc[0] - 1) * 100,
                (bd >= 2.5).mean() * 100, (bd <= -2.5).mean() * 100, rr.std() * 100)
    print("\n  📊 단계별 캔들 구조 (2000 vs 2026) — 장대양봉/장대음봉/변동성")
    print(f"  {'구간':<10}{'연도':<6}{'일수':>4}{'등락':>9}{'장대양':>7}{'장대음':>7}{'std':>7}")
    _ph_pairs = [("1차 하락", "2000-03-10", "2000-04-14", "2026-06-22", "2026-07-29"),
                 ("1차 반등", "2000-04-14", "2000-04-27", "2026-07-29", "2026-10-06"),
                 ("2차 하락", "2000-04-28", "2000-05-23", "2026-10-06", "2026-11-20"),
                 ("2차 반등", "2000-05-23", "2000-06-21", "2026-11-20", None)]
    for _pn, _a2, _b2, _a6, _b6 in _ph_pairs:
        _s2 = _phc(df_2000_raw["Open"], df_2000_raw["High"], df_2000_raw["Low"], df_2000_raw["Close"], _a2, _b2)
        _s6 = _phc(df["SOX_Open"], df["SOX_High"], df["SOX_Low"], df["SOX"], _a6, _b6)
        if _s2:
            print(f"  {_pn:<10}{'2000':<6}{_s2[0]:>4}{_s2[1]:>+8.1f}%{_s2[2]:>6.0f}%{_s2[3]:>6.0f}%{_s2[4]:>6.1f}%")
        if _s6:
            print(f"  {'':<10}{'2026':<6}{_s6[0]:>4}{_s6[1]:>+8.1f}%{_s6[2]:>6.0f}%{_s6[3]:>6.0f}%{_s6[4]:>6.1f}%")


# ══════════════════════════════════ [4] 신호 판정 (오늘) ══════════════════════════════════
print("\n" + "=" * 90)
print("[4] 🚦 Part 1 신호 판정 (오늘, v4 핵심A 가중)")
print("=" * 90)
valid = df.dropna(subset=["SOX_Ret", "Vol_SOX"])
latest = valid.iloc[-1]

thresholds = {}
for ind in MONITOR:
    if ind not in valid.columns:
        continue
    hist = valid[ind].iloc[:-1].dropna()
    if len(hist) < 100:
        continue
    thresholds[ind] = [hist.quantile(q) for q in np.arange(0.1, 1.0, 0.1)]

def _decile(val, th):
    if pd.isna(val) or th is None:
        return None
    for i, q in enumerate(th):
        if val <= q:
            return f"D{i+1}"
    return "D10"

today_dec = {ind: _decile(latest.get(ind, np.nan), th) for ind, th in thresholds.items()}
active_a = [s for s in BUCKET_A_SIGNALS if all(today_dec.get(i) == d for i, d in s["conds"])]
core_a = [s for s in active_a if s["name"] in CORE_A_NAMES]
core_a_count = len(core_a)

_BT = BUCKET_B_THRESHOLDS
# v4 A: B2(Vol_Accel) 제거
b_checks = [
    ("AMD 붕괴", latest.get("AMD_Excess_Chg5", 0) < _BT["amd_drop"]),
    ("AMD-NVDA 스프레드 급락", latest.get("Spread_Chg5", 0) < _BT["spread_chg"]),
    ("INTC 붕괴", latest.get("INTC_Excess_Chg5", 0) < _BT["intc_drop"]),
    ("다종목 붕괴", latest.get("Big_Drop_Count", 0) >= _BT["big_drop"]),
]
active_b = [name for name, hit in b_checks if hit]
active_c = [c["name"] for c in BUCKET_C_CHECKS if today_dec.get(c["ind"]) in c["extreme"]]
if pd.notna(latest.get("NVDA_Excess")) and latest["NVDA_Excess"] < -5:
    active_c.append("NVDA 상대 약세")
if pd.notna(latest.get("AMD_Excess")) and latest["AMD_Excess"] < 0:
    active_c.append("AMD 상대 약세")

# 🆕 v4 E: VIX 기간구조 역전 / SOXX 자금 유출
vix_term_now = latest.get("VIX_Term", np.nan)
cmf_now = latest.get("SOXX_CMF", np.nan)
if pd.notna(vix_term_now) and vix_term_now > 0:
    active_c.append(f"VIX 기간구조 역전(+{vix_term_now:.0f}%)")
if pd.notna(cmf_now) and cmf_now < -0.05:
    active_c.append(f"SOXX 자금 유출(CMF {cmf_now:+.2f})")

n_a, n_b = len(active_a), len(active_b)
other_a = n_a - core_a_count
sig_weight = core_a_count * 3 + other_a * 1 + n_b * 1   # 핵심A=3점, 기타A/B=1점
if sig_weight >= 4: judgment = "🚨🚨 극위험"
elif sig_weight == 3: judgment = "🚨 위험"
elif sig_weight == 2: judgment = "⚠️ 경계"
elif len(active_c) >= 3: judgment = "🟡 주의"
else: judgment = "✅ 안전"

print(f"  A:{n_a}(핵심{core_a_count})  B:{n_b}  C:{len(active_c)}  →  가중 {sig_weight}  →  {judgment}")
if core_a: print(f"  🔴 핵심A 발동: {', '.join(s['name'] for s in core_a)}")
if active_a: print(f"  A 발동: {', '.join(s['name'] for s in active_a)}")
if active_b: print(f"  B 발동: {', '.join(active_b)}")
if active_c: print(f"  C 발동: {', '.join(active_c)}")


# ══════════════════════════════════ [5] 신호 검증 (walk-forward) ══════════════════════════════════
print("\n" + "=" * 90)
print("[5] 🧪 신호 검증 (walk-forward, lookahead 없는 확장윈도우 데실)")
print("=" * 90)

def expanding_decile(series, min_periods=252):
    vals = series.to_numpy(dtype=float)
    n = len(vals)
    out = np.full(n, np.nan)
    for t in range(1, n):
        hist = vals[:t]
        hist = hist[~np.isnan(hist)]
        if len(hist) < min_periods:
            continue
        qs = np.quantile(hist, np.arange(0.1, 1.0, 0.1))
        v = vals[t]
        if np.isnan(v):
            continue
        d = 10
        for i, q in enumerate(qs):
            if v <= q:
                d = i + 1
                break
        out[t] = d
    return out

print("  🔢 확장윈도우 데실 계산 중 (수 분 소요 가능)...")
for ind in MONITOR:
    if ind in df.columns:
        df[f"{ind}_dec"] = expanding_decile(df[ind])

close = df["SOX"].to_numpy(dtype=float)
n = len(close)
H = 10
fwd_min = np.full(n, np.nan)
fwd_ret = np.full(n, np.nan)
for t in range(n - H):
    seg = close[t + 1:t + H + 1] / close[t] - 1.0
    fwd_min[t] = seg.min()
    fwd_ret[t] = seg[-1]

base_mask = ~np.isnan(fwd_min)
base_p5 = float((fwd_min[base_mask] <= -0.05).mean() * 100)

def summarize(fire_mask, label):
    m = fire_mask & base_mask
    nf = int(m.sum())
    if nf == 0:
        return f"{label:<34} 발동 {0}일"
    p5 = float((fwd_min[m] <= -0.05).mean() * 100)
    mean10 = float(np.nanmean(fwd_ret[m]) * 100)
    lift = p5 / base_p5 if base_p5 > 0 else np.nan
    idx = np.where(m)[0]
    n_ep = 1
    for i in range(1, len(idx)):
        if idx[i] - idx[i - 1] > 5:
            n_ep += 1
    p0 = base_p5 / 100
    x = int((fwd_min[m] <= -0.05).sum())
    se = np.sqrt(p0 * (1 - p0) / nf)
    z = (x / nf - p0) / se if se > 0 else np.nan
    return (f"{label:<34} 발동 {nf:>4}일(에피 {n_ep:>2}) | P-5% {p5:>5.1f}% | "
            f"Lift {lift:>4.2f}x | 평균10d {mean10:>+6.2f}% | z {z:>+5.2f}")

print(f"\n  베이스라인 P(-5%@10d) = {base_p5:.1f}%")
print(f"  z > +1.96 = 유의, Lift > 1 = 위험신호로 유효, 에피 < 10 = 표본 부족")
print("\n  [버킷 A] (🔴 = 핵심A)")
for sig in BUCKET_A_SIGNALS:
    m = np.ones(n, dtype=bool)
    ok = True
    for ind, dreq in sig["conds"]:
        col = f"{ind}_dec"
        if col not in df.columns:
            ok = False
            break
        m &= (df[col].to_numpy(dtype=float) == int(dreq[1:]))
    if ok:
        tag = "🔴" if sig["name"] in CORE_A_NAMES else "  "
        print("  " + tag + " " + summarize(m, sig["name"]))

print("\n  [버킷 B] (v4: B2 제거)")
for name, m in [("B1 AMD붕괴", (df["AMD_Excess_Chg5"] < -15).to_numpy()),
                ("B3 스프레드급락(-15p)", (df["Spread_Chg5"] < -15).to_numpy()),
                ("B4 INTC붕괴", (df["INTC_Excess_Chg5"] < -15).to_numpy()),
                ("B5 다종목붕괴", (df["Big_Drop_Count"] >= 2).to_numpy())]:
    print("  " + summarize(m.astype(bool), name))

# 🆕 v4 A: 버킷 D(바닥 신호) 검증 — 발동 후 상승해야 유효
print("\n  [버킷 D] 반등 확인형 바닥 (발동 후 상승해야 유효)")
d_mom = ((df["DD_60d"] < -10) & (df["Up5"] >= 0.6)).to_numpy()
d_rsi = ((df["RSI"] < 40) & (df["RSI"] > df["RSI"].shift(5))).to_numpy()
for name, m in [("D1 모멘텀반등(DD<-10%·3/5상승)", d_mom),
                ("D2 RSI반등(RSI<40·상승전환)", d_rsi)]:
    mm = m & base_mask
    if mm.sum() == 0:
        print(f"  {name:<34} 발동 {0}일")
        continue
    mean10 = float(np.nanmean(fwd_ret[mm]) * 100)
    p_pos = float((fwd_ret[mm] > 0).mean() * 100)
    p_down5 = float((fwd_min[mm] <= -0.05).mean() * 100)
    print(f"  {name:<34} 발동 {int(mm.sum()):>3}일 | 평균10d {mean10:>+6.2f}% | "
          f"P(상승) {p_pos:>4.0f}% | P(-5%) {p_down5:>4.0f}%")


# ══════════════════════════════════ [6] 듀얼 템포 리듬 엔진 ══════════════════════════════════
print("\n" + "=" * 90)
print("[6] 🩺 듀얼 템포 리듬 엔진 (burst vs grind) + 목표 밴드")
print("=" * 90)
CURRENT_DATE = df.index[-1]
CURRENT_PRICE = float(df["SOX"].iloc[-1])
peak2_price = PIVOT_2026["peak_2_price"]
TROUGH_2_DATE = pd.Timestamp(PIVOT_2026["trough_2_date"])
_sox_series = df["SOX"].dropna()
TROUGH_2_PRICE = float(_sox_series.asof(TROUGH_2_DATE)) if TROUGH_2_DATE <= CURRENT_DATE else peak2_price * (1 - 0.2577)

elapsed = len(market_bdate_range(start=TROUGH_2_DATE + pd.Timedelta(days=1), end=CURRENT_DATE))
actual_return = CURRENT_PRICE / TROUGH_2_PRICE - 1

# v31: 2000 데이터 없을 시 폴백 (2000 2차반등 일별 수익률 하드코딩)
_burst_fallback = np.array([0.0523, -0.0147, 0.0088, 0.1106, -0.0117, 0.0690, 0.0848,
                            -0.0041, -0.0354, 0.0157, 0.0115, 0.0229, -0.0467, 0.0505,
                            -0.0431, 0.0110, 0.0228, 0.0661, 0.0242, 0.0036])
if len(df_2000) > 0:
    burst_ret = df_2000.loc["2000-05-23":"2000-06-21"].pct_change().dropna().values
    if len(burst_ret) == 0:
        burst_ret = _burst_fallback
else:
    burst_ret = _burst_fallback
burst_total = float(np.cumprod(1 + burst_ret)[-1] - 1)
burst_log = np.log1p(burst_ret)

grind_ret = df["SOX"].loc["2026-07-29":"2026-10-06"].pct_change().dropna().values
grind_total = float(np.cumprod(1 + grind_ret)[-1] - 1)
grind_log = np.log1p(grind_ret)

# 🆕 v6: rally 상태 (변동성·상승일·낙폭) — [7]에서 재사용
rally_so_far = df["SOX"].loc["2026-11-20":]
r_so_far = rally_so_far.pct_change().dropna()
up_ratio = float((r_so_far > 0).mean()) if len(r_so_far) else 0.5
max_dd_so_far = float((rally_so_far / rally_so_far.cummax() - 1).min())
daily_vol = float(r_so_far.std()) if len(r_so_far) > 1 else 0.04

# 🆕 v6: 목표 — grind=2026 자기리듬 크기(+26.5%), burst=12,928(가속)
lo_scale, hi_scale = RALLY_SCALE_BAND
target_lo = TROUGH_2_PRICE * (1 + burst_total * lo_scale)
target_mid = TROUGH_2_PRICE * (1 + burst_total * BURST_SCALE)
target_hi = TROUGH_2_PRICE * (1 + burst_total * hi_scale)
burst_target = target_mid

avg_pace = actual_return / elapsed if elapsed > 0 else 0.0
rem_days = max(rally_days_est - elapsed, 1)
grind_target = TROUGH_2_PRICE * (1 + grind_total)   # 2026 자기 리듬 크기(약 +26.5%)
req_pace = (burst_target / CURRENT_PRICE - 1) / rem_days
accel_need = req_pace / avg_pace if avg_pace > 0 else np.nan

def prog_curve(log_ret):
    cum = np.exp(np.cumsum(log_ret)) - 1
    total = cum[-1]
    return cum / total if abs(total) > 1e-9 else cum * 0

def template_progress(log_ret, time_frac):
    fc = prog_curve(log_ret)
    return float(np.interp(time_frac, np.linspace(0, 1, len(fc)), fc))

burst_prog = template_progress(burst_log, np.clip(elapsed / rally_days_est, 0, 1))
grind_prog = template_progress(grind_log, np.clip(elapsed / len(grind_ret), 0, 1))
actual_frac_burst = actual_return / (burst_total * BURST_SCALE)
actual_frac_grind = actual_return / grind_total
dev_burst = actual_frac_burst - burst_prog
dev_grind = actual_frac_grind - grind_prog

print(f"  trough_2: {TROUGH_2_PRICE:,.0f} | 현재 {CURRENT_PRICE:,.0f} ({actual_return*100:+.1f}%) | {elapsed}/{rally_days_est}일")
print(f"\n  🎯 목표: grind(자기리듬) {grind_target:,.0f} | burst(가속) {burst_target:,.0f} | 규모밴드 {target_lo:,.0f}~{target_hi:,.0f}")
print(f"  [burst] 템플릿 {burst_prog*100:.0f}% vs 실제 {actual_frac_burst*100:.0f}% → 편차 {dev_burst*100:+.0f}%p")
print(f"  [grind] 템플릿 {grind_prog*100:.0f}% vs 실제 {actual_frac_grind*100:.0f}% → 편차 {dev_grind*100:+.0f}%p")
print(f"  ★ burst({burst_target:,.0f})까지 필요한 가속도: 지금 속도의 {accel_need:.1f}배")
print(f"\n  📏 변동성 밴드 (일별 vol {daily_vol*100:.1f}%, 2000과 유사):")
for _N in [5, 10, 20]:
    _sig = daily_vol * np.sqrt(_N)
    print(f"    {_N:>2}일: {CURRENT_PRICE*np.exp(-_sig):,.0f} ~ {CURRENT_PRICE*np.exp(_sig):,.0f} (±{_sig*100:.0f}%)")

# v31: 속도·피보나치·2000 16일차 아날로그 참고치
_remain_days = max(rally_days_est - elapsed, 1)
_cur_pace = (CURRENT_PRICE / TROUGH_2_PRICE) ** (1 / max(elapsed, 1)) - 1 if elapsed > 0 else 0.0
_need_grind = (grind_target / CURRENT_PRICE) ** (1 / _remain_days) - 1
_need_burst = (burst_target / CURRENT_PRICE) ** (1 / _remain_days) - 1
_proj_pace = CURRENT_PRICE * (1 + _cur_pace) ** _remain_days if _cur_pace > 0 else CURRENT_PRICE
_fib_rng = peak2_price - TROUGH_2_PRICE
print(f"\n  🧭 속도·목표 참고 (남은 {_remain_days}일):")
print(f"    현재 속도: {_cur_pace*100:.2f}%/일 ({elapsed}일 +{actual_return*100:.1f}%)")
if _cur_pace > 0:
    print(f"    grind({grind_target:,.0f}) 필요: {_need_grind*100:.2f}%/일 (현재의 {_need_grind/_cur_pace:.1f}배)")
    print(f"    burst({burst_target:,.0f}) 필요: {_need_burst*100:.2f}%/일 (현재의 {_need_burst/_cur_pace:.1f}배)")
print(f"    현재 속도 유지 시: {_proj_pace:,.0f}")
print(f"    피보나치(2차하락 되돌림): 38.2% {TROUGH_2_PRICE+0.382*_fib_rng:,.0f} | 50% {TROUGH_2_PRICE+0.5*_fib_rng:,.0f} | "
      f"61.8% {TROUGH_2_PRICE+0.618*_fib_rng:,.0f} | 78.6% {TROUGH_2_PRICE+0.786*_fib_rng:,.0f} | 100% {peak2_price:,.0f}")
print(f"    2000 16일차 아날로그(-4.3%→+13.3%): {CURRENT_PRICE*0.957*1.1332:,.0f}")


# ══════════════════════════════════ [7] 시나리오 확률 ══════════════════════════════════
print("\n" + "=" * 90)
print("[7] 🎯 시나리오 확률")
print("=" * 90)

p_grind = P_GRIND_BASE
p_burst = P_BURST_BASE
p_break = P_BREAK_BASE

danger = float(np.clip(sig_weight / 4.0, 0, 1))
p_break += danger * 0.20
p_grind -= danger * 0.10
p_burst -= danger * 0.10

if abs(dev_grind) < 0.15:
    p_grind += 0.08; p_burst -= 0.05; p_break -= 0.03

up_ratio_5 = float((r_so_far.iloc[-5:] > 0).mean()) if len(r_so_far) >= 5 else up_ratio
up_ratio_10 = float((r_so_far.iloc[-10:] > 0).mean()) if len(r_so_far) >= 10 else up_ratio

# 🆕 v5: 반등 확인형 바닥 신호 → break 낮추고 grind/burst 높임
rsi_now = latest.get("RSI", np.nan)
rsi_prev5 = df["RSI"].iloc[-6] if len(df) > 6 else np.nan
d_bottom_now = bool(
    (latest.get("DD_60d", 0) < -10 and latest.get("Up5", 0) >= 0.6) or
    (pd.notna(rsi_now) and rsi_now < 40 and pd.notna(rsi_prev5) and rsi_now > rsi_prev5)
)

if up_ratio >= 0.6:
    p_burst += 0.05; p_grind += 0.03; p_break -= 0.08
elif up_ratio <= 0.45:
    p_break += 0.08; p_grind -= 0.03; p_burst -= 0.05

if max_dd_so_far < -0.20:
    p_break += 0.10; p_grind -= 0.06; p_burst -= 0.04

if d_bottom_now:
    p_break -= 0.10; p_grind += 0.07; p_burst += 0.03

# 🆕 v17: burst 트리거 (5개 조건) — 점수에 따라 p_burst 가중
# v32.3: 거래량 조건(6번째) 추가 — SOXX 당일 거래량 ≥ 20일 평균 × 1.5
_bt_box_high = float(rally_so_far.rolling(20).max().iloc[-1]) if len(rally_so_far) >= 20 else float(rally_so_far.max())
_bt_breadth_above = int((df[ALL_STOCKS].iloc[-1] > df[ALL_STOCKS].rolling(20).mean().iloc[-1]).fillna(False).sum())
_bt_bigup = int((r_so_far.iloc[-5:] > 0.04).sum()) if len(r_so_far) >= 5 else 0
_bt_rsi = float(rsi_now) if pd.notna(rsi_now) else 50.0
_vol_now = float(df["SOXX_Vol"].iloc[-1]) if "SOXX_Vol" in df.columns else np.nan
_vol_ma20 = float(df["SOXX_Vol"].iloc[-21:-1].mean()) if "SOXX_Vol" in df.columns and len(df) >= 21 else np.nan
_vol_ratio = (_vol_now / _vol_ma20) if (pd.notna(_vol_now) and pd.notna(_vol_ma20) and _vol_ma20 > 0) else np.nan
_bt_vol_ok = bool(pd.notna(_vol_ratio) and _vol_ratio >= 1.5)
_bt_score = (int(CURRENT_PRICE >= _bt_box_high * 0.99) + int(_bt_rsi >= 70) +
             int(_bt_bigup >= 2) + int(_bt_breadth_above * 2 >= len(ALL_STOCKS)) +
             int(up_ratio >= 0.6) + int(_bt_vol_ok))
if _bt_score >= 5:
    p_burst += 0.30; p_grind -= 0.15; p_break -= 0.15
elif _bt_score >= 3:
    p_burst += 0.20; p_grind -= 0.10; p_break -= 0.10
elif _bt_score >= 1:
    p_burst += 0.05; p_break -= 0.05

total = p_grind + p_burst + p_break
p_grind, p_burst, p_break = p_grind/total, p_burst/total, p_break/total

print(f"  S1 grind(자기리듬·천천히)  {p_grind*100:4.0f}%  → 목표 {grind_target:,.0f}")
print(f"  S2 burst(2000급등·2~4주)   {p_burst*100:4.0f}%  → 목표 {burst_target:,.0f}")
print(f"  S3 break(붕괴)             {p_break*100:4.0f}%  → trough_2 이탈")


# ══════════════════════════════════ [8] 변동성 프로필 + 신규 지표 ══════════════════════════════════
print("\n" + "=" * 90)
print("[8] 📊 변동성 프로필 + 신규 지표 (VIX 기간구조 · SOXX 자금흐름)")
print("=" * 90)
print(f"  상승일 비중:  전체 {up_ratio*100:.0f}% | 5일 {up_ratio_5*100:.0f}% | 10일 {up_ratio_10*100:.0f}%  (2000은 70%)")
print(f"  상승일 추세:  {'상승' if up_ratio_5 > up_ratio_10 else '하락'} (5일 vs 10일)")
print(f"  구간 최대낙폭: {max_dd_so_far*100:+.1f}%  (2000은 -4.7%)")
print(f"  일별 std:     {r_so_far.std()*100:.2f}%  (2000 2차반등은 4.1%)")
# 🆕 v12: 시장폭(breadth) — 과거 3파동 검증 3/3 정확 (반등=확장, 하락=축소)
# v31: [7]의 _bt_breadth_above 재사용 (중복 계산 제거)
_breadth_above = _bt_breadth_above
_breadth_n = len(ALL_STOCKS)
_breadth_pct = _breadth_above / _breadth_n * 100
print(f"  시장폭: 20일이평선 위 {_breadth_above}/{_breadth_n}종목 ({_breadth_pct:.0f}%)  "
      f"{'반등 확장 중(강함)' if _breadth_pct >= 50 else '약함 — 반등 확장하려면 50% 이상 필요'}")

# 🆕 v13: 상세 시장폭 (종목별 20일선 대비, 내림차순)
print(f"\n  [상세 시장폭] 종목별 20일 이평선 대비:")
_stk_last = df[ALL_STOCKS].iloc[-1]
_stk_ma = df[ALL_STOCKS].rolling(20).mean().iloc[-1]
_stk_diff = ((_stk_last / _stk_ma - 1) * 100).dropna().sort_values(ascending=False)
for _s, _d in _stk_diff.items():
    _bar = "▮" * max(int(abs(_d) / 2), 1)
    print(f"    {_s:<6} {_d:>+6.1f}%  {'▲' if _d >= 0 else '▼'} {_bar}")

# 🆕 v13: VIX 상세
_vix_now = float(latest.get("VIX", np.nan)) if pd.notna(latest.get("VIX", np.nan)) else np.nan
if pd.notna(_vix_now):
    _vix_ma20 = float(df["VIX"].rolling(20).mean().iloc[-1])
    _vix_min = float(df["VIX"].rolling(126).min().iloc[-1])
    _vix_max = float(df["VIX"].rolling(126).max().iloc[-1])
    _vix_pos = (_vix_now - _vix_min) / (_vix_max - _vix_min) * 100
    _vix_state = "고공포(바닥 근처 가능)" if _vix_now > 35 else ("저공포(안도)" if _vix_now < 15 else "중간")
    print(f"\n  [VIX 상세] 현재 {_vix_now:.1f} | 20일평균 {_vix_ma20:.1f} | 6개월 {_vix_min:.0f}~{_vix_max:.0f} "
          f"(위치 {_vix_pos:.0f}%) → {_vix_state}")

# 🆕 v13: 선행 종목 (SOXX보다 먼저 바닥친 종목)
_decline = df.loc["2026-10-06":"2026-11-30"]
_sox_bd = _decline["SOX"].idxmin()
_early = []
for _s in ALL_STOCKS:
    # v32.1: 해당 구간이 전부 NaN인 종목(예: 거래중단·상장폐지)은 건너뛴다
    if _s in _decline.columns and _decline[_s].notna().any():
        _bd = _decline[_s].idxmin()
        if _bd < _sox_bd:
            _early.append((_s, _bd, (_sox_bd - _bd).days))
if _early:
    print(f"\n  [선행 종목] SOXX 바닥({_sox_bd.strftime('%m/%d')})보다 먼저 바닥친 종목:")
    for _s, _bd, _days in sorted(_early, key=lambda x: -x[2]):
        print(f"    {_s}: {_bd.strftime('%m/%d')} ({_days}일 먼저)")
else:
    print(f"\n  [선행 종목] SOXX 바닥({_sox_bd.strftime('%m/%d')})보다 먼저 바닥친 종목 없음")

if 'VIX_Term' in df.columns and pd.notna(vix_term_now):
    print(f"  VIX 기간구조: {vix_term_now:+.1f}%  ({'백워데이션=단기 공포' if vix_term_now > 0 else '콘탱고=정상'})")
if 'SOXX_CMF' in df.columns and pd.notna(cmf_now):
    print(f"  SOXX 자금흐름(CMF): {cmf_now:+.2f}  ({'유출' if cmf_now < 0 else '유입'})")
print(f"  → 진단: ", end="")
if up_ratio >= 0.6 and max_dd_so_far > -0.10:
    print("반등이 힘을 받는 중 (2000형)")
elif up_ratio >= 0.6:
    print("반등 진행 중이나 되돌림 있음")
elif up_ratio >= 0.45:
    print("고변동성 횡보 — 방향 미정 (관망)")
else:
    print("하락일 우세 — 반등 약화, trough_2 하회 주의")


# ══════════════════════════════════ [9] 2차 반등 예상 경로 (드리프트 ± 1σ) ══════════════════════════════════
print("\n" + "=" * 90)
print("[9] 🗺️ 2차 반등 예상 경로 (드리프트 ± σ 밴드)")
print("=" * 90)

rem_grind = max(len(grind_ret) - elapsed, 5)
rem_burst = max(rally_days_est - elapsed, 5)
n_path = max(rem_grind, rem_burst, 30)

def build_path(target, shape_log, n_days):
    shape = np.interp(np.linspace(0, 1, n_days), np.linspace(0, 1, len(shape_log)), shape_log)
    r = np.log(target / CURRENT_PRICE)
    s = shape.sum()
    lp = shape * (r / s) if abs(s) > 1e-12 else np.full_like(shape, r / len(shape))
    prices = [CURRENT_PRICE]
    for lr in lp:
        prices.append(prices[-1] * np.exp(lr))
    return np.array(prices[1:])

if len(df_2000) > 0:
    w3 = df_2000.loc["2000-06-21":"2000-07-05"]
    w3_log = np.log1p(w3.pct_change().dropna().values) if len(w3) > 1 else np.array([-0.02])
else:
    w3_log = np.array([-0.02, -0.03, -0.01])

p_grind_path = build_path(grind_target, grind_log, n_path)
p_burst_path = build_path(burst_target, burst_log, n_path)
p_break_path = build_path(TROUGH_2_PRICE * 0.90, w3_log, n_path)
# 🆕 v16: 2000 리듬 가정 경로 복원 (목표 10,638/12,928 — 핵심 전제)
exp_path = p_grind * p_grind_path + p_burst * p_burst_path + p_break * p_break_path

# 🆕 v22: 단기 앵커 — 내일(1일차)은 0% 드리프트(최적 다음날 예측, ±2% 적중 ~65%),
#         이후 목표(10,638/12,928)로 점진 드리프트 (변동성 무관 무조건 예측)
ramp = np.linspace(0, 1, n_path)
exp_path = CURRENT_PRICE * (1 + (exp_path / CURRENT_PRICE - 1) * ramp)

# 🆕 v25: 실현 예상 경로 — 2000 리듬 드리프트 + 최근 실제 패턴(요동) 결합
# 최근 실제 일별 수익률(2차 반등 구간)의 요동 성분을 순환 사용 (위아래 흔들림 재현)
_recent = r_so_far.values.astype(float)
if len(_recent) >= 3:
    _recent_osc = _recent - _recent.mean()   # 요동 성분만 (평균 드리프트 제거)
    _cycle = np.tile(_recent_osc, int(np.ceil(n_path / len(_recent_osc))))[:n_path]
else:
    _rng = np.random.default_rng(20261215)
    _cycle = _rng.normal(0.0, daily_vol, n_path)
_drift = np.diff(np.log(np.concatenate([[CURRENT_PRICE], exp_path])))
real_path = CURRENT_PRICE * np.exp(np.cumsum(_drift + _cycle))

# ±1σ 누적 밴드 (68% 신뢰구간)
sig_cum = SIG_MULT * daily_vol * np.sqrt(np.arange(1, n_path + 1))
lo1 = exp_path * np.exp(-sig_cum)
hi1 = exp_path * np.exp(sig_cum)

print(f"\n  S1 grind {p_grind*100:.0f}% → {grind_target:,.0f} | S2 burst {p_burst*100:.0f}% → {burst_target:,.0f} | "
      f"S3 break {p_break*100:.0f}% → {TROUGH_2_PRICE*0.90:,.0f}  (시나리오 목표, 참고)")
print(f"  📏 실현 예상 경로(위아래 요동) ±2% 밴드 + 기대(중심) — 목표 10,638/12,928 방향")
print(f"  ⚠️ 실현 경로 = 평균 드리프트 + 일별 요동(±{daily_vol*100:.1f}%) — 실제처럼 위아래 흔들리는 '그럴싸한 경로'")
print(f"\n  {'#':>3} | {'날짜':<12} | {'실현예상':>10} | {'-2%':>8} | {'+2%':>8} | {'기대(중심)':>10}")
print("  " + "-" * 66)

dates = market_bdate_range(start=CURRENT_DATE + pd.Timedelta(days=1), periods=n_path)
n_show = min(n_path, 30)
for i in range(n_show):
    rlo2 = real_path[i] * 0.98
    rhi2 = real_path[i] * 1.02
    print(f"  {i+1:>3} | {dates[i].strftime('%Y-%m-%d'):<12} | {real_path[i]:>10,.0f} | "
          f"{rlo2:>8,.0f} | {rhi2:>8,.0f} | {exp_path[i]:>10,.0f}")
if n_path > n_show:
    print(f"  ... (총 {n_path}거래일)")

exp_end = exp_path[-1]
real_end = real_path[-1]
print(f"\n  ⭐ 실현 예상 종점: {real_end:,.0f} ({(real_end/CURRENT_PRICE-1)*100:+.1f}%)")
print(f"  ⭐ 기대(중심) 종점: {exp_end:,.0f} ({(exp_end/CURRENT_PRICE-1)*100:+.1f}%)")
print(f"  ⚠️ 실현 경로 = 목표 드리프트 + 최근 요동 — 한 번의 시뮬레이션 (박스 돌파 시 급등 가속)")
print("=" * 90)


# ══════════════════════════════════ [10] 종합 상황 판정 + 단기 고점 경고 ══════════════════════════════════
print("\n" + "=" * 90)
print("[10] 📢 종합 상황 판정")
print("=" * 90)

rally_high = float(rally_so_far.max())
rally_high_date = rally_so_far.idxmax()
dd_from_high = CURRENT_PRICE / rally_high - 1
recent_r = df["SOX"].iloc[-6:].pct_change().dropna()
recent_up = float((recent_r > 0).mean())

# 🆕 v4 B: 급등 시도 실패 감지
spike_days = r_so_far[r_so_far > BURST_DAY_TH]
burst_fail = False
if len(spike_days) > 0:
    last_spike = spike_days.index[-1]
    spike_close = rally_so_far.loc[last_spike]
    if CURRENT_PRICE < spike_close:
        burst_fail = True

top_score = 0
top_reasons = []
if dd_from_high < -0.03:
    top_score += 1
    top_reasons.append(f"고점 {rally_high:,.0f}({rally_high_date.strftime('%m/%d')}) 대비 {dd_from_high*100:+.1f}% 되돌림")
if up_ratio < 0.5:
    top_score += 1
    top_reasons.append(f"상승일 비중 {up_ratio*100:.0f}% (50% 미만 = 상승 모멘텀 약화)")
if recent_up < 0.4:
    top_score += 1
    top_reasons.append(f"최근 5일 상승일 {recent_up*100:.0f}% (단기 모멘텀 둔화)")
if max_dd_so_far < -0.10:
    top_score += 1
    top_reasons.append(f"구간 최대낙폭 {max_dd_so_far*100:+.1f}% (되돌림 심화)")
if burst_fail:
    top_score += 1
    top_reasons.append(f"급등 시도 실패 — 하루 +{BURST_DAY_TH*100:.0f}% 급등 후 그 아래로 되돌림")

if top_score >= 3:
    top_verdict = "🚨 단기 고점 경고"
elif top_score == 2:
    top_verdict = "⚠️ 단기 고점 의심"
else:
    top_verdict = "✅ 단기 고점 아님"

print(f"\n  [단기 고점 판정] {top_verdict}  (점수 {top_score}/5)")
for r in top_reasons:
    print(f"    · {r}")

print(f"\n  📍 현재 상황 (한눈에):")
print(f"    · SOX는 2차 반등 {elapsed}일째, 바닥({TROUGH_2_PRICE:,.0f}) 대비 {actual_return*100:+.1f}% 상승.")
if dev_grind < -0.15:
    rhythm_txt = f"자기 리듬(grind)보다도 다소 느린 중 (편차 {dev_grind*100:+.0f}%p)"
elif dev_grind > 0.15:
    rhythm_txt = f"자기 리듬(grind)보다 빠른 중 (편차 {dev_grind*100:+.0f}%p)"
else:
    rhythm_txt = "자기 리듬(grind)에 잘 맞춰 가는 중"
print(f"    · 리듬: {rhythm_txt}.")
print(f"    · 목표: grind(자기리듬) {grind_target:,.0f} / burst(가속) {burst_target:,.0f} (가속 {accel_need:.1f}배 필요).")
print(f"    · 신호: {judgment} (핵심A {core_a_count}, A {n_a}, B {n_b}, C {len(active_c)}).")
print(f"    · 변동성: 상승일 {up_ratio*100:.0f}%, 최대낙폭 {max_dd_so_far*100:+.1f}%.")

# 🆕 v10: 익일 방향 신호 (조건부 평균회귀, 2020~2026 검증)
ret_today = float(latest.get("SOX_Ret", 0.0))
ret_5d_pct = float(df["SOX"].iloc[-1] / df["SOX"].iloc[-6] - 1) * 100 if len(df) > 5 else 0.0
ret_10d_pct = float(df["SOX"].iloc[-1] / df["SOX"].iloc[-11] - 1) * 100 if len(df) > 10 else 0.0
_rsi_v10 = float(rsi_now) if pd.notna(rsi_now) else 50.0
_ma20_v = float(df["SOX"].rolling(20).mean().iloc[-1])
_ma_dev_v = (CURRENT_PRICE / _ma20_v - 1) * 100

# 🆕 v15: 선택적 방향 예측 (강한 평균회귀 신호일 때만 콜, 역사 검증 63% 정확도)
if _rsi_v10 < 25:
    nd_sig, nd_dir, nd_acc = "강한 반등(RSI<25)", "상승", 0.73
elif ret_10d_pct < -12:
    nd_sig, nd_dir, nd_acc = "강한 반등(10일 -12%)", "상승", 0.72
elif ret_5d_pct < -8:
    nd_sig, nd_dir, nd_acc = "반등(5일 -8%)", "상승", 0.69
elif _ma_dev_v < -8:
    nd_sig, nd_dir, nd_acc = "반등(20일선 -8% 이격)", "상승", 0.67
elif _rsi_v10 < 30:
    nd_sig, nd_dir, nd_acc = "과매도 반등(RSI<30)", "상승", 0.65
elif ret_today < -4:
    nd_sig, nd_dir, nd_acc = "급락 반등(오늘 -4%)", "상승", 0.64
elif ret_today > 4:
    nd_sig, nd_dir, nd_acc = "급등 되돌림(오늘 +4%)", "하락", 0.58
else:
    nd_sig, nd_dir, nd_acc = "무신호", "관망", 0.54

if nd_dir == "상승":
    print(f"\n  🔮 익일 방향: {nd_sig} → '상승' 예측 (역사 정확도 {nd_acc*100:.0f}%)")
elif nd_dir == "하락":
    print(f"\n  🔮 익일 방향: {nd_sig} → '하락' 예측 (역사 정확도 {nd_acc*100:.0f}%)")
else:
    print(f"\n  🔮 익일 방향: 무신호 → 방향 예측 안 함 (관망. 베이스라인 상승 54%·동전 50%)")

# 🆕 v11: 리듬 스냅 시그니처 감시 (RSI 과열 + 급등일 = 리듬 도달 전조)
_rsi_v = float(rsi_now) if pd.notna(rsi_now) else 50.0
big_up5 = int((r_so_far.iloc[-5:] > 0.04).sum()) if len(r_so_far) >= 5 else 0
if _rsi_v > 70 and big_up5 >= 2:
    snap_state = "🔥 리듬 스냅 진행 중 (RSI 과열 + 급등일) — grind/burst 도달 가능성 상승"
elif _rsi_v > 65:
    snap_state = "🟡 과열 진입 직전 — +4% 급등일 동반 시 스냅 예상"
else:
    snap_state = "🟢 중립 — 스냅 미발동 (리듬 도달하려면 RSI 70+ 와 급등일 필요, 미발동 시 break 위험)"
print(f"\n  🎯 리듬 스냅 감시: RSI {_rsi_v:.0f}, 최근5일 +4%이상 급등 {big_up5}일 → {snap_state}")

# 🆕 v16: 박스 브레이크아웃 감지 (언제 진짜 방향성이 나오는지 — 핵심)
_box_high = float(rally_so_far.rolling(20).max().iloc[-1]) if len(rally_so_far) >= 20 else float(rally_high)
_box_low = float(rally_so_far.rolling(20).min().iloc[-1]) if len(rally_so_far) >= 20 else float(rally_so_far.min())
_rsi_rising = bool(pd.notna(rsi_now) and pd.notna(df["RSI"].iloc[-6]) and rsi_now > df["RSI"].iloc[-6])
if CURRENT_PRICE >= _box_high * 0.99 and _rsi_rising:
    box_state = "🔴 상승 돌파 시도 (박스 상단 + RSI 상승) — 진짜 방향성 출현 가능성"
elif CURRENT_PRICE >= _box_high * 0.99:
    box_state = "🟡 박스 상단 접근 (RSI 상승 확인 필요)"
elif CURRENT_PRICE <= _box_low:
    box_state = "🔵 박스 하단 (하락 주의)"
else:
    box_state = "🟢 박스 내 횡보 (상승 전 조정 — 1·2차 하락도 이랬음)"
print(f"\n  📦 박스: {_box_low:,.0f} ~ {_box_high:,.0f} | 현재 {CURRENT_PRICE:,.0f} → {box_state}")

# 🆕 v17: burst 트리거 게이지 (v32.3: 6개 조건 — 거래량 추가)
_bt_show = ["박스돌파", "RSI70+", "급등일2", "시장폭50%", "상승일60%", "거래량1.5x"]
_bt_flags = [CURRENT_PRICE >= _bt_box_high * 0.99, _bt_rsi >= 70, _bt_bigup >= 2,
             _bt_breadth_above * 2 >= len(ALL_STOCKS), up_ratio >= 0.6, _bt_vol_ok]
_bt_str = " ".join(f"{n}{'✅' if f else '❌'}" for n, f in zip(_bt_show, _bt_flags))
if _bt_score >= 5:
    _bt_state = "🔥🔥 burst 확정 (2000식 급등, 12,928 추격)"
elif _bt_score >= 3:
    _bt_state = "🟠 burst 진입 중 (가속 시작 — 확률 상승)"
elif _bt_score >= 1:
    _bt_state = "🟡 grind 유지 (천천히 10,638)"
else:
    _bt_state = "🟢 박스/break 위험 (조건 미충족)"
print(f"\n  🔥 burst 트리거: {_bt_score}/6 켜짐  {_bt_str}")
print(f"    → {_bt_state}")

print(f"\n  🎯 행동 가이드:")
if d_bottom_now:
    print(f"    🟢 바닥(반등 확인) 신호 발동 — 분할 매수 기회 검토.")
if top_score >= 3 or p_break > 0.40:
    print(f"    ⚠️ 신규 매수 자제. trough_2({TROUGH_2_PRICE:,.0f}) 하회 시 반등 실패(break) 확정.")
    print(f"    · 손절선: trough_2 -3% = {TROUGH_2_PRICE*0.97:,.0f}")
elif up_ratio >= 0.6 and dd_from_high > -0.05:
    print(f"    ✅ 반등이 힘을 받는 중 — 분할 매수 가능, 목표 {target_mid:,.0f} 방향.")
elif up_ratio >= 0.6:
    print(f"    📈 반등 진행 중이나 되돌림 있음 — 소극적 분할 매수.")
else:
    print(f"    👀 관망. 상승일 비중 60%+ 회복 시 매수, 45% 미만 지속 시 대비.")

print(f"\n  ═══════════════════════════════════════════════════════")
print(f"  📌 종합 요약")
print(f"  ───────────────────────────────────────────────────────")
print(f"    현재        : {CURRENT_PRICE:,.0f} (바닥 {TROUGH_2_PRICE:,.0f} 대비 {actual_return*100:+.1f}%, {elapsed}/{rally_days_est}일)")
print(f"    목표        : grind {grind_target:,.0f} / burst {burst_target:,.0f}")
print(f"    burst 트리거 : {_bt_score}/6 — {_bt_state}")
print(f"    시나리오    : grind {p_grind*100:.0f}% · burst {p_burst*100:.0f}% · break {p_break*100:.0f}%")
print(f"    신호        : {judgment} · {top_verdict}")
print(f"    손절선      : {TROUGH_2_PRICE*0.97:,.0f}")
print(f"  ═══════════════════════════════════════════════════════")

print("=" * 90)


# ══════════════════════════════════ [11] 🧭 장기 추세 · 랠리 질 · 거래량 (v32.3) ══════════════════════════════════
print("\n" + "=" * 90)
print("[11] 🧭 장기 추세 · 랠리 질 · 거래량 (v32.3)")
print("=" * 90)

_ma50 = float(df["SOX"].rolling(50).mean().iloc[-1]) if len(df) >= 50 else np.nan
_ma200 = float(df["SOX"].rolling(200).mean().iloc[-1]) if len(df) >= 200 else np.nan
if pd.notna(_ma50) and pd.notna(_ma200):
    if CURRENT_PRICE > _ma200 and CURRENT_PRICE > _ma50:
        _regime = "🟢 장기 상승 (MA50·MA200 위)"
    elif CURRENT_PRICE > _ma200:
        _regime = "🟡 장기 상승 / 단기 조정 (MA200 위, MA50 아래)"
    elif CURRENT_PRICE > _ma50:
        _regime = "🟡 장기 약세 / 단기 반등 (MA200 아래, MA50 위)"
    else:
        _regime = "🔴 장기 약세장 (MA200·MA50 아래) — 상승은 '반등'으로 표기"
    print(f"  장기 추세: SOX {CURRENT_PRICE:,.0f} | MA50 {_ma50:,.0f} | MA200 {_ma200:,.0f}")
    print(f"    → {_regime}")
    print(f"    · 추세 전환 확인: 종가 MA50 {_ma50:,.0f} → MA200 {_ma200:,.0f} 회복")
else:
    _regime = "N/A"
    print("  장기 추세: 데이터 부족")

_rally_on5 = _rally_id5 = _rally_on20 = _rally_id20 = np.nan
_rally_fragile = False
if "SOX_Open" in df.columns and len(df) > 25:
    _on = (df["SOX_Open"] / df["SOX"].shift(1) - 1) * 100
    _id = (df["SOX"] / df["SOX_Open"] - 1) * 100
    _rally_on5 = float(((1 + _on.tail(5) / 100).prod() - 1) * 100)
    _rally_id5 = float(((1 + _id.tail(5) / 100).prod() - 1) * 100)
    _rally_on20 = float(((1 + _on.tail(20) / 100).prod() - 1) * 100)
    _rally_id20 = float(((1 + _id.tail(20) / 100).prod() - 1) * 100)
    _rally_fragile = bool(_rally_on20 < 0 and _rally_id20 > 10 and _rally_on5 < -3)
    print(f"\n  랠리 질 (야간 vs 주간): 5일 야간 {_rally_on5:+.1f}% / 주간 {_rally_id5:+.1f}%")
    print(f"                          20일 야간 {_rally_on20:+.1f}% / 주간 {_rally_id20:+.1f}%")
    if _rally_fragile:
        print("    → ⚠️ 취약 랠리: 야간(기관·글로벌 뉴스) 매도 + 주간(장중) 매수 의존")
    elif _rally_on20 > 0:
        print("    → 🟢 건강한 랠리 (야간·주간 모두 상승)")
    else:
        print("    → ⚪ 중립")

if pd.notna(_vol_ratio):
    if _bt_vol_ok:
        _vol_state = "급증 ✅"
    elif _vol_ratio < 0.7:
        _vol_state = "건조"
    else:
        _vol_state = "보통"
    print(f"\n  거래량(SOXX): {_vol_now/1e6:,.1f}M vs 20일평균 {_vol_ma20/1e6:,.1f}M → {_vol_ratio:.2f}× ({_vol_state})")
    _vol_need = _vol_ma20 * 1.5 / 1e6
    if _bt_vol_ok:
        print("    → burst 조건 6번째(거래량): ✅ 충족")
    else:
        print(f"    → burst 조건 6번째(거래량): ❌ 미충족 (필요 {_vol_need:,.1f}M)")
else:
    print("\n  거래량(SOXX): N/A")


# ══════════════════════════════════ [12] ⚡ 충격 모듈 (조건부 · v32.3) ══════════════════════════════════
print("\n" + "=" * 90)
print("[12] ⚡ 충격 모듈 (조건부) — SOX ≤ -2% & VIX ≥ +15%")
print("=" * 90)

_shock_now = False
_shock_info = None
_sret_now = np.nan
_vchg_now = np.nan
try:
    _sret_now = float(df["SOX"].pct_change().iloc[-1] * 100)
    if "VIX" in df.columns:
        _vchg_now = float(df["VIX"].pct_change().iloc[-1] * 100)
    _shock_now = bool(pd.notna(_sret_now) and pd.notna(_vchg_now) and _sret_now <= -2.0 and _vchg_now >= 15.0)
except Exception:
    _shock_now = False

if not _shock_now:
    print(f"  오늘: SOX {_sret_now:+.2f}% / VIX {_vchg_now:+.1f}% → 충격일 아님 (모듈 생략)")
else:
    print(f"  🔴 오늘: SOX {_sret_now:+.2f}% / VIX {_vchg_now:+.1f}% → 충격일 해당")
    try:
        _ls = yf.download("^SOX", start="1999-01-01", progress=False, auto_adjust=True, multi_level_index=False)
        _lv = yf.download("^VIX", start="1999-01-01", progress=False, auto_adjust=True, multi_level_index=False)
        if isinstance(_ls.columns, pd.MultiIndex):
            _ls.columns = _ls.columns.get_level_values(0)
        if isinstance(_lv.columns, pd.MultiIndex):
            _lv.columns = _lv.columns.get_level_values(0)
        _h = pd.concat([_ls["Close"].rename("sox"), _lv["Close"].rename("vix")], axis=1).dropna()
        _h["sr"] = _h["sox"].pct_change() * 100
        _h["vc"] = _h["vix"].pct_change() * 100
        _h["ma200"] = _h["sox"].rolling(200).mean()
        _mask = (_h["sr"] <= -2.0) & (_h["vc"] >= 15.0)

        def _fwd_stats(mask):
            _idx = _h.index[mask]
            _pos = [_h.index.get_loc(i) for i in _idx]
            _res = {}
            for _hz in (1, 3, 5, 10, 20):
                _rr = [(_h["sox"].iloc[p + _hz] / _h["sox"].iloc[p] - 1) * 100
                       for p in _pos if p + _hz < len(_h)]
                if _rr:
                    _arr = np.array(_rr)
                    _res[_hz] = {"n": len(_rr), "median": round(float(np.median(_arr)), 2),
                                 "pos": round(float((_arr > 0).mean() * 100), 1),
                                 "worst": round(float(_arr.min()), 2)}
            return len(_idx), _res

        _n_all, _st_all = _fwd_stats(_mask)
        print(f"  과거 통계 (1999~, n={_n_all}) — 충격일 다음날부터의 수익률:")
        for _hz, _v in _st_all.items():
            print(f"    +{_hz:2d}일: 중간 {_v['median']:+6.2f}% | 상승확률 {_v['pos']:5.1f}% | 최악 {_v['worst']:+6.2f}%")
        _vix_low = bool(pd.notna(_vix_now) and _vix_now < 20)
        _below200 = bool(pd.notna(_ma200) and CURRENT_PRICE < _ma200)
        _cond_vix = (_h["vix"] < 20) if _vix_low else (_h["vix"] >= 20)
        _cond_ma = (_h["sox"] <= _h["ma200"]) if _below200 else (_h["sox"] > _h["ma200"])
        _n_q, _st_q = _fwd_stats(_mask & _cond_vix & _cond_ma)
        _vix_lbl = "20 미만" if _vix_low else "20 이상"
        _ma_lbl = "아래" if _below200 else "위"
        print(f"  현재와 같은 국면(VIX {_vix_lbl}, 200일선 {_ma_lbl}) n={_n_q}:")
        for _hz, _v in _st_q.items():
            print(f"    +{_hz:2d}일: 중간 {_v['median']:+6.2f}% | 상승확률 {_v['pos']:5.1f}% | 최악 {_v['worst']:+6.2f}%")
        _shock_info = {"n_all": _n_all, "all": _st_all, "n_quad": _n_q, "quad": _st_q,
                       "vixLow": _vix_low, "below200": _below200}
    except Exception as _e:
        print(f"    ⚠️ 충격 통계 실패: {_e}")


# C6: CSV 기록 (조용히 저장만, 출력 없음)
log_row = {
    "date": str(CURRENT_DATE.date()), "price": round(CURRENT_PRICE, 2),
    "elapsed": elapsed, "ret_pct": round(actual_return*100, 2),
    "dev_grind": round(dev_grind*100, 1), "dev_burst": round(dev_burst*100, 1),
    "accel_need": round(accel_need, 2) if np.isfinite(accel_need) else None,
    "up_ratio": round(up_ratio, 2), "up_ratio_5": round(up_ratio_5, 2),
    "max_dd": round(max_dd_so_far*100, 2), "core_a": core_a_count,
    "grind_target": round(grind_target, 0), "burst_target": round(burst_target, 0),
    "daily_vol": round(daily_vol*100, 2),
    "judgment": judgment, "top_verdict": top_verdict,
    "p_grind": round(p_grind, 3), "p_burst": round(p_burst, 3), "p_break": round(p_break, 3),
    "vix_term": round(vix_term_now, 2) if pd.notna(vix_term_now) else None,
    "soxx_cmf": round(cmf_now, 3) if pd.notna(cmf_now) else None,
}
log_df = pd.DataFrame([log_row])
if os.path.exists(LOG_CSV):
    log_df.to_csv(LOG_CSV, mode='a', header=False, index=False)
else:
    log_df.to_csv(LOG_CSV, index=False)


# ══════════════════════════════════ [13] 10일 단기 저점/고점 판별 (3단계) ══════════════════════════════════
print("\n" + "=" * 90)
print("[13] ⭐ 10일 단기 저점/고점 판별 (3단계: 관심 → 경계 → 확정)")
print("=" * 90)

# 신호 계산 (47개 지표 전수탐색 결과 — 2% 이내 저점/고점)
_sox = df["SOX"]
_sig = {
    "MaxDrop3d":   df["Max_Drop_3d"],
    "연속상승":     df["ConsecUp"],
    "Up5":         df["Up5"],
    "StochK":      df["StochK"],
    "이격5일":      (_sox / _sox.rolling(5).mean() - 1) * 100,
    "다종목붕괴":    df["Big_Drop_Count"],
    "VIX_FromPeak": df["VIX_From_Peak"],
    "Boll%B":      df["Boll_B"],
    "Vol5/20":     df["Vol_Ratio_5_20"],
    "VolRatio":    df["VolRatio"],
    "RSI":         df["RSI"],
    "SOX/GLD":     _sox / df["GLD"] * 100,
}
_z = {n: (s - s.rolling(60).mean()) / s.rolling(60).std() for n, s in _sig.items()}
_os = {n: bool(_z[n].iloc[-1] < _z[n].quantile(0.2)) for n in _sig}   # 과매도(저점후보)
_ob = {n: bool(_z[n].iloc[-1] > _z[n].quantile(0.8)) for n in _sig}   # 과열(고점후보)

# 절대 과매수/과매도 조건 (현재)
_abs_ob = {
    "RSI>70": bool(df["RSI"].iloc[-1] > 70),
    "StochK>80": bool(df["StochK"].iloc[-1] > 80),
    "Boll%B>100": bool(df["Boll_B"].iloc[-1] > 100),
}
_abs_os = {
    "RSI<30": bool(df["RSI"].iloc[-1] < 30),
    "StochK<20": bool(df["StochK"].iloc[-1] < 20),
    "Boll%B<0": bool(df["Boll_B"].iloc[-1] < 0),
    "5일-8%": bool(len(df) > 5 and (_sox.iloc[-1] / _sox.iloc[-6] - 1) * 100 < -8),
    "10일-12%": bool(len(df) > 10 and (_sox.iloc[-1] / _sox.iloc[-11] - 1) * 100 < -12),
}

def _fire(name, side):
    if name in _sig:
        return _ob[name] if side == "high" else _os[name]
    if side == "high":
        return _abs_ob.get(name, False)
    return _abs_os.get(name, False)

# 3단계 조합 (1단계 관심: 재현율↑ / 2단계 경계: 균형 / 3단계 확정: 정밀도↑)
_HIGH_TIERS = [
    ("1단계 관심", [(("MaxDrop3d",), 78, 3.3), (("Up5",), 70, 2.9),
                    (("연속상승",), 65, 2.7), (("StochK",), 64, 2.7)]),
    ("2단계 경계", [(("Up5", "StochK>80"), 83, 3.5),
                    (("연속상승", "StochK>80"), 78, 3.2)]),
    ("3단계 확정", [(("MaxDrop3d", "RSI>70"), 100, 4.2),
                    (("Up5", "RSI>70"), 100, 4.2),
                    (("StochK", "RSI>70"), 100, 4.2),
                    (("이격5일", "다종목붕괴"), 100, 4.3)]),
]
_LOW_TIERS = [
    ("1단계 관심", [(("Boll%B",), 39, 2.2), (("VIX_FromPeak",), 44, 2.5)]),
    ("2단계 경계", [(("Boll%B", "StochK<20"), 45, 2.5),
                    (("VIX_FromPeak", "StochK<20"), 53, 2.9),
                    (("Boll%B", "5일-8%"), 44, 2.4),
                    (("Boll%B", "10일-12%"), 45, 2.5)]),
    ("3단계 확정", [(("RSI", "SOX/GLD"), 100, 5.7),
                    (("Boll%B", "VolRatio"), 100, 5.7),
                    (("Up5", "Vol5/20", "StochK<20"), 83, 4.6),
                    (("VIX_FromPeak", "5일-8%"), 75, 4.2)]),
]

print(f"\n  현재 신호 상태 (Z-score, 과매도<20% / 과열>80%):")
for n in _sig:
    zv = _z[n].iloc[-1]
    mark = "🟢과매도" if _os[n] else ("🔴과열" if _ob[n] else "⚪중립")
    print(f"    {n:<14} Z={zv:+.2f}  {mark}")
print(f"  절대 과열/과매도: " + " ".join(f"{k}={'✅' if v else '❌'}" for k, v in {**_abs_ob, **_abs_os}.items()))

print(f"\n  🔻 저점 판별 (단계별):")
_any = False
_fired_low_tiers = []
for tier, combos in _LOW_TIERS:
    for combo, hit, lift in combos:
        if all(_fire(n, "low") for n in combo):
            _any = True
            _fired_low_tiers.append(f"[{tier}] {' + '.join(combo)} ({hit:.0f}%)")
            print(f"    [{tier}] 적중 {hit:.0f}% ({lift:.1f}x)  ← {' + '.join(combo)}")
if not _any:
    print("    (저점 조합 미발동 — 현재 단기 저점 아님)")

print(f"\n  🔺 고점 판별 (단계별):")
_any = False
_fired_high_tiers = []
for tier, combos in _HIGH_TIERS:
    for combo, hit, lift in combos:
        if all(_fire(n, "high") for n in combo):
            _any = True
            _fired_high_tiers.append(f"[{tier}] {' + '.join(combo)} ({hit:.0f}%)")
            print(f"    [{tier}] 적중 {hit:.0f}% ({lift:.1f}x)  ← {' + '.join(combo)}")
if not _any:
    print("    (고점 조합 미발동 — 현재 단기 고점 아님)")

print("=" * 90)


# ══════════════════════════════════ [14] 단기 과열/과매도 — 멀티데이 OHLC 캔들 패턴 5단계 ══════════════════════════════════
print("\n" + "=" * 90)
print("[14] 🕯️ 단기 과열/과매도 — 멀티데이(2~5일) OHLC 캔들 패턴 5단계 (2000년 활용)")
print("=" * 90)

# v31: SOX OHLC 없을 때 크래시 방지 (종가로 대체)
if "SOX_Open" not in df.columns or "SOX_High" not in df.columns or "SOX_Low" not in df.columns:
    df["SOX_Open"] = df["SOX"]; df["SOX_High"] = df["SOX"]; df["SOX_Low"] = df["SOX"]
    print("  ⚠️ SOX OHLC 데이터 없음 — 종가로 대체([14] 캔들 신뢰도 낮음)")

_cb_o = df["SOX_Open"]; _cb_h = df["SOX_High"]; _cb_l = df["SOX_Low"]; _cb_c = df["SOX"]
_cb_pc = _cb_c.shift(1)
_cb_body = (_cb_c - _cb_o) / _cb_pc * 100          # 몸통%
_cb_ba = _cb_body.abs()
_cb_us = (_cb_h - np.maximum(_cb_o, _cb_c)) / _cb_pc * 100
_cb_ds = (np.minimum(_cb_o, _cb_c) - _cb_l) / _cb_pc * 100
_cb_cp = (_cb_c - _cb_l) / (_cb_h - _cb_l).replace(0, np.nan) * 100
_cb_gap = (_cb_o / _cb_pc - 1) * 100
_cb_ret = df["SOX_Ret"]
_cb_r3 = _cb_c.pct_change(3) * 100
_cb_r4 = _cb_c.pct_change(4) * 100
_cb_r5 = _cb_c.pct_change(5) * 100
_cb_up = (_cb_ret > 0)
_cb_dn = (_cb_ret < 0)
_cb_weak = (_cb_cp < 20)
_cb_pb = _cb_body.shift(1)
_cb_pcp = _cb_cp.shift(1)

# 연속 상승/하락 일수
_cb_cu = pd.Series(0, index=df.index); _cb_cd = pd.Series(0, index=df.index)
_cu_i = _cd_i = 0
for _i in range(len(df)):
    _cu_i = _cu_i + 1 if _cb_up.iloc[_i] else 0
    _cd_i = _cd_i + 1 if _cb_dn.iloc[_i] else 0
    _cb_cu.iloc[_i] = _cu_i; _cb_cd.iloc[_i] = _cd_i
_cb_cu_p = _cb_cu.shift(1); _cb_cd_p = _cb_cd.shift(1)
_cb_up3 = _cb_up.rolling(3).sum(); _cb_up4 = _cb_up.rolling(4).sum(); _cb_up5 = _cb_up.rolling(5).sum()
_cb_dn3 = _cb_dn.rolling(3).sum(); _cb_dn5 = _cb_dn.rolling(5).sum()
_cb_weak3 = _cb_weak.rolling(3).sum(); _cb_weak5 = _cb_weak.rolling(5).sum()

def _cbv(s):
    return float(s.iloc[-1]) if pd.notna(s.iloc[-1]) else 0.0

_b = _cbv(_cb_body); _bu = _cbv(_cb_ba); _us = _cbv(_cb_us); _ds = _cbv(_cb_ds)
_cp = _cbv(_cb_cp); _gp = _cbv(_cb_gap); _pb = _cbv(_cb_pb); _pcp = _cbv(_cb_pcp)
_r3 = _cbv(_cb_r3); _r4 = _cbv(_cb_r4); _r5 = _cbv(_cb_r5)
_cu = _cbv(_cb_cu); _cd = _cbv(_cb_cd); _cu_p = _cbv(_cb_cu_p); _cd_p = _cbv(_cb_cd_p)
_up3n = _cbv(_cb_up3); _up4n = _cbv(_cb_up4); _up5n = _cbv(_cb_up5)
_dn3n = _cbv(_cb_dn3); _dn5n = _cbv(_cb_dn5)
_weak3n = _cbv(_cb_weak3); _weak5n = _cbv(_cb_weak5)

print(f"  오늘 캔들: 시가 {_cb_o.iloc[-1]:,.0f} / 고가 {_cb_h.iloc[-1]:,.0f} / 저가 {_cb_l.iloc[-1]:,.0f} / 종가 {_cb_c.iloc[-1]:,.0f}")
print(f"    몸통 {_b:+.2f}% | 위꼬리 {_us:.2f}% | 아래꼬리 {_ds:.2f}% | 종가위치 {_cp:.0f}% | 갭 {_gp:+.2f}%")
print(f"    3일 누적 {_r3:+.1f}% | 4일 {_r4:+.1f}% | 5일 {_r5:+.1f}% | 연속상승 {int(_cu)}일 / 연속하락 {int(_cd)}일")

# ===== 저점 패턴 (멀티데이) — (별점, 설명, 발동조건, 5일상승%, 2000년%) =====
_LOW_PATTERNS = [
    ("★★★★★", "5일 누적 -15%", (_r5 < -15), 67, 58),
    ("★★★★★", "3일 누적 -10%", (_r3 < -10), 65, 62),
    ("★★★★★", "3일 누적 -6% + 오늘 양봉", (_r3 < -6) and (_b > 0), 63, 52),
    ("★★★★★", "3일 연속 약한종가(하단20%)", (_weak3n >= 3), 61, 61),
    ("★★★★★", "전일 장대음봉 → 오늘 같은크기 장대양봉", (_pb < -2.5) and (_b > 2.5) and (_bu >= abs(_pb)), 61, 69),
    ("★★★★★", "5일 누적 -10%", (_r5 < -10), 60, 55),
    ("★★★★☆", "연속 장대음봉 2일", (_pb < -2.5) and (_b < -2.5), 59, 61),
    ("★★★★☆", "4일 누적 -8%", (_r4 < -8), 59, 56),
    ("★★★★☆", "전일 장대음봉 → 오늘 약한종가", (_pb < -2.5) and (_cp < 20), 57, 60),
    ("★★★★☆", "전일 장대음봉 → 오늘 양봉", (_pb < -2.5) and (_b > 0), 56, 57),
    ("★★★☆☆", "3일중 2일 음봉", (_dn3n >= 2), 56, 49),
    ("★★★☆☆", "3일 연속 음봉 → 오늘 양봉", (_cd_p >= 3) and (_b > 0), 56, 48),
    ("★★★☆☆", "5일중 4일 음봉", (_dn5n >= 4), 55, 50),
    ("★★★☆☆", "5일중 3일 약한종가", (_weak5n >= 3), 55, 50),
    ("★★★☆☆", "전일 장대음봉(단독)", (_pb < -2.5), 55, 56),
    ("★★☆☆☆", "약한종가 → 오늘 양봉", (_pcp < 20) and (_b > 0), 54, 52),
    ("★★☆☆☆", "장대음봉(단일)", (_b < -2.5), 53, 53),
    ("★☆☆☆☆", "3일 연속 음봉", (_cd >= 3), 53, 48),
]
# ===== 고점 패턴 (멀티데이) — 5일 상승확률(낮을수록 강함) =====
_HIGH_PATTERNS = [
    ("★★★★★", "전일 장대양봉 → 오늘 위꼬리", (_pb > 2.5) and (_us > _bu * 2), 42, 44),
    ("★★★★★", "3일 누적 +10%", (_r3 > 10), 42, 44),
    ("★★★★★", "연속 장대양봉 2일", (_pb > 2.5) and (_b > 2.5), 43, 42),
    ("★★★★★", "3일 연속 상승 + 장대양봉", (_b > 2.5) and (_cu_p >= 2), 41, 43),
    ("★★★★☆", "장대양봉(단일)", (_b > 2.5), 46, 48),
    ("★★★★☆", "5일 누적 +15%", (_r5 > 15), 47, 42),
    ("★★★★☆", "갭상승 → 장대양봉", (_gp > 1.5) and (_b > 2.5), 47, None),
    ("★★★☆☆", "3일 누적 +6%", (_r3 > 6), 48, 45),
    ("★★★☆☆", "4일 누적 +8%", (_r4 > 8), 48, 48),
    ("★★★☆☆", "전일 장대양봉 → 오늘 강한종가", (_pb > 2.5) and (_cp > 80), 49, 48),
    ("★★★☆☆", "전일 장대양봉 → 오늘 음봉", (_pb > 2.5) and (_b < 0), 49, 48),
    ("★★★☆☆", "4일중 3일 양봉", (_up4n >= 3), 49, 44),
    ("★★☆☆☆", "5일 누적 +10%", (_r5 > 10), 50, 46),
    ("★★☆☆☆", "3일중 2일 양봉", (_up3n >= 2), 50, 44),
    ("★★☆☆☆", "전일 장대양봉 → 오늘 장대음봉(같은크기)", (_pb > 2.5) and (_b < -2.5) and (_bu >= abs(_pb)), 52, 43),
    ("★★☆☆☆", "5일중 4일 양봉", (_up5n >= 4), 52, 41),
    ("★☆☆☆☆", "3일 연속 양봉", (_cu >= 3), 53, 42),
    ("★☆☆☆☆", "3일 연속 양봉 → 오늘 음봉", (_cu_p >= 3) and (_b < 0), 54, 42),
]

# v31: 검증 결과 반영 — ★1~★2는 노이즈(2% 적중 0~8%) → '참고'로 분리, ★3~★5만 활성
_LOW_ACTIVE = [p for p in _LOW_PATTERNS if p[0] in ("★★★★★", "★★★★☆", "★★★☆☆")]
_LOW_NOISE = [p for p in _LOW_PATTERNS if p[0] in ("★★☆☆☆", "★☆☆☆☆")]
_HIGH_ACTIVE = [p for p in _HIGH_PATTERNS if p[0] in ("★★★★★", "★★★★☆", "★★★☆☆")]
_HIGH_NOISE = [p for p in _HIGH_PATTERNS if p[0] in ("★★☆☆☆", "★☆☆☆☆")]

# v31: 추세 필터 — 검증은 "국면" 기준(1차반등=상승 / 1·2차하락=하락)이었으므로 국면 기준 사용
_ma20_cb = _cb_c.rolling(20).mean()
_ma20_up = bool(CURRENT_PRICE > _ma20_cb.iloc[-1])
_trend_up = bool(CURRENT_DATE >= TROUGH_2_DATE and CURRENT_PRICE >= TROUGH_2_PRICE)
print(f"\n  🧭 국면: {'2차반등 (상승 국면)' if _trend_up else '하락 국면'} | "
      f"MA20 {'위' if _ma20_up else '아래'} ({CURRENT_PRICE:,.0f} / {_ma20_cb.iloc[-1]:,.0f})")
print(f"     → {'저점신호 유효 · 고점신호는 참고 (역행)' if _trend_up else '고점신호 유효 · 저점신호는 참고 (역행)'}")

print(f"\n  🔻 저점 패턴 (발동):")
_fired_low_active = []
_any = False
for stars, name, cond, p5, p5_2k in _LOW_ACTIVE:
    if cond:
        _any = True
        _fired_low_active.append((p5, f"{stars} {name}"))
        _s2 = f" / 2000년 {p5_2k}%" if p5_2k is not None else ""
        _tag = "✅유효" if _trend_up else "⚠️역행"
        print(f"    {stars} {name} → 5일 상승 {p5}%{_s2}  [{_tag}]")
if not _any:
    print("    (발동 없음)")
for stars, name, cond, p5, p5_2k in _LOW_NOISE:
    if cond:
        print(f"    (참고·노이즈) {stars} {name} → 5일 상승 {p5}%")

print(f"\n  🔺 고점 패턴 (발동):")
_fired_high_active = []
_any = False
for stars, name, cond, p5, p5_2k in _HIGH_ACTIVE:
    if cond:
        _any = True
        _fired_high_active.append((p5, f"{stars} {name}"))
        _s2 = f" / 2000년 {p5_2k}%" if p5_2k is not None else ""
        _tag = "✅유효" if not _trend_up else "⚠️역행"
        print(f"    {stars} {name} → 5일 상승 {p5}% (하락 {100-p5}%){_s2}  [{_tag}]")
if not _any:
    print("    (발동 없음)")
for stars, name, cond, p5, p5_2k in _HIGH_NOISE:
    if cond:
        print(f"    (참고·노이즈) {stars} {name} → 5일 상승 {p5}% (하락 {100-p5}%)")

_best_low = _fired_low_active[0][0] if _fired_low_active else None
_best_high = _fired_high_active[0][0] if _fired_high_active else None
_eff_low = _best_low if _trend_up else None
_eff_high = _best_high if not _trend_up else None
if _eff_low is not None:
    print(f"\n  📈 [추세정렬] 저점 신호 유효 — 5일 상승확률 {_eff_low}%")
elif _eff_high is not None:
    print(f"\n  📉 [추세정렬] 고점 신호 유효 — 5일 하락확률 {100-_eff_high}%")
elif _best_low is not None and _best_high is not None:
    print(f"\n  ⚠️ 저점({_best_low}%)·고점({_best_high}%) 패턴 동시 발동 — 추세 역행 (참고)")
elif _best_low is not None:
    print(f"\n  📈 저점 신호 — 추세 역행 (참고) · 5일 상승확률 {_best_low}%")
elif _best_high is not None:
    print(f"\n  📉 고점 신호 — 추세 역행 (참고) · 5일 하락확률 {100-_best_high}%")
else:
    print(f"\n  ⚪ 캔들 패턴 신호 없음")
print("=" * 90)


# ══════════════════════════════════ [15] TOP 3 신호 요약 ══════════════════════════════════
_top3 = []
if nd_dir != "관망":
    _top3.append((nd_acc*100, f"익일 방향({nd_sig}) → 내일 '{nd_dir}' 확률 {nd_acc*100:.0f}%"))
for _tier, _combos in _LOW_TIERS:
    for _combo, _hit, _lift in _combos:
        if all(_fire(n, "low") for n in _combo):
            _top3.append((_hit, f"저점[{_tier}] ({'+'.join(_combo)}) → 2%이내 저점일 확률 {_hit:.0f}%"))
for _tier, _combos in _HIGH_TIERS:
    for _combo, _hit, _lift in _combos:
        if all(_fire(n, "high") for n in _combo):
            _top3.append((_hit, f"고점[{_tier}] ({'+'.join(_combo)}) → 2%이내 고점일 확률 {_hit:.0f}%"))
# v31: 추세 정렬된 캔들 패턴도 TOP3 후보로
if _fired_low_active and _trend_up:
    _p5, _nm = _fired_low_active[0]
    _top3.append((_p5, f"캔들저점 {_nm} → 5일 상승확률 {_p5}%"))
if _fired_high_active and not _trend_up:
    _p5, _nm = _fired_high_active[0]
    _top3.append((100 - _p5, f"캔들고점 {_nm} → 5일 하락확률 {100 - _p5}%"))
_top3.sort(key=lambda x: -x[0])
top3_desc = [d for _, d in _top3[:3]]

print("\n" + "=" * 90)
print("[15] 🏆 TOP 3 신호 (가장 확률 높은 활성 신호)")
print("=" * 90)
if top3_desc:
    for i, d in enumerate(top3_desc):
        print(f"  {i+1}. {d}")
else:
    print("  (현재 활성 신호 없음 — 관망)")
print("=" * 90)


# ══════════════════════════════════ [16] AI 상세 해설 (DeepSeek API) ══════════════════════════════════
print("\n" + "=" * 90)
print("[16] 🤖 AI 상세 해설 (DeepSeek API)")
print("=" * 90)

_ai_text = ""
try:
    from openai import OpenAI
    _api_key = None
    try:
        from google.colab import userdata
        _api_key = userdata.get('DEEPSEEK_API_KEY')
    except Exception:
        pass
    if not _api_key:
        _api_key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not _api_key:
        raise RuntimeError("DEEPSEEK_API_KEY 없음 — Colab userdata 또는 환경변수에 설정하세요")
    client = OpenAI(api_key=_api_key, base_url="https://api.deepseek.com")

    summary = {
        "현재가": f"{CURRENT_PRICE:,.0f}",
        "2차반등": f"{elapsed}/{rally_days_est}일 ({actual_return*100:+.1f}%)",
        "목표": {"grind": f"{grind_target:,.0f}", "burst": f"{burst_target:,.0f}"},
        "리듬": {"grind_편차": f"{dev_grind*100:+.0f}%p", "burst_편차": f"{dev_burst*100:+.0f}%p",
                "가속도": f"{accel_need:.1f}배"},
        "핵심지표": {
            "RSI": f"{_rsi_v:.0f}",
            "상승일비중": f"{up_ratio*100:.0f}%",
            "시장폭": f"{_breadth_above}/{_breadth_n}종목({_breadth_pct:.0f}%)",
            "박스": f"{_box_low:,.0f}~{_box_high:,.0f}",
            "일별변동성": f"{daily_vol*100:.1f}%",
            "VIX기간구조": f"{vix_term_now:+.1f}%" if pd.notna(vix_term_now) else "N/A",
            "SOXX_CMF": f"{cmf_now:+.2f}" if pd.notna(cmf_now) else "N/A",
        },
        "신호": {"판정": judgment, "핵심A": core_a_count, "B": n_b, "C": len(active_c)},
        "단기고점": top_verdict,
        "익일방향": f"{nd_sig} ({nd_acc*100:.0f}%)" if nd_dir != "관망" else "무신호",
        "burst트리거": f"{_bt_score}/6 — {_bt_state}",
        "시나리오": {"grind": f"{p_grind*100:.0f}%", "burst": f"{p_burst*100:.0f}%", "break": f"{p_break*100:.0f}%"},
        "손절선": f"{TROUGH_2_PRICE*0.97:,.0f}",
        "TOP3_신호": top3_desc,
        # v32.3: 청구서 4개 (장기추세·랠리질·거래량·충격모듈)
        "장기추세": _regime,
        "MA50_MA200": (f"{_ma50:,.0f} / {_ma200:,.0f}" if (pd.notna(_ma50) and pd.notna(_ma200)) else "N/A"),
        "랠리질": {"야간20일": f"{_rally_on20:+.1f}%", "주간20일": f"{_rally_id20:+.1f}%", "취약": bool(_rally_fragile)},
        "거래량": (f"SOXX {_vol_now/1e6:,.1f}M / 20일평균 {_vol_ma20/1e6:,.1f}M ({_vol_ratio:.2f}×)" if pd.notna(_vol_ratio) else "N/A"),
        "충격모듈": (f"🔴 충격일 — SOX {_sret_now:+.2f}% / VIX {_vchg_now:+.1f}%" if _shock_now else "해당 없음"),
        # v31: 3단계 저점/고점 + 캔들 5단계 + 추세 필터
        "추세": "상승 (MA20 위)" if _trend_up else "하락 (MA20 아래)",
        "저점_3단계": _fired_low_tiers,
        "고점_3단계": _fired_high_tiers,
        "캔들_저점": [f"{_nm} ({_p5}%)" for _p5, _nm in _fired_low_active[:3]],
        "캔들_고점": [f"{_nm} (하락 {100-_p5}%)" for _p5, _nm in _fired_high_active[:3]],
    }

    prompt = "\n".join([
        "[역할] 반도체(SOX) 지수 투자자를 돕는 시장 분석가.",
        "[배경] 2000년과 2026년 SOX 파동 유사성(규모는 닮음, 속도는 느림). 목표 10,638/12,928.",
        "지금 박스는 급등 전 정상 조정. 관건은 '언제 돌파가 나오는지'.",
        "[용어] VIX기간구조 = VIX/VIX3M-1 → 음수=콘탱고(정상·안정), 양수=백워데이션(단기 공포).",
        "[용어] '가속도 N배' = burst 목표 도달에 필요한 속도가 현재의 N배라는 뜻(느린 속도라는 뜻이 아님).",
        "[해석 규칙] VIX 20 미만 국면의 충격일은 과거에 3~5일 추가 약세가 잦았음. MA200 아래면 상승을 '반등'으로 표현.",
        "",
        "[모델 출력]",
        json.dumps(summary, ensure_ascii=False, indent=2),
        "",
        "[요청] 아래 형식으로 한국어로 설명:",
        "## 📌 한 줄 요약",
        "## 1️⃣ 현재 상황",
        "## 2️⃣ 핵심 지표 (표로, 각 지표 의미 해석 포함)",
        "## 3️⃣ TOP 3 신호 (가장 확률 높은 3개 — 각각 어떤 일이 몇% 확률인지)",
        "## 4️⃣ burst 트리거 — 언제 돌파하나",
        "## 5️⃣ 행동 가이드",
        "핵심만 명확하게, 표와 이모지 적극 사용.",
    ])

    print("  🤖 DeepSeek API 호출 중...")
    resp = client.chat.completions.create(
        model=AI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
    )
    _ai_text = resp.choices[0].message.content
    print("\n" + _ai_text)
    print("\n" + "=" * 90)

except Exception as e:
    print(f"  ⚠️ AI 해설 실패: {e}")
    print("=" * 90)


# ══════════════════════════════════ [17] PWA용 JSON 리포트 저장 (v32) ══════════════════════════════════
try:
    _vix_now_out = latest.get("VIX", np.nan)
    _report = {
        "updated": str(CURRENT_DATE.date()),
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "price": round(CURRENT_PRICE, 1),
        "trough2": round(TROUGH_2_PRICE, 1),
        "elapsed": int(elapsed), "rallyDaysEst": int(rally_days_est),
        "actualReturnPct": round(actual_return * 100, 1),
        "targets": {"grind": round(grind_target), "burst": round(burst_target),
                    "bandLo": round(target_lo), "bandHi": round(target_hi)},
        "scenarios": {"grind": round(p_grind, 3), "burst": round(p_burst, 3), "break": round(p_break, 3)},
        "burst": {"score": int(_bt_score), "max": len(_bt_show), "state": _bt_state,
                  "flags": [{"name": n, "on": bool(f)} for n, f in zip(_bt_show, _bt_flags)]},
        "judgment": judgment, "topVerdict": top_verdict,
        "breadth": {"above": int(_breadth_above), "n": int(_breadth_n), "pct": round(_breadth_pct)},
        "rsi": round(float(_rsi_v), 0),
        "vix": (round(float(_vix_now_out), 1) if pd.notna(_vix_now_out) else None),
        "vixTerm": (round(float(vix_term_now), 1) if pd.notna(vix_term_now) else None),
        "cmf": (round(float(cmf_now), 2) if pd.notna(cmf_now) else None),
        # v32.3: 장기추세·랠리 질·거래량·충격 모듈
        "regime": {"ma50": (round(_ma50, 1) if pd.notna(_ma50) else None),
                   "ma200": (round(_ma200, 1) if pd.notna(_ma200) else None),
                   "state": _regime},
        "rally": {"on5": (round(_rally_on5, 2) if pd.notna(_rally_on5) else None),
                  "id5": (round(_rally_id5, 2) if pd.notna(_rally_id5) else None),
                  "on20": (round(_rally_on20, 2) if pd.notna(_rally_on20) else None),
                  "id20": (round(_rally_id20, 2) if pd.notna(_rally_id20) else None),
                  "fragile": bool(_rally_fragile)},
        "volume": {"soxx": (round(_vol_now / 1e6, 1) if pd.notna(_vol_now) else None),
                   "ma20": (round(_vol_ma20 / 1e6, 1) if pd.notna(_vol_ma20) else None),
                   "ratio": (round(float(_vol_ratio), 2) if pd.notna(_vol_ratio) else None)},
        "shock": ({"active": True, "soxRet": round(float(_sret_now), 2),
                   "vixChg": round(float(_vchg_now), 1),
                   "nAll": _shock_info["n_all"], "nQuad": _shock_info["n_quad"],
                   "quad": _shock_info["quad"]} if (_shock_now and _shock_info) else {"active": False}),
        "tier": {"low": _fired_low_tiers, "high": _fired_high_tiers},
        "candle": {"trendUp": bool(_trend_up),
                   "low": [f"{_nm} ({_p5}%)" for _p5, _nm in _fired_low_active],
                   "high": [f"{_nm} (하락 {100 - _p5}%)" for _p5, _nm in _fired_high_active]},
        "top3": top3_desc,
        "path": [{"date": dates[i].strftime("%Y-%m-%d"),
                  "real": round(float(real_path[i])),
                  "exp": round(float(exp_path[i]))} for i in range(min(n_path, 30))],
        "ai": _ai_text,
    }
    os.makedirs("docs", exist_ok=True)
    with open("docs/latest.json", "w", encoding="utf-8") as _f:
        json.dump(_report, _f, ensure_ascii=False, indent=2)
    print("  💾 docs/latest.json 저장 완료")
except Exception as e:
    print(f"  ⚠️ latest.json 저장 실패: {e}")
