import copy
import os
from pathlib import Path
import tempfile
import unittest

from pmx_toolkit import aggregate


def make_record(value, group="set_a", status="ok"):
    return {
        "group": group,
        "status": status,
        "horizontal": [
            {
                "v": 0.5,
                "t": [0.0, 0.5, 1.0],
                "x": [-0.5, 0.0, 0.5],
                "front_z": [value, value + 0.1, value],
            }
        ],
        "lid_edge": {"L": None, "R": None},
    }


class AggregateTests(unittest.TestCase):
    def test_median_and_iqr_on_synthetic_records(self):
        records = [make_record(0.2), make_record(0.4), make_record(0.6)]
        snapshot = copy.deepcopy(records)
        target = aggregate(records, group="set_a", v_values=[0.5])
        self.assertEqual(records, snapshot)
        self.assertEqual(target["schema"], "curve-aggregate/v1")
        self.assertEqual(target["group"], "set_a")
        self.assertEqual(target["sample_count"], 3)
        self.assertEqual(len(target["horizontal"]), 1)
        row = target["horizontal"][0]
        self.assertAlmostEqual(row["front_z"][0], 0.4, places=12)
        self.assertAlmostEqual(row["front_z_iqr"][0][0], 0.3, places=12)
        self.assertAlmostEqual(row["front_z_iqr"][1][0], 0.5, places=12)
        self.assertEqual(len(row["x_iqr"]), 2)
        self.assertEqual(len(row["x_iqr"][0]), 3)
        self.assertIsNone(target["lid_edge"]["L"])
        self.assertIsNone(target["lid_edge"]["R"])

    def test_shifted_v_grids_use_common_interpolation(self):
        records = []
        for index, offset in enumerate((0.0, 0.001, -0.001)):
            record = make_record(0.2 + index * 0.2)
            record["horizontal"] = []
            for v in (0.4, 0.5, 0.6):
                value = 0.2 + index * 0.2 + v
                record["horizontal"].append({
                    "v": v + offset,
                    "t": [round(v, 1)],
                    "x": [-0.5, 0.0, 0.5],
                    "front_z": [value, value + 0.1, value],
                })
            records.append(record)

        target = aggregate(records, v_values=[0.5])
        self.assertEqual(len(target["horizontal"]), 1)
        row = target["horizontal"][0]
        self.assertAlmostEqual(row["v"], 0.5, places=12)
        self.assertAlmostEqual(row["front_z"][0], 0.899, places=9)
        self.assertAlmostEqual(row["front_z"][1], 0.899 + 0.1, places=9)
        self.assertEqual(row["t"], [0.5])
        self.assertEqual(row["sample_count"], 3)

    def test_default_grid_coverage_and_group_status_filter(self):
        records = []
        for base in (0.1, 0.2, 0.3):
            rec = {
                "group": "set_a",
                "status": "ok",
                "horizontal": [
                    {"v": 0.0, "t": [0.0], "x": [base], "front_z": [base]},
                    {"v": 1.0, "t": [1.0], "x": [base], "front_z": [base]},
                ],
            }
            records.append(rec)
        records.append(make_record(9.9, group="other_group"))
        records.append(make_record(8.8, status="partial"))
        target = aggregate(records, group="set_a")
        self.assertEqual(len(target["horizontal"]), 381)
        self.assertAlmostEqual(target["horizontal"][0]["v"], 0.025, places=12)
        self.assertAlmostEqual(target["horizontal"][-1]["v"], 0.975, places=12)
        self.assertEqual(target["sample_count"], 3)
        self.assertAlmostEqual(target["horizontal"][10]["x"][0], 0.2, places=12)

        with self.assertRaises(ValueError):
            aggregate(records, group="missing_group")
        with self.assertRaises(ValueError):
            aggregate(records, group="set_a", min_samples=4)
        with self.assertRaises(ValueError):
            aggregate(records, group="set_a", min_samples=0)

    def test_lid_edge_per_point_median_any_length_and_missing_sides(self):
        def curve(shift, n=7):
            return [[float(i) + shift, 2.0 * i + shift, -shift] for i in range(n)]

        records = []
        for shift in (0.0, 1.0, 2.0):
            rec = make_record(shift)
            rec["lid_edge"] = {"L": curve(shift), "R": None}
            records.append(rec)
        # Two partial-R curves -> fewer than min_samples -> R is None.
        records[0]["lid_edge"]["R"] = curve(5.0)
        records[1]["lid_edge"]["R"] = curve(5.0)

        target = aggregate(records, group="set_a", v_values=[0.5])
        left = target["lid_edge"]["L"]
        self.assertIsNotNone(left)
        self.assertEqual(left["sample_count"], 3)
        self.assertEqual(len(left["points"]), 7)
        self.assertEqual(len(left["iqr"]), 2)
        self.assertEqual(len(left["iqr"][0]), 7)
        for i in range(7):
            self.assertAlmostEqual(left["points"][i][0], float(i) + 1.0, places=12)
            self.assertAlmostEqual(left["points"][i][2], -1.0, places=12)
        self.assertIsNone(target["lid_edge"]["R"])

        # Inconsistent curve point counts are rejected into None for that side.
        records[1]["lid_edge"]["L"] = curve(1.0, n=9)
        inconsistent = aggregate(records, group="set_a", v_values=[0.5])
        self.assertIsNone(inconsistent["lid_edge"]["L"])

    def test_min_samples_two_and_mismatched_columns_error(self):
        two = aggregate(
            [make_record(0.2), make_record(0.6)], group="set_a",
            min_samples=2, v_values=[0.5],
        )
        self.assertEqual(two["sample_count"], 2)
        self.assertAlmostEqual(two["horizontal"][0]["front_z"][0], 0.4, places=12)

        bad = [make_record(0.2), make_record(0.4)]
        bad[1]["horizontal"][0]["x"] = [0.1, 0.2]
        with self.assertRaises(ValueError):
            aggregate(bad, group="set_a", v_values=[0.5])

    def test_pure_function_writes_no_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            before = set(Path(tmp).iterdir())
            old_cwd = os.getcwd()
            try:
                os.chdir(tmp)
                aggregate([make_record(0.2), make_record(0.4), make_record(0.6)])
            finally:
                os.chdir(old_cwd)
            self.assertEqual(set(Path(tmp).iterdir()), before)


if __name__ == "__main__":
    unittest.main()
