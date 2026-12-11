"""月亮週期時間窗（Delta Phenomenon 術語：MTD／ITD）核心計算。

本模組不依賴 Streamlit；UI 與資料下載留在 market_dashboard.py。
用途是「時間提醒」，不是交易訊號：只回答「今天離下一個週期節點還有幾天、是否落在時間窗內」。

節點來源（A 為主、B 為輔）：
- A：作者在文章圖上標的 MTD 節點，存在 lunar_cycle_data/nodes.csv，作者更新時手動改這個檔。
- B：作者還沒給的節點，用作者節點的平均間隔往前／往後推算，並標成「推算」。
- ITD 節點＝每段 MTD 區間三等分（作者圖上小拱形的畫法）。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


SYNODIC_MONTH_DAYS = 29.5305888531
MTD_DAYS = 12 * SYNODIC_MONTH_DAYS  # 一個月亮年 ≈ 354.37 天（定義值，作者實際節點間隔約 352～353 天）
ITD_DAYS = 4 * SYNODIC_MONTH_DAYS   # ≈ 118.12 天
LTD_DAYS = 48 * SYNODIC_MONTH_DAYS  # ≈ 1417.47 天
ITD_PER_MTD = 3

DEFAULT_NODES_PATH = Path(__file__).resolve().parent / "lunar_cycle_data" / "nodes.csv"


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


def build_itd_nodes(mtd_nodes: pd.DataFrame) -> pd.DataFrame:
    """每段 MTD 區間三等分得到 ITD 節點；區間任一端是推算，該段 ITD 也算推算。

    MTD 節點本身也是 ITD 節點（is_mtd=True）。
    """
    rows = []
    records = mtd_nodes.sort_values("date").to_dict("records")
    for left, right in zip(records, records[1:]):
        span = right["date"] - left["date"]
        projected = bool(left["projected"] or right["projected"])
        rows.append((left["date"], bool(left["projected"]), True))
        for k in range(1, ITD_PER_MTD):
            rows.append((left["date"] + span * k / ITD_PER_MTD, projected, False))
    if records:
        last = records[-1]
        rows.append((last["date"], bool(last["projected"]), True))
    return pd.DataFrame(rows, columns=["date", "projected", "is_mtd"])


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


def cycle_status(today, mtd_nodes: pd.DataFrame, itd_nodes: pd.DataFrame, window_days: int = 7) -> dict:
    """今天在 MTD／ITD 週期的位置；時間窗＝離最近節點（前或後）不超過 window_days 個日曆天。

    resonance＝同時落在 MTD 與 ITD 時間窗（MTD 節點一定也是 ITD 節點，所以等於「靠近 MTD 節點」）。
    """
    today = pd.Timestamp(today)
    if today.tzinfo is not None:
        today = today.tz_localize(None)
    mtd = _segment_status(today, mtd_nodes["date"], window_days)
    itd = _segment_status(today, itd_nodes["date"], window_days)
    proj_lookup = dict(zip(mtd_nodes["date"], mtd_nodes["projected"]))
    proj_lookup_itd = dict(zip(itd_nodes["date"], itd_nodes["projected"]))
    mtd["next_projected"] = bool(proj_lookup.get(mtd["next"], False)) if mtd["next"] is not None else None
    itd["next_projected"] = bool(proj_lookup_itd.get(itd["next"], False)) if itd["next"] is not None else None
    return {"mtd": mtd, "itd": itd, "resonance": bool(mtd["in_window"] and itd["in_window"])}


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
