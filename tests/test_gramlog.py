from gramlift.desk.service import Desk
from support import DeskCase, case


class TestGramLog(DeskCase):
    def test_pair_order_and_row_permutation_preserve_identity(self):
        rows = case()["witnesses"]
        rows[0][4:6] = reversed(rows[0][4:6])
        baseline = self.desk.witnesses("replay-13")
        result = self.desk.ingest("replay-13", list(reversed(rows)))
        self.assertEqual(result, {"added": 0, "repeated": 3, "stored": 3})
        self.assertEqual(self.desk.witnesses("replay-13"), baseline)

    def test_conflict_rolls_back_preceding_new_witness(self):
        stale = ["replay-13", "lift-12", "aux", "old-extra", "m0", "m1", 6]
        conflict = ["replay-13", "lift-12", "head", "h-current", "m0", "m1", 12]
        with self.assertRaisesRegex(ValueError, "conflicting witness"):
            self.desk.ingest("replay-13", [stale, conflict])
        self.assertEqual(self.desk.witnesses("replay-13")["count"], 3)
        self.assertEqual(self.desk.ingest("replay-13", [stale])["added"], 1)

    def test_stale_capture_is_not_coverage(self):
        report = self.desk.coverage("replay-13")["groups"]
        self.assertEqual(report["aux"], {"observed": 0, "expected": 1, "stale": 1, "missing": [("m0", "m1")]})
        self.assertEqual(report["core"]["observed"], 1)
        versions = self.desk.capture_versions("replay-13")["groups"]
        self.assertEqual(versions["aux"], [{"checkpoint": "lift-12", "capture": "a-old", "rows": 1, "current": False}])
        self.assertEqual(self.desk.capture_gaps("replay-13", "aux")["capture"], "a-current")

    def test_invalid_dot_rejected_using_exact_norm_product(self):
        for dot in (-17, 17, True):
            row = ["replay-13", "lift-12", "aux", "a-current", "m0", "m1", dot]
            with self.subTest(dot=dot), self.assertRaises(ValueError):
                self.desk.ingest("replay-13", [row])
        self.assertEqual(self.desk.witnesses("replay-13")["count"], 3)

    def test_coordinates_require_distinct_existing_microbatches(self):
        for right in ("m0", "missing"):
            bad = ["replay-13", "lift-12", "aux", "a-current", "m0", right, 6]
            with self.subTest(right=right), self.assertRaises(ValueError):
                self.desk.ingest("replay-13", [bad])
        with self.assertRaisesRegex(ValueError, "scope"):
            self.desk.ingest("replay-13", [["another", "lift-12", "aux", "a-current", "m0", "m1", 6]])

    def test_late_correct_witness_updates_coverage_after_reopen(self):
        fixed = ["replay-13", "lift-12", "aux", "a-current", "m0", "m1", -10]
        self.desk.ingest("replay-13", [fixed])
        after = Desk(self.root).coverage("replay-13")["groups"]["aux"]
        self.assertEqual(after["observed"], 1)
        self.assertEqual(after["stale"], 1)
        self.assertEqual(after["missing"], [])

    def test_split_ingestion_matches_whole_bundle(self):
        raw = case()
        other = Desk(self.root / "other")
        other.stage(raw["replay"])
        for row in reversed(raw["witnesses"]):
            self.assertEqual(other.ingest("replay-13", [row])["added"], 1)
        self.assertEqual(other.witnesses("replay-13"), self.desk.witnesses("replay-13"))

    def test_batch_scope_requires_matching_checkpoint_in_current_coverage(self):
        stale = ["replay-13", "lift-11", "core", "c-current", "m1", "m0", -8]
        added = self.desk.ingest("replay-13", [stale])
        self.assertEqual(added["stored"], 4)
        restored = Desk(self.root)
        coverage = restored.coverage("replay-13")["groups"]["core"]
        self.assertEqual(coverage["observed"], 1)
        self.assertEqual(coverage["stale"], 1)
        logs = restored.witnesses("replay-13", "core")["witnesses"]
        self.assertEqual([row[1] for row in logs], ["lift-11", "lift-12"])

    def test_three_microbatches_report_all_missing_edges(self):
        manifest = case()["replay"]
        manifest["name"] = "three"
        manifest["groups"][1]["microbatches"]["m2"] = 9
        self.desk.stage(manifest)
        self.desk.ingest("three", [["three", "lift-12", "core", "c-current", "m0", "m2", 12]])
        group = self.desk.coverage("three")["groups"]["core"]
        self.assertEqual(group["observed"], 1)
        self.assertEqual(group["expected"], 3)
        self.assertEqual(group["missing"], [("m0", "m1"), ("m1", "m2")])
        self.assertEqual(self.desk.intake_summary("three")["coverage"]["missing_pairs"], 4)
