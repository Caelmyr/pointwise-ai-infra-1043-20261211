import json
import os
import subprocess
import sys

from gramlift.desk.service import Desk
from gramlift.files import digest
from gramlift.server import route
from gramlift.recovery.bounds import scaled_upper
from gramlift.recovery.engine import decide

from support import FIXTURE, DeskCase, case


class TestCombinedEnergyDiagnostic(DeskCase):
    def test_three_equal_diagonal_groups_get_different_verdicts(self):
        groups = {row["group"]: row for row in self.desk.preview("replay-13")["groups"]}
        aux, core, head = groups["aux"], groups["core"], groups["head"]

        # The old diagonal-only view cannot tell these groups apart.
        self.assertEqual({row["diagonal"] for row in (aux, core, head)}, {32})

        # aux only has a stale-capture witness: no in-scope pair, bounded evidence.
        self.assertIsNone(aux["combined_energy"])
        self.assertEqual((aux["lower_bound"], aux["upper_bound"]), (0, 64))
        self.assertEqual(aux["status"], "inconclusive")
        self.assertEqual((aux["observed_pairs"], aux["missing_pairs"], aux["stale_pairs"]), (0, 1, 1))

        # core microbatches oppose each other: 16 + 16 + 2*(-8) = 16, within 49.
        self.assertEqual(core["combined_energy"], 16)
        self.assertEqual(core["status"], "within")
        self.assertTrue(core["evidence_complete"])

        # head microbatches align: 16 + 16 + 2*(16) = 64, above 49.
        self.assertEqual(head["combined_energy"], 64)
        self.assertEqual(head["status"], "above")

    def test_reordered_split_and_duplicate_evidence_keep_one_diagnostic(self):
        baseline = self.desk.preview("replay-13")
        rows = [row[:] for row in case()["witnesses"]]
        for row in rows:
            row[4], row[5] = row[5], row[4]
        # Re-import in batches, in reverse, including exact duplicates.
        for row in reversed(rows):
            self.desk.ingest("replay-13", [row, row[:]])
        self.assertEqual(self.desk.preview("replay-13"), baseline)

        # A late valid witness for the missing aux pair turns inconclusive into exact.
        self.desk.ingest("replay-13", [
            ["replay-13", "lift-12", "aux", "a-current", "m1", "m0", -16],
        ])
        aux = next(row for row in self.desk.preview("replay-13")["groups"] if row["group"] == "aux")
        self.assertEqual(aux["combined_energy"], 0)
        self.assertEqual(aux["status"], "within")
        self.assertEqual(aux["missing_pairs"], 0)
        self.assertEqual(aux["stale_pairs"], 1)

    def test_only_same_replay_checkpoint_and_capture_evidence_counts(self):
        # Wrong checkpoint and wrong capture rows are kept in history but never
        # contribute to the combined norm.
        foreign = [
            ["replay-13", "lift-11", "core", "c-current", "m0", "m1", 16],
            ["replay-13", "lift-12", "core", "c-other", "m0", "m1", 16],
        ]
        self.desk.ingest("replay-13", foreign)
        core = next(row for row in self.desk.preview("replay-13")["groups"] if row["group"] == "core")
        self.assertEqual(core["combined_energy"], 16)
        self.assertEqual(core["observed_pairs"], 1)

    def test_missing_pair_uses_integer_cauchy_schwarz_safe_bound(self):
        raw = case()["replay"]
        raw.update(name="partial", limit=64)
        raw["groups"] = [dict(raw["groups"][1], microbatches={"m0": 16, "m1": 9})]
        self.desk.stage(raw)
        row, = self.desk.preview("partial")["groups"]
        self.assertIsNone(row["combined_energy"])
        # |dot| <= ceil(sqrt(16*9)) = 12, so E in [25-24, 25+24].
        self.assertEqual(row["upper_bound"], 49)
        self.assertEqual(row["lower_bound"], 1)
        self.assertEqual(row["status"], "within")  # provably within, bound equals nothing here

        raw2 = case()["replay"]
        raw2.update(name="partial2", limit=0)
        raw2["groups"] = [dict(raw2["groups"][1], microbatches={"m0": 16, "m1": 9})]
        self.desk.stage(raw2)
        row2, = self.desk.preview("partial2")["groups"]
        self.assertEqual(row2["status"], "above")  # lower bound 1 > limit 0

    def test_three_microbatch_energy_uses_every_observed_edge(self):
        manifest = case()["replay"]
        manifest["name"] = "three"
        manifest["groups"][1]["microbatches"]["m2"] = 9
        self.desk.stage(manifest)
        self.desk.ingest("three", [
            ["three", "lift-12", "core", "c-current", "m0", "m1", -8],
            ["three", "lift-12", "core", "c-current", "m2", "m0", 0],
        ])
        row, = (row for row in self.desk.preview("three")["groups"] if row["group"] == "core")
        # Missing edge (m1,m2): bound ceil(sqrt(16*9)) = 12.
        self.assertEqual(row["missing_pairs"], 1)
        self.assertEqual(row["upper_bound"], (16 + 16 + 9 - 16) + 24)
        self.assertEqual(row["lower_bound"], (16 + 16 + 9 - 16) - 24)
        self.assertIsNone(row["combined_energy"])

    def test_limit_equality_counts_as_within(self):
        raw = case()["replay"]
        raw.update(name="boundary", limit=16)
        raw["groups"] = [dict(raw["groups"][1], microbatches={"one": 16})]
        self.desk.stage(raw)
        self.assertEqual(self.desk.preview("boundary")["groups"][0]["status"], "within")

    def test_scaled_upper_bound_is_integer_and_safe(self):
        report = self.desk.diagnostic("replay-13")
        aux = next(row for row in report.groups if row.group == "aux")
        # ceil(64 / 4) = 16 must stay an integer safe upper bound.
        self.assertEqual(scaled_upper(aux, 2), 16)
        self.assertEqual(scaled_upper(aux, 4), 4)


class TestRecoveryDecision(DeskCase):
    def test_default_recovery_picks_common_half_factor_for_all_groups(self):
        result = self.desk.recover("replay-13", "auto-13")
        decision = result["decision"]
        self.assertEqual(decision["divisor"], 2)
        self.assertEqual(decision["groups"], ["aux", "core", "head"])
        handoff = result["handoff"]
        self.assertEqual(handoff["checkpoint"], "lift-12")
        self.assertEqual(handoff["step"], 13)
        self.assertEqual(handoff["divisor"], 2)
        self.assertEqual(handoff["delta"], {"aux": 4, "core": -1, "head": -4})
        # Exactly one write, and the read-back weights use integer updates only.
        state = result["weights_written"]
        self.assertEqual(state["writes"], 1)
        self.assertEqual(state["weights"], {"aux": 124, "core": 39, "head": 76})

        # aux rode in on a safe *scaled* bound even though its full energy was unknown.
        aux = next(row for row in decision["verdicts"] if row["group"] == "aux")
        self.assertIsNone(aux["exact_scaled_energy"])
        self.assertEqual(aux["scaled_upper_bound"], 16)
        self.assertTrue(aux["safe"])

    def test_decision_documents_every_factor_and_rejection_reason(self):
        manifest = self.desk.schedule.replay("replay-13")
        decision = decide(manifest, self.desk.diagnostic("replay-13").groups).record()
        by_divisor = {option["divisor"]: option for option in decision["options"]}
        self.assertEqual(by_divisor[1]["groups"], ["core"])
        rejected = {row["group"]: row["reason"] for row in by_divisor[1]["rejected"]}
        self.assertIn("cannot prove safety", rejected["aux"])
        self.assertIn("exceeds limit", rejected["head"])
        # At factor 4, core is energy-safe but cannot keep integer representation.
        blocked = next(row for row in by_divisor[4]["rejected"] if row["group"] == "core")
        self.assertFalse(blocked["representable"])
        self.assertTrue(blocked["safe"])

    def test_tie_prefers_smallest_divisor_to_keep_magnitude(self):
        # Genuine tie: two fully-evidenced groups that are safe at every factor;
        # coverage is equal, so the smallest divisor must win to keep magnitude.
        raw = case()
        replay = raw["replay"]
        replay["name"] = "tie"
        replay["groups"] = [replay["groups"][1]]  # core only, exact energy 16 <= 49
        self.desk.stage(replay)
        self.desk.ingest("tie", [["tie", "lift-12", "core", "c-current", "m0", "m1", -8]])
        decision = self.desk.recover("tie", "tie-1")["decision"]
        self.assertEqual(
            [option["divisor"] for option in decision["options"] if option["groups"]],
            [1, 2],
        )
        self.assertEqual(decision["divisor"], 1)
        self.assertEqual(decision["groups"], ["core"])

    def test_omitted_group_cannot_be_added_after_the_step_completed(self):
        result = self.desk.recover("replay-13", "first")
        self.assertEqual(result["outcome"]["receipt"]["groups"], ["aux", "core", "head"])
        follow_up = self.desk.plan("replay-13", ["core"], 1, "second")
        with self.assertRaisesRegex(ValueError, "already completed"):
            self.desk.apply(follow_up)
        self.assertEqual(self.desk.state()["writes"], 1)

    def test_no_provable_option_refuses_to_write(self):
        raw = case()["replay"]
        raw.update(name="hopeless", factors=[1])
        self.desk.stage(raw)
        before = self.desk.state()
        with self.assertRaisesRegex(ValueError, "provably safe"):
            self.desk.recover("hopeless", "none")
        self.assertEqual(self.desk.state(), before)

    def test_recovery_recomputes_from_current_evidence_after_late_witness(self):
        # Without the aux witness, factor 1 only covers core.
        first = self.desk.recover("replay-13", "run-a")
        self.assertEqual(first["decision"]["divisor"], 2)
        # Completing the evidence cannot reopen the already committed step.
        self.desk.ingest("replay-13", [
            ["replay-13", "lift-12", "aux", "a-current", "m0", "m1", -16],
        ])
        with self.assertRaisesRegex(ValueError, "already completed"):
            self.desk.recover("replay-13", "run-b")


class TestWorkerCommitBoundary(DeskCase):
    def _core_packet(self, delivery="leg-core"):
        return self.desk.plan("replay-13", ["core"], 1, delivery)

    def test_resend_after_restart_returns_original_receipt_without_rewrite(self):
        packet = self._core_packet()
        first = self.desk.apply(packet)
        self.assertFalse(first["deduped"])
        self.assertEqual(first["receipt"]["sequence"], 1)

        reopened = Desk(self.root)
        resent = reopened.apply(packet)
        self.assertTrue(resent["deduped"])
        self.assertEqual(resent["receipt"], first["receipt"])
        self.assertEqual(resent["receipt"]["digest"], digest(packet))
        state = Desk(self.root).state()
        self.assertEqual(state["writes"], 1)
        self.assertEqual(state["weights"]["core"], 38)

    def test_same_identity_with_different_content_is_rejected(self):
        packet = self._core_packet()
        self.desk.apply(packet)
        tampered = dict(packet, divisor=2, delta={"core": -1})
        with self.assertRaisesRegex(ValueError, "different content"):
            self.desk.apply(tampered)
        self.assertEqual(self.desk.state()["writes"], 1)
        self.assertEqual(self.desk.state()["weights"]["core"], 38)

    def test_new_identity_cannot_write_a_completed_step(self):
        self.desk.apply(self._core_packet("first"))
        other = self.desk.plan("replay-13", ["head"], 1, "second")
        with self.assertRaisesRegex(ValueError, "already completed"):
            self.desk.apply(other)
        self.assertEqual(self.desk.state()["writes"], 1)

    def test_concurrent_resends_serialize_to_one_write(self):
        from concurrent.futures import ThreadPoolExecutor

        packet = self._core_packet("race")
        with ThreadPoolExecutor(max_workers=8) as jobs:
            outcomes = list(jobs.map(lambda _: Desk(self.root).apply(packet), range(8)))
        self.assertEqual(sum(not row["deduped"] for row in outcomes), 1)
        self.assertEqual(Desk(self.root).state()["writes"], 1)

    def test_http_and_cli_share_the_idempotency_rule(self):
        packet = self._core_packet("http-leg")
        code, first = route(self.root, "POST", "/apply", {"handoff": packet})
        self.assertEqual(code, 200)
        self.assertFalse(first["deduped"])
        code, again = route(self.root, "POST", "/apply", {"handoff": packet})
        self.assertEqual(code, 200)
        self.assertTrue(again["deduped"])
        self.assertEqual(again["receipt"], first["receipt"])
        tampered = dict(packet, delta={"core": -1}, divisor=1)
        self.assertEqual(route(self.root, "POST", "/apply", {"handoff": tampered})[0], 400)
        self.assertEqual(route(self.root, "GET", "/state", {})[1]["writes"], 1)

    def test_http_recover_runs_the_same_default_decision(self):
        code, response = route(self.root, "POST", "/recover",
                               {"replay": "replay-13", "delivery": "http-auto"})
        self.assertEqual(code, 200)
        self.assertEqual(response["decision"]["divisor"], 2)
        self.assertEqual(response["weights_written"]["writes"], 1)
        # Re-driving the same delivery through HTTP is idempotent.
        packet = response["handoff"]
        code, again = route(self.root, "POST", "/apply", {"handoff": packet})
        self.assertTrue(again["deduped"])
        self.assertEqual(route(self.root, "GET", "/state", {})[1]["writes"], 1)

    def test_cli_core_full_factor_replay_survives_lost_receipt(self):
        working = FIXTURE.parent.parent
        env = dict(os.environ, PYTHONPATH=str(working / "src"))
        packet = self._core_packet("cli-leg")
        packet_path = self.root / "handoff.json"
        packet_path.write_text(json.dumps(packet))

        def run(*extra):
            command = [sys.executable, "-B", "-m", "gramlift", "--root", str(self.root), *extra]
            return subprocess.run(command, capture_output=True, text=True, cwd=working,
                                  env=env, check=True)

        first = json.loads(run("apply", str(packet_path)).stdout)
        self.assertFalse(first["deduped"])
        # Simulate the caller never receiving the receipt: restart and resend.
        resent = json.loads(run("apply", str(packet_path)).stdout)
        self.assertTrue(resent["deduped"])
        self.assertEqual(resent["receipt"]["sequence"], first["receipt"]["sequence"])
        state = json.loads(run("state").stdout)
        self.assertEqual(state["writes"], 1)
        self.assertEqual(state["weights"]["core"], 38)
        record = json.loads(run("delivery", "cli-leg").stdout)
        self.assertEqual(record["observed_writes"], 1)

    def test_cli_recover_command_writes_and_reads_back_weights(self):
        working = FIXTURE.parent.parent
        env = dict(os.environ, PYTHONPATH=str(working / "src"))
        command = [sys.executable, "-B", "-m", "gramlift", "--root", str(self.root),
                   "recover", "replay-13", "--delivery", "cli-auto"]
        result = subprocess.run(command, capture_output=True, text=True, cwd=working,
                                env=env, check=True)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["decision"]["divisor"], 2)
        self.assertEqual(payload["weights_written"]["weights"],
                         {"aux": 124, "core": 39, "head": 76})
        self.assertEqual(payload["outcome"]["receipt"]["groups"], ["aux", "core", "head"])
