import unittest

import numpy as np
import pandas as pd

import lunar_cycle as lc


AUTHOR = pd.to_datetime(["2024-04-22 15:30", "2025-04-09 15:30", "2026-03-27 14:30", "2027-03-15 18:30"])

# 作者〈2027 Intermediate-Term Delta Points〉表格（2026-11-23 文，圖片逐格抄錄）
AUTHOR_FULL_MOONS = pd.to_datetime([
    "2026-11-24 09:53", "2026-12-23 20:26", "2027-01-22 07:17", "2027-02-20 18:23",
    "2027-03-22 06:44", "2027-04-20 18:27", "2027-05-20 06:59", "2027-06-18 20:44",
    "2027-07-18 23:45", "2027-08-17 05:29", "2027-09-16 01:04", "2027-10-15 15:47",
    "2027-11-14 04:26", "2027-12-13 17:09", "2028-01-12 00:03", "2028-02-10 15:04",
    "2028-03-11 03:06",
])
AUTHOR_ITD_POINTS = {
    "2026-11-23": ["2026-11-23", "2026-12-07", "2026-12-15", "2026-12-22", "2026-12-29", "2027-01-06",
                   "2027-01-22", "2027-01-30", "2027-02-06", "2027-02-14", "2027-02-28", "2027-03-09"],
    "2027-03-21": ["2027-03-21", "2027-04-04", "2027-04-12", "2027-04-19", "2027-04-26", "2027-05-04",
                   "2027-05-20", "2027-05-28", "2027-06-04", "2027-06-12", "2027-06-26", "2027-07-05"],
    "2027-07-17": ["2027-07-17", "2027-07-31", "2027-08-08", "2027-08-15", "2027-08-23", "2027-08-31",
                   "2027-09-16", "2027-09-24", "2027-10-01", "2027-10-09", "2027-10-23", "2027-11-01"],
    "2027-11-13": ["2027-11-13", "2027-11-27", "2027-12-05", "2027-12-12", "2027-12-19", "2027-12-27",
                   "2028-01-12", "2028-01-20", "2028-01-27", "2028-02-04", "2028-02-18", "2028-02-27"],
}
# 作者後段表格的小時數時區不一致，這 4 次滿月的美東日期比作者早一天（已人工核對，見 lunar_cycle 模組說明）
AUTHOR_HOUR_INCONSISTENT_MOONS = {"2027-09-16", "2027-11-14", "2028-01-12", "2028-03-11"}

POLARITY = {pd.Timestamp("2026-11-23").date(): "低"}


def _computed_moons():
    k0 = lc.ITD_ANCHOR_FULL_MOON_K
    return [lc.full_moon_utc(k0 + i).tz_convert(lc.ITD_TZ).tz_localize(None) for i in range(len(AUTHOR_FULL_MOONS))]


class MtdTests(unittest.TestCase):
    def test_bundled_nodes_file_loads_author_dates(self):
        nodes = lc.load_author_nodes()
        self.assertEqual(list(nodes["datetime"].dt.date.astype(str))[:3], ["2024-04-22", "2025-04-09", "2026-03-27"])

    def test_projection_interval_is_author_mean_not_definition(self):
        gap = lc.projection_interval_days(pd.Series(AUTHOR))
        self.assertAlmostEqual(gap, (AUTHOR[-1] - AUTHOR[0]).total_seconds() / 86400 / 3, places=6)
        self.assertLess(gap, lc.MTD_DAYS)

    def test_single_node_falls_back_to_definition(self):
        self.assertAlmostEqual(lc.projection_interval_days(pd.Series(AUTHOR[:1])), lc.MTD_DAYS)

    def test_mtd_nodes_keep_author_dates_and_mark_projections(self):
        nodes = lc.build_mtd_nodes(AUTHOR, "2024-01-01", "2027-06-01")
        author_rows = nodes[~nodes["projected"]]
        self.assertEqual(list(author_rows["date"]), list(AUTHOR))
        self.assertTrue(nodes.iloc[0]["projected"])
        self.assertLessEqual(nodes.iloc[0]["date"], pd.Timestamp("2024-01-01"))
        self.assertTrue(nodes.iloc[-1]["projected"])
        self.assertGreaterEqual(nodes.iloc[-1]["date"], pd.Timestamp("2027-06-01"))


class FullMoonTests(unittest.TestCase):
    def test_anchor_is_author_first_full_moon(self):
        self.assertEqual(lc.full_moon_k_near("2026-11-24 15:00"), lc.ITD_ANCHOR_FULL_MOON_K)

    def test_first_eight_moons_match_author_in_us_eastern_to_the_minute(self):
        for computed, author in zip(_computed_moons()[:8], AUTHOR_FULL_MOONS[:8]):
            self.assertLessEqual(abs((computed - author).total_seconds()), 180, f"{computed} vs {author}")

    def test_all_moons_match_author_minutes_modulo_whole_hours(self):
        # 作者後段的小時數時區不一致，但分鐘數全部吻合 → 證明天文計算本身正確
        for computed, author in zip(_computed_moons(), AUTHOR_FULL_MOONS):
            diff = (author - computed).total_seconds()
            remainder = min(diff % 3600, 3600 - diff % 3600)
            self.assertLessEqual(remainder, 180, f"{computed} vs {author}")

    def test_known_full_moon_far_from_table(self):
        # 2020-03-09 17:48 UTC 的滿月（超級月亮），驗證公式在表外年份也可用
        moon = lc.full_moon_utc(lc.full_moon_k_near("2020-03-09"))
        self.assertLessEqual(abs((moon - pd.Timestamp("2020-03-09 17:48", tz="UTC")).total_seconds()), 180)


class ItdTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.points = lc.build_itd_points("2026-11-01", "2028-03-01", POLARITY)

    def _cycle(self, start):
        rows = self.points[self.points["cycle_start"] == pd.Timestamp(start)].sort_values("point")
        return rows

    def test_first_two_cycles_match_author_table_exactly(self):
        for start in ("2026-11-23", "2027-03-21"):
            rows = self._cycle(start)
            self.assertEqual(list(rows["point"]), list(range(1, 13)))
            self.assertEqual(list(rows["date"].dt.strftime("%Y-%m-%d")), AUTHOR_ITD_POINTS[start])

    def test_current_cycle_keeps_author_clock_time(self):
        rows = self._cycle("2026-11-23")
        self.assertEqual(rows.iloc[0]["date"].strftime("%Y-%m-%d %H:%M"), "2026-11-23 09:53")

    def test_later_cycles_differ_only_where_author_hours_are_inconsistent(self):
        computed_starts = sorted(self.points["cycle_start"].unique())
        for author_start, author_dates in list(AUTHOR_ITD_POINTS.items())[2:]:
            nearest = min(computed_starts, key=lambda d: abs((pd.Timestamp(d) - pd.Timestamp(author_start)).days))
            rows = self.points[self.points["cycle_start"] == nearest].sort_values("point")
            for (_, row), author_date in zip(rows.iterrows(), author_dates):
                gap = (row["date"].normalize() - pd.Timestamp(author_date)).days
                if gap != 0:
                    self.assertEqual(gap, -1)
                    self.assertIn((row["full_moon"] + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                                  AUTHOR_HOUR_INCONSISTENT_MOONS)

    def test_polarity_alternates_from_author_p1_and_only_p2_may_invert(self):
        rows = self._cycle("2026-11-23")
        self.assertEqual(list(rows["polarity"]), ["低", "高"] * 6)
        self.assertEqual(list(rows.loc[rows["may_invert"], "point"]), [2])
        self.assertTrue((self._cycle("2027-03-21")["polarity"] == "未定").all())


class StatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mtd = lc.build_mtd_nodes(AUTHOR, "2024-01-01", "2027-12-01")
        cls.itd = lc.build_itd_points("2026-01-01", "2027-12-01", POLARITY)

    def test_today_next_itd_is_point_3_in_four_days(self):
        status = lc.cycle_status(pd.Timestamp("2026-12-11"), self.mtd, self.itd, window_days=4)
        nxt = status["itd"]["next_point"]
        self.assertEqual(nxt["point"], 3)
        self.assertEqual(nxt["polarity"], "低")
        self.assertEqual(status["itd"]["days_to_next"], 4)
        self.assertTrue(status["itd"]["in_window"])
        self.assertFalse(status["mtd"]["in_window"])
        self.assertFalse(status["resonance"])
        self.assertEqual(status["mtd"]["next"], AUTHOR[3])
        self.assertEqual(status["itd_cycle"]["last"].strftime("%Y-%m-%d"), "2026-11-23")

    def test_resonance_needs_both_windows(self):
        # MTD 2027-03-15 與最近的 ITD 點（03-09、03-21）各差 6 天
        narrow = lc.cycle_status(pd.Timestamp("2027-03-15"), self.mtd, self.itd, window_days=4)
        self.assertTrue(narrow["mtd"]["in_window"])
        self.assertFalse(narrow["resonance"])
        wide = lc.cycle_status(pd.Timestamp("2027-03-15"), self.mtd, self.itd, window_days=7)
        self.assertTrue(wide["resonance"])

    def test_status_accepts_timezone_aware_today(self):
        status = lc.cycle_status(pd.Timestamp("2026-12-11 09:00", tz="Asia/Taipei"), self.mtd, self.itd)
        self.assertEqual(status["mtd"]["next"], AUTHOR[3])

    def test_upcoming_lists_next_points_with_days(self):
        upcoming = lc.upcoming_itd_points(self.itd, "2026-12-11", count=3)
        self.assertEqual(list(upcoming["point"]), [3, 4, 5])
        self.assertEqual(list(upcoming["days_away"]), [4, 11, 18])

    def test_bundled_polarity_file(self):
        self.assertEqual(lc.load_itd_polarity(), POLARITY)


class DrawingTests(unittest.TestCase):
    def test_arc_points_start_and_end_on_base(self):
        arcs = lc.arc_points(AUTHOR[:3], base=100.0, height=50.0, n=21)
        self.assertEqual(arcs["arc_id"].nunique(), 2)
        first = arcs[arcs["arc_id"] == 0]
        self.assertAlmostEqual(first["value"].iloc[0], 100.0)
        self.assertAlmostEqual(first["value"].iloc[-1], 100.0)
        self.assertAlmostEqual(first["value"].max(), 150.0)

    def test_retest_uses_second_half_high_and_only_known_prices(self):
        dates = pd.bdate_range("2024-04-22", "2026-01-15")
        prices = pd.Series(np.linspace(100.0, 200.0, len(dates)), index=dates)
        prices.loc["2024-06-03"] = 999.0  # 前半段的高點不能被選中
        mtd = pd.DataFrame({"date": AUTHOR[:3], "projected": [False, False, False]})
        levels = lc.retest_levels(prices, mtd)
        self.assertEqual(len(levels), 2)
        first = levels.iloc[0]
        self.assertTrue(first["complete"])
        self.assertLess(first["level"], 999.0)
        self.assertEqual(first["start"], prices[: AUTHOR[1]].index[-1])
        second = levels.iloc[1]
        self.assertFalse(second["complete"])
        self.assertEqual(second["start"], dates[-1])  # 進行中的區間只看到最新價


if __name__ == "__main__":
    unittest.main()
