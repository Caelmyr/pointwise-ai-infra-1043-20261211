from support import DeskCase, case


class TestMeter(DeskCase):
    def test_single_microbatch_energy_includes_boundary(self):
        raw = case()["replay"]
        raw.update(name="single", limit=16)
        raw["groups"] = [dict(raw["groups"][1], microbatches={"one": 16})]
        self.desk.stage(raw)
        group, = self.desk.preview("single")["groups"]
        self.assertEqual(group["energy"], 16)
        self.assertEqual(group["status"], "within")
        self.assertEqual(group["missing_pairs"], 0)

    def test_spotlight_preserves_replay_identity_and_evidence(self):
        view = self.desk.inspect("replay-13", "aux")
        self.assertEqual(view["capture"]["capture"], "a-current")
        self.assertEqual(view["witnesses"][0][3], "a-old")
        self.assertEqual(view["group"]["stale_pairs"], 1)
        with self.assertRaisesRegex(LookupError, "not in replay"):
            self.desk.inspect("replay-13", "unknown")

    def test_curve_changes_at_one_microbatch_boundary(self):
        raw = case()["replay"]
        raw["name"] = "single"
        raw["groups"] = [dict(raw["groups"][1], microbatches={"one": 20})]
        self.desk.stage(raw)
        curve = self.desk.curve("single", [20, 19, 20, 21])["curve"]
        self.assertEqual(curve, [{"limit": 19, "within": 0, "above": 1},
                                 {"limit": 20, "within": 1, "above": 0},
                                 {"limit": 21, "within": 1, "above": 0}])

    def test_known_zero_and_missing_pair_are_reported_separately(self):
        raw = case()["replay"]
        raw["name"] = "zero"
        raw["groups"] = [dict(raw["groups"][1], microbatches={"m0": 0, "m1": 0})]
        self.desk.stage(raw)
        before, = self.desk.preview("zero")["groups"]
        self.assertEqual(before["missing_pairs"], 1)
        self.desk.ingest("zero", [["zero", "lift-12", "core", "c-current", "m0", "m1", 0]])
        after, = self.desk.preview("zero")["groups"]
        self.assertEqual(after["missing_pairs"], 0)
        self.assertEqual(after["energy"], 0)
        self.assertEqual(after["observed_pairs"], 1)

    def test_compare_reports_missing_groups_and_distinct_evidence(self):
        raw = case()["replay"]
        raw["name"] = "after"
        raw["groups"] = raw["groups"][:2]
        self.desk.stage(raw)
        diff = self.desk.compare_energy("replay-13", "after")
        dropped = next(row for row in diff["groups"] if row["group"] == "head")
        self.assertIsNone(dropped["to"])
        self.assertEqual(diff["coverage_before"]["stale_pairs"], 1)
        self.assertEqual(diff["coverage_after"]["observed_pairs"], 0)

    def test_large_positive_energy_does_not_round(self):
        raw = case()["replay"]
        raw.update(name="large", limit=2**90)
        raw["groups"] = [dict(raw["groups"][1], microbatches={"one": 2**90 + 1})]
        self.desk.stage(raw)
        group, = self.desk.preview("large")["groups"]
        self.assertEqual(group["energy"], 2**90 + 1)
        self.assertEqual(group["status"], "above")

    def test_comparison_refuses_to_mix_checkpoint_scopes(self):
        other = case()["replay"]
        other.update(name="different", checkpoint="lift-11")
        self.desk.stage(other)
        with self.assertRaisesRegex(ValueError, "same checkpoint"):
            self.desk.compare_energy("replay-13", "different")
        with self.assertRaisesRegex(ValueError, "energy limits"):
            self.desk.curve("replay-13", [])
        with self.assertRaisesRegex(ValueError, "limit"):
            self.desk.curve("replay-13", [False])
