from gramlift.desk.service import Desk
from gramlift.files import read, replace
from gramlift.schedule.contracts import MAX_MAGNITUDE

from support import DeskCase, case


class TestOptimizer(DeskCase):
    def test_group_update_survives_restart(self):
        result = self.desk.apply(self.core_plan())
        self.assertEqual(result["current"]["weights"], {"aux": 120, "core": 38, "head": 80})
        self.assertEqual(result["receipt"]["groups"], ["core"])
        self.assertEqual(result["receipt"]["step"], 13)
        actual = Desk(self.root).state()
        self.assertEqual(actual["weights"], result["current"]["weights"])
        self.assertEqual(actual["writes"], 1)
        self.assertEqual(actual["step"], 13)

    def test_initialize_rejects_different_weight_origin(self):
        checkpoint = case()["checkpoint"]
        checkpoint["weights"]["core"] += 1
        with self.assertRaisesRegex(ValueError, "already initialized"):
            self.desk.optimizer.initialize(checkpoint)
        self.assertEqual(self.desk.state()["weights"]["core"], 40)
        self.assertEqual(self.desk.state()["writes"], 0)

    def test_wrong_checkpoint_fails_before_any_group_writes(self):
        replay = case()["replay"]
        replay.update(name="other", checkpoint="other-checkpoint")
        self.desk.stage(replay)
        plan = self.desk.plan("other", ["core", "head"], 1, "other")
        before = self.desk.state()
        with self.assertRaisesRegex(ValueError, "different checkpoint"):
            self.desk.apply(plan)
        self.assertEqual(self.desk.state(), before)

    def test_gap_in_steps_is_rejected(self):
        replay = case()["replay"]
        replay.update(name="future", step=14)
        self.desk.stage(replay)
        before = self.desk.state()
        plan = self.desk.plan("future", ["head"], 1, "later")
        with self.assertRaisesRegex(ValueError, "outside the current"):
            self.desk.apply(plan)
        self.assertEqual(self.desk.state(), before)

    def test_simulation_does_not_commit(self):
        view = self.desk.simulate(self.core_plan())
        self.assertEqual(view["before"]["step"], 12)
        self.assertEqual(view["after"]["step"], 13)
        self.assertEqual(view["group_changes"], {"core": {"from": 40, "to": 38}})
        self.assertEqual(self.desk.state()["writes"], 0)
        self.assertEqual(self.desk.audit()["attempts"], 0)

    def test_integer_range_failure_keeps_every_group_unchanged(self):
        origin = case()
        origin["checkpoint"]["weights"]["aux"] = MAX_MAGNITUDE
        desk = Desk(self.root / "large")
        desk.bundle(origin)
        packet = desk.plan("replay-13", ["aux", "core"], 1, "overflow")
        with self.assertRaisesRegex(ValueError, "updated weight"):
            desk.apply(packet)
        self.assertEqual(desk.state()["writes"], 0)
        self.assertEqual(desk.state()["weights"], origin["checkpoint"]["weights"])
        self.assertEqual(desk.state()["step"], 12)

    def test_weight_file_detects_unexpected_mutation(self):
        path = self.root / "training.json"
        payload = read(path)
        payload["state"]["current"]["weights"]["core"] = 37
        replace(path, payload)
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.desk.state()
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.desk.apply(self.core_plan())

    def test_replace_failure_preserves_old_checkpoint_and_staged_input(self):
        from unittest.mock import patch

        packet = self.core_plan()
        with patch("gramlift.files.os.replace", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.desk.apply(packet)
        self.assertEqual(list(self.root.glob(".stage-*")), [])
        self.assertEqual(self.desk.state()["weights"]["core"], 40)
        self.assertEqual(self.desk.state()["writes"], 0)
        applied = self.desk.apply(packet)
        self.assertEqual(applied["current"]["weights"]["core"], 38)
        self.assertEqual(applied["receipt"]["sequence"], 1)

    def test_training_state_readback_distinguishes_original_and_current(self):
        self.desk.apply(self.core_plan())
        report = self.desk.diff("core")
        self.assertEqual(report["groups"], {"core": {"initial": 40, "current": 38, "delta": -2}})
        self.assertEqual(report["applied_writes"], 1)
        lineage = Desk(self.root).optimizer.lineage()
        self.assertEqual(lineage["first_step"], 12)
        self.assertEqual(lineage["current_step"], 13)
        self.assertEqual(lineage["initial_weights"]["core"], 40)
        with self.assertRaisesRegex(LookupError, "absent"):
            self.desk.diff("unknown")
