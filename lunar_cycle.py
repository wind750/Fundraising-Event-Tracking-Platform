"""月亮週期時間窗（Delta Phenomenon 術語：MTD／ITD）核心計算。

本模組不依賴 Streamlit；UI 與資料下載留在 market_dashboard.py。
用途是「時間提醒」，不是交易訊號：只回答「今天離下一個週期節點還有幾天、是否落在時間窗內」。

MTD（一年月亮週期）：
- 作者在文章圖上標的節點存在 lunar_cycle_data/nodes.csv，作者更新時手動改這個檔。
- 作者還沒給的節點，用作者節點的平均間隔往前／往後推算，並標成「推算」。

ITD（四個月亮月週期，作者 2026-11-23〈2027 Intermediate-Term Delta Points〉的規則）：
- 每 4 次滿月為一輪；第 1 次滿月＝錨點 2026-11-24（作者表上的 Red 列），往前往後每 4 次滿月循環。
- 每輪 12 個轉折點＝某次滿月時刻＋固定天數（見 ITD_POINT_RULES），時間窗 ±4 個日曆天。
- 滿月時刻用 Meeus《Astronomical Algorithms》第 49 章公式自算（不需外部套件），日期採美東時間：
  作者表前 8 次滿月（到 2027-06）與美東時間逐分吻合；後段表格的小時數時區不一致，
  有 4 次滿月日期與本模組差 1 天（2027-09、2027-11、2028-01、2028-03），仍在作者的 ±4 天容許內。
- 高低：作者只給了 2026-11 那輪 #1＝低點（lunar_cycle_data/itd_polarity.csv）；#1 為低時奇數點低、偶數點高，
  只有 #2 可能反轉。其他輪作者沒寫的一律「未定」。
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytz


SYNODIC_MONTH_DAYS = 29.5305888531
MTD_DAYS = 12 * SYNODIC_MONTH_DAYS  # 一個月亮年 ≈ 354.37 天（定義值，作者實際節點間隔約 352～353 天）
ITD_DAYS = 4 * SYNODIC_MONTH_DAYS   # ≈ 118.12 天
LTD_DAYS = 48 * SYNODIC_MONTH_DAYS  # ≈ 1417.47 天

DATA_DIR = Path(__file__).resolve().parent / "lunar_cycle_data"
DEFAULT_NODES_PATH = DATA_DIR / "nodes.csv"
DEFAULT_POLARITY_PATH = DATA_DIR / "itd_polarity.csv"

ITD_TZ = pytz.timezone("America/New_York")
ITD_ANCHOR_FULL_MOON_K = 332.5  # Meeus 月相序號：2026-11-24 14:53 UTC 的滿月＝作者 ITD 第 1 次滿月
ITD_WINDOW_DAYS = 4             # 作者：Intermediate-Term Delta Points (± 4 CD)
# (點號, 該輪第幾次滿月 0～3, 相對該次滿月的天數)；由作者 2026-11～2028-04 的表反推，5 輪全部一致
ITD_POINT_RULES = (
    (1, 0, -1), (2, 0, 13), (3, 0, 21), (4, 0, 28),
    (5, 1, 6), (6, 1, 14),
    (7, 2, 0), (8, 2, 8), (9, 2, 15), (10, 2, 23),
    (11, 3, 8), (12, 3, 17),
)


# ---------------------------------------------------------------- MTD

def load_author_nodes(path: str | Path = DEFAULT_NODES_PATH) -> pd.DataFrame:
    """讀作者標的 MTD 節點；回傳依時間排序、去重後的 DataFrame。"""
    frame = pd.read_csv(path, encoding="utf-8")
    frame["datetime"] = pd.to_datetime(frame["datetime"], errors="coerce")
    frame = frame.dropna(subset=["datetime"])
    frame = frame[frame["cycle"].astype(str).str.upper() == "MTD"]
    frame = frame.drop_duplicates(subset=["datetime"]).sort_values("datetime").reset_index(drop=True)
    return frame


def projection_interval_days(author_dates: pd.Series) -> float:
    """推算用的節點間隔：作者節點的平均間隔；不足兩個節點時退回定義值 MTD_DAYS。"""
    dates = pd.to_datetime(pd.Series(author_dates)).sort_values()
    if len(dates) < 2:
        return MTD_DAYS
    gaps = dates.diff().dropna().dt.total_seconds() / 86400.0
    return float(gaps.mean())


def build_mtd_nodes(author_dates, start, end) -> pd.DataFrame:
    """作者節點＋往前／往後推算到涵蓋 [start, end]（兩端各多一個節點，拱形才畫得完整）。

    回傳欄位：date（Timestamp）、projected（bool）。
    """
    dates = sorted(pd.to_datetime(pd.Series(author_dates)).tolist())
    if not dates:
        raise ValueError("至少需要一個作者節點")
    start = pd.Timestamp(start)
    end = pd.Timestamp(end)
    step = pd.Timedelta(days=projection_interval_days(pd.Series(dates)))

    rows = [(d, False) for d in dates]
    cursor = dates[0]
    while cursor > start:
        cursor = cursor - step
        rows.insert(0, (cursor, True))
    cursor = dates[-1]
    while cursor < end:
        cursor = cursor + step
        rows.append((cursor, True))
    return pd.DataFrame(rows, columns=["date", "projected"])


# ---------------------------------------------------------------- 滿月（Meeus 第 49 章）

_PLANETARY_TERMS = (
    (299.77, 0.107408, 0.000325), (251.88, 0.016321, 0.000165), (251.83, 26.651886, 0.000164),
    (349.42, 36.412478, 0.000126), (84.66, 18.206239, 0.000110), (141.74, 53.303771, 0.000062),
    (207.14, 2.453732, 0.000060), (154.84, 7.306860, 0.000056), (34.52, 27.261239, 0.000047),
    (207.19, 0.121824, 0.000042), (291.34, 1.844379, 0.000040), (161.72, 24.198154, 0.000037),
    (239.56, 25.513099, 0.000035), (331.55, 3.592518, 0.000023),
)


def _full_moon_jde(k: float) -> float:
    """k＝整數＋0.5 的滿月序號；回傳力學時（TT）儒略日。精度約數十秒。"""
    T = k / 1236.85
    jde = 2451550.09766 + 29.530588861 * k + 0.00015437 * T**2 - 0.000000150 * T**3 + 0.00000000073 * T**4
    E = 1 - 0.002516 * T - 0.0000074 * T**2
    rad = math.radians
    M = rad(2.5534 + 29.10535670 * k - 0.0000014 * T**2 - 0.00000011 * T**3)
    Mp = rad(201.5643 + 385.81693528 * k + 0.0107582 * T**2 + 0.00001238 * T**3 - 0.000000058 * T**4)
    F = rad(160.7108 + 390.67050284 * k - 0.0016118 * T**2 - 0.00000227 * T**3 + 0.000000011 * T**4)
    Om = rad(124.7746 - 1.56375588 * k + 0.0020672 * T**2 + 0.00000215 * T**3)
    s = math.sin
    corr = (-0.40614 * s(Mp) + 0.17302 * E * s(M) + 0.01614 * s(2 * Mp) + 0.01043 * s(2 * F)
            + 0.00734 * E * s(Mp - M) - 0.00515 * E * s(Mp + M) + 0.00209 * E * E * s(2 * M)
            - 0.00111 * s(Mp - 2 * F) - 0.00057 * s(Mp + 2 * F) + 0.00056 * E * s(2 * Mp + M)
            - 0.00042 * s(3 * Mp) + 0.00042 * E * s(M + 2 * F) + 0.00038 * E * s(M - 2 * F)
            - 0.00024 * E * s(2 * Mp - M) - 0.00017 * s(Om) - 0.00007 * s(Mp + 2 * M)
            + 0.00004 * s(2 * Mp - 2 * F) + 0.00004 * s(3 * M) + 0.00003 * s(Mp + M - 2 * F)
            + 0.00003 * s(2 * Mp + 2 * F) - 0.00003 * s(Mp + M + 2 * F) + 0.00003 * s(Mp - M + 2 * F)
            - 0.00002 * s(Mp - M - 2 * F) - 0.00002 * s(3 * Mp + M) + 0.00002 * s(4 * Mp))
    planetary = 0.0
    for i, (a0, a1, coef) in enumerate(_PLANETARY_TERMS):
        angle = a0 + a1 * k + (-0.009173 * T**2 if i == 0 else 0.0)
        planetary += coef * s(rad(angle))
    return jde + corr + planetary


def _delta_t_seconds(year: float) -> float:
    """TT−UT（秒），NASA 多項式近似；對日期級用途誤差可忽略。"""
    t = year - 2000.0
    if year >= 2005:
        return 62.92 + 0.32217 * t + 0.005589 * t**2
    if year >= 1986:
        return (63.86 + 0.3345 * t - 0.060374 * t**2 + 0.0017275 * t**3
                + 0.000651814 * t**4 + 0.00002373599 * t**5)
    u = year - 1975.0
    return 45.45 + 1.067 * u - u**2 / 260 - u**3 / 718


def full_moon_utc(k: float) -> pd.Timestamp:
    """第 k 次滿月（k＝整數＋0.5）的 UTC 時刻。"""
    jde = _full_moon_jde(k)
    tt = datetime(2000, 1, 1, 12) + timedelta(days=jde - 2451545.0)
    ut = tt - timedelta(seconds=_delta_t_seconds(tt.year + tt.timetuple().tm_yday / 365.25))
    return pd.Timestamp(ut, tz="UTC").round("s")


def full_moon_k_near(when) -> float:
    """最接近指定時刻的滿月序號。"""
    ts = pd.Timestamp(when)
    year = ts.year + (ts.dayofyear - 1) / 365.25
    guess = math.floor((year - 2000) * 12.3685) + 0.5
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    return min((guess + d for d in (-2, -1, 0, 1, 2)),
               key=lambda kk: abs((full_moon_utc(kk) - ts).total_seconds()))


# ---------------------------------------------------------------- ITD

def load_itd_polarity(path: str | Path = DEFAULT_POLARITY_PATH) -> dict:
    """讀作者給的各輪 #1 高低：回傳 {#1 日期(date): '低' 或 '高'}。檔案不存在時回傳空 dict。"""
    path = Path(path)
    if not path.exists():
        return {}
    frame = pd.read_csv(path, encoding="utf-8")
    frame["p1_date"] = pd.to_datetime(frame["p1_date"], errors="coerce")
    frame = frame.dropna(subset=["p1_date"])
    return {d.date(): str(p).strip() for d, p in zip(frame["p1_date"], frame["p1_polarity"])}


def build_itd_points(start, end, polarity: dict | None = None) -> pd.DataFrame:
    """產生涵蓋 [start, end] 的 ITD 轉折點（兩端各多算一輪）。

    回傳欄位：date（美東時間、去掉時區的 Timestamp）、point（1～12）、cycle_start（該輪 #1 的日期）、
    full_moon（所依據的滿月，美東時間）、polarity（低／高／未定）、may_invert（只有 #2 為 True）。
    """
    polarity = polarity or {}
    start = pd.Timestamp(start)
    end = pd.Timestamp(end)
    k_first = full_moon_k_near(start - pd.Timedelta(days=ITD_DAYS))
    k_last = full_moon_k_near(end + pd.Timedelta(days=ITD_DAYS))
    # 對齊到每輪第 1 次滿月
    k = k_first - ((k_first - ITD_ANCHOR_FULL_MOON_K) % 4)
    rows = []
    while k <= k_last:
        moons = [full_moon_utc(k + i).tz_convert(ITD_TZ).tz_localize(None) for i in range(4)]
        cycle_start = (moons[0] + pd.Timedelta(days=-1)).normalize()
        p1 = polarity.get(cycle_start.date())
        for point, moon_idx, offset in ITD_POINT_RULES:
            if p1 in ("低", "高"):
                odd = p1
                even = "高" if p1 == "低" else "低"
                pol = odd if point % 2 == 1 else even
            else:
                pol = "未定"
            rows.append({
                "date": moons[moon_idx] + pd.Timedelta(days=offset),
                "point": point,
                "cycle_start": cycle_start,
                "full_moon": moons[moon_idx],
                "polarity": pol,
                "may_invert": point == 2,
            })
        k += 4
    return pd.DataFrame(rows).sort_values("date").reset_index(drop=True)


# ---------------------------------------------------------------- 狀態

def _segment_status(today: pd.Timestamp, nodes: pd.Series, window_days: int) -> dict:
    nodes = pd.to_datetime(pd.Series(nodes)).sort_values().reset_index(drop=True)
    day = today.normalize()
    norm = nodes.dt.normalize()
    past = nodes[norm <= day]
    future = nodes[norm > day]
    last_node = past.iloc[-1] if not past.empty else None
    next_node = future.iloc[0] if not future.empty else None
    days_to_next = (next_node.normalize() - day).days if next_node is not None else None
    days_since_last = (day - last_node.normalize()).days if last_node is not None else None
    nearest = min(abs((n - day).days) for n in norm) if len(norm) else None
    progress = None
    length = None
    if last_node is not None and next_node is not None:
        length = (next_node.normalize() - last_node.normalize()).days
        progress = days_since_last / length if length else None
    return {
        "last": last_node,
        "next": next_node,
        "days_to_next": days_to_next,
        "days_since_last": days_since_last,
        "length": length,
        "progress": progress,
        "in_window": nearest is not None and nearest <= window_days,
    }


def _point_row(points: pd.DataFrame, when) -> dict | None:
    if when is None:
        return None
    match = points[points["date"] == when]
    return match.iloc[0].to_dict() if not match.empty else None


def cycle_status(today, mtd_nodes: pd.DataFrame, itd_points: pd.DataFrame, window_days: int = ITD_WINDOW_DAYS) -> dict:
    """今天在 MTD 週期與 ITD 轉折點序列中的位置。

    時間窗＝離最近節點（前或後）不超過 window_days 個日曆天。
    resonance＝同時落在 MTD 節點與 ITD 轉折點的時間窗內。
    itd_cycle＝今天所在 ITD 輪（#1 到下一輪 #1）的進度。
    """
    today = pd.Timestamp(today)
    if today.tzinfo is not None:
        today = today.tz_localize(None)
    mtd = _segment_status(today, mtd_nodes["date"], window_days)
    proj_lookup = dict(zip(mtd_nodes["date"], mtd_nodes["projected"]))
    mtd["next_projected"] = bool(proj_lookup.get(mtd["next"], False)) if mtd["next"] is not None else None

    itd = _segment_status(today, itd_points["date"], window_days)
    itd["next_point"] = _point_row(itd_points, itd["next"])
    itd["last_point"] = _point_row(itd_points, itd["last"])
    starts = itd_points.loc[itd_points["point"] == 1, "date"]
    itd_cycle = _segment_status(today, starts, window_days)
    return {
        "mtd": mtd,
        "itd": itd,
        "itd_cycle": itd_cycle,
        "resonance": bool(mtd["in_window"] and itd["in_window"]),
    }


def upcoming_itd_points(itd_points: pd.DataFrame, today, count: int = 12) -> pd.DataFrame:
    """今天（含）以後的前 count 個 ITD 轉折點。"""
    day = pd.Timestamp(today)
    if day.tzinfo is not None:
        day = day.tz_localize(None)
    day = day.normalize()
    future = itd_points[itd_points["date"].dt.normalize() >= day].head(count).copy()
    future["days_away"] = (future["date"].dt.normalize() - day).dt.days
    return future


# ---------------------------------------------------------------- 繪圖輔助

def arc_points(node_dates, base: float, height: float, n: int = 48) -> pd.DataFrame:
    """相鄰節點之間畫半橢圓拱形；回傳 date、value、arc_id 供折線圖分組繪製。"""
    dates = sorted(pd.to_datetime(pd.Series(node_dates)).tolist())
    t = np.linspace(0.0, 1.0, n)
    shape = np.sqrt(np.clip(1.0 - (2.0 * t - 1.0) ** 2, 0.0, None))
    frames = []
    for i, (left, right) in enumerate(zip(dates, dates[1:])):
        xs = [left + (right - left) * float(x) for x in t]
        frames.append(pd.DataFrame({"date": xs, "value": base + height * shape, "arc_id": i}))
    if not frames:
        return pd.DataFrame(columns=["date", "value", "arc_id"])
    return pd.concat(frames, ignore_index=True)


def retest_levels(prices: pd.Series, mtd_nodes: pd.DataFrame) -> pd.DataFrame:
    """每段 MTD 區間「後半段的最高收盤」＝圖上的 Retest 水平線（只用已發生的價格）。

    回傳欄位：start（最高收盤那天）、end（該段 MTD 結束節點）、level、complete（該段是否已走完）。
    尚未開始的區間不輸出；進行中的區間只看到最新一筆價格為止。
    """
    series = pd.Series(prices).dropna().sort_index()
    if series.empty:
        return pd.DataFrame(columns=["start", "end", "level", "complete"])
    if series.index.tz is not None:
        series.index = series.index.tz_localize(None)
    last_date = series.index[-1]
    rows = []
    dates = mtd_nodes.sort_values("date")["date"].tolist()
    for left, right in zip(dates, dates[1:]):
        mid = left + (right - left) / 2
        if mid > last_date:
            continue
        half = series[(series.index >= mid.normalize()) & (series.index <= min(right, last_date))]
        if half.empty:
            continue
        rows.append({
            "start": half.idxmax(),
            "end": right,
            "level": float(half.max()),
            "complete": bool(right <= last_date),
        })
    return pd.DataFrame(rows, columns=["start", "end", "level", "complete"])
