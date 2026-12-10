from gramlift.files import read, replace
from support import DeskCase, case


class TestSchedule(DeskCase):
    def test_manifest_digest_ignores_group_and_factor_reorder(self):
        manifest = case()["replay"]
        manifest["groups"].reverse()
        manifest["factors"].reverse()
        repeated = self.desk.stage(manifest)
        self.assertFalse(repeated["staged"])
        self.assertEqual(repeated["digest"], self.boot["stage"]["digest"])

    def test_same_identity_cannot_change_a_capture(self):
        manifest = case()["replay"]
        manifest["groups"][1]["capture"] = "another-collect"
        with self.assertRaisesRegex(ValueError, "different manifest"):
            self.desk.stage(manifest)
        saved = self.desk.schedule.replay("replay-13")
        self.assertEqual(saved.groups["core"].capture, "c-current")

    def test_validation_preserves_large_integer_and_labels(self):
        manifest = case()["replay"]
        manifest["name"] = "replay-wide"
        manifest["groups"][0]["microbatches"] = {"00": 2**90, "01": 1}
        self.desk.stage(manifest)
        restored = self.desk.schedule.replay("replay-wide")
        self.assertEqual(restored.groups["aux"].microbatches, {"00": 2**90, "01": 1})
        manifest["groups"][0]["microbatches"]["00"] = True
        with self.assertRaisesRegex(ValueError, "energy"):
            self.desk.stage(manifest)

    def test_duplicate_group_and_zero_divisor_are_rejected(self):
        manifest = case()["replay"]
        manifest["groups"].append(manifest["groups"][0])
        with self.assertRaisesRegex(ValueError, "duplicate replay group"):
            self.desk.stage(manifest)
        manifest["groups"].pop()
        manifest["factors"] = [0]
        with self.assertRaisesRegex(ValueError, "divisor"):
            self.desk.stage(manifest)

    def test_inventory_and_timeline_follow_step_order(self):
        manifest = case()["replay"]
        manifest.update(name="after", step=14)
        manifest["groups"] = manifest["groups"][:2]
        self.desk.stage(manifest)
        self.assertEqual(self.desk.compare("replay-13", "after")["removed"], ["head"])
        timeline = self.desk.group_timeline("core")["occurrences"]
        self.assertEqual([item["step"] for item in timeline], [13, 14])
        self.assertEqual([row["replay"] for row in self.desk.checkpoint_replays("lift-12")["replays"]],
                         ["replay-13", "after"])

    def test_damaged_manifest_is_not_usable(self):
        path = self.root / "replays/replay-13.json"
        contents = read(path)
        contents["manifest"]["limit"] = 20
        replace(path, contents)
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.desk.preview("replay-13")

    def test_empty_or_oversized_batch_lists_are_invalid(self):
        manifest = case()["replay"]
        for moments in ({}, {f"m{index}": 1 for index in range(65)}):
            manifest["groups"][0]["microbatches"] = moments
            with self.subTest(length=len(moments)), self.assertRaisesRegex(ValueError, "1 to 64"):
                self.desk.stage(manifest)
        restored = self.desk.schedule.replay("replay-13")
        self.assertEqual(restored.groups["aux"].microbatches, {"m0": 16, "m1": 16})
        with self.assertRaisesRegex(ValueError, "invalid replay"):
            self.desk.schedule.replay("../escape")
