import unittest

import numpy as np
import pandas as pd

import lunar_cycle as lc


AUTHOR = pd.to_datetime(["2024-04-22 15:30", "2025-04-09 15:30", "2026-03-27 14:30", "2027-03-15 18:30"])


class LunarCycleTests(unittest.TestCase):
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

    def test_itd_splits_each_mtd_segment_in_three(self):
        mtd = pd.DataFrame({"date": AUTHOR[:2], "projected": [False, False]})
        itd = lc.build_itd_nodes(mtd)
        self.assertEqual(len(itd), 4)
        self.assertEqual(list(itd["is_mtd"]), [True, False, False, True])
        gaps = itd["date"].diff().dropna().dt.total_seconds() / 86400
        self.assertTrue(np.allclose(gaps, gaps.iloc[0]))
        self.assertAlmostEqual(gaps.iloc[0], 352 / 3, places=6)

    def test_itd_inherits_projection_from_segment_end(self):
        mtd = pd.DataFrame({"date": AUTHOR[2:4].append(pd.DatetimeIndex(["2028-03-02"])), "projected": [False, False, True]})
        itd = lc.build_itd_nodes(mtd)
        second_segment_inner = itd[(itd["date"] > AUTHOR[3]) & ~itd["is_mtd"]]
        self.assertTrue(second_segment_inner["projected"].all())
        first_segment_inner = itd[(itd["date"] < AUTHOR[3]) & ~itd["is_mtd"]]
        self.assertFalse(first_segment_inner["projected"].any())

    def test_status_counts_days_to_next_nodes(self):
        mtd = lc.build_mtd_nodes(AUTHOR, "2024-01-01", "2027-06-01")
        itd = lc.build_itd_nodes(mtd)
        status = lc.cycle_status(pd.Timestamp("2026-12-11"), mtd, itd, window_days=7)
        self.assertEqual(status["mtd"]["next"], AUTHOR[3])
        self.assertEqual(status["mtd"]["days_to_next"], (pd.Timestamp("2027-03-15") - pd.Timestamp("2026-12-11")).days)
        self.assertFalse(status["mtd"]["next_projected"])
        self.assertGreater(status["mtd"]["progress"], 0.7)
        self.assertLess(status["mtd"]["progress"], 0.8)

    def test_window_and_resonance_near_mtd_node(self):
        mtd = lc.build_mtd_nodes(AUTHOR, "2024-01-01", "2027-06-01")
        itd = lc.build_itd_nodes(mtd)
        near = lc.cycle_status(pd.Timestamp("2027-03-10"), mtd, itd, window_days=7)
        self.assertTrue(near["resonance"])
        after = lc.cycle_status(pd.Timestamp("2027-03-20"), mtd, itd, window_days=7)
        self.assertTrue(after["mtd"]["in_window"])  # 節點後 5 天仍算時間窗
        far = lc.cycle_status(pd.Timestamp("2026-12-11"), mtd, itd, window_days=7)
        self.assertFalse(far["mtd"]["in_window"])

    def test_status_accepts_timezone_aware_today(self):
        mtd = lc.build_mtd_nodes(AUTHOR, "2024-01-01", "2027-06-01")
        itd = lc.build_itd_nodes(mtd)
        status = lc.cycle_status(pd.Timestamp("2026-12-11 09:00", tz="Asia/Taipei"), mtd, itd)
        self.assertEqual(status["mtd"]["next"], AUTHOR[3])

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
