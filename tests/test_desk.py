from argparse import Namespace
import json
import os
import subprocess
import sys

from gramlift.__main__ import benchmark, demo, execute, fault_replay
from gramlift.server import route
from support import FIXTURE, DeskCase, case


class TestDesk(DeskCase):
    def test_dry_demo_normal_write_and_restart(self):
        run = demo()
        self.assertEqual(run["loaded"]["checkpoint"]["step"], 12)
        self.assertEqual(run["after_reopen"]["step"], 13)
        self.assertEqual(run["after_reopen"]["weights"]["core"], 38)
        self.assertEqual(run["after_reopen"]["writes"], 1)
        self.assertEqual(run["history"]["attempts"], 1)

    def test_second_valid_load_preserves_training_progress(self):
        self.desk.apply(self.core_plan())
        again = self.desk.load(FIXTURE)
        self.assertFalse(again["stage"]["staged"])
        self.assertFalse(again["checkpoint"]["initialized"])
        self.assertEqual(again["checkpoint"]["weights"]["core"], 38)
        self.assertEqual(again["witnesses"], {"added": 0, "repeated": 3, "stored": 3})

    def test_inconsistent_bundle_rejected_before_persistence(self):
        bad = case()
        bad["replay"]["step"] = 14
        with self.assertRaisesRegex(ValueError, "not the next step"):
            self.desk.bundle(bad)
        self.assertEqual(len(self.desk.schedule.inventory()), 1)
        self.assertEqual(self.desk.state()["writes"], 0)
        self.assertEqual(self.desk.state()["step"], 12)

    def test_invalid_evidence_preflight_does_not_stage_blank_replay(self):
        bad = case()
        bad["replay"]["name"] = "wrong"
        bad["witnesses"][0][0] = "different"
        with self.assertRaisesRegex(ValueError, "out of replay scope"):
            self.desk.bundle(bad)
        self.assertEqual(len(self.desk.schedule.inventory()), 1)
        self.assertEqual(self.desk.witnesses("replay-13")["count"], 3)

    def test_another_process_can_read_completed_write(self):
        self.desk.apply(self.core_plan())
        working = FIXTURE.parent.parent
        command = [sys.executable, "-B", "-m", "gramlift", "--root", str(self.root), "state"]
        result = subprocess.run(command, capture_output=True, text=True, cwd=working, check=True,
                                env=dict(os.environ, PYTHONPATH=str(working / "src")))
        state = json.loads(result.stdout)
        self.assertEqual(state["weights"]["core"], 38)
        self.assertEqual(state["step"], 13)
        self.assertEqual(state["writes"], 1)

    def test_http_discoverability_and_public_plan(self):
        self.assertEqual(route(self.root, "GET", "/healthz", {}), (200, {"ok": True}))
        self.assertIn("/apply", route(self.root, "GET", "/routes", {})[1]["POST"])
        data = {"replay": "replay-13", "groups": ["core"], "divisor": 1, "delivery": "http"}
        code, plan = route(self.root, "POST", "/plan", data)
        self.assertEqual(code, 200)
        self.assertEqual(plan["delta"], {"core": -2})
        self.assertEqual(route(self.root, "POST", "/apply", {"handoff": plan})[1]["current"]["weights"]["core"], 38)

    def test_invalid_http_requests_have_structured_errors(self):
        self.assertEqual(route(self.root, "HEAD", "/healthz", {})[0], 404)
        self.assertEqual(route(self.root, "POST", "/preview", [])[0], 400)
        self.assertEqual(route(self.root, "POST", "/preview", {})[0], 400)
        self.assertEqual(route(self.root, "POST", "/preview", {"replay": "unknown"})[0], 404)
        status, response = route(self.root, "POST", "/plan", {"replay": "replay-13", "groups": ["core"],
                                                               "divisor": 0, "delivery": "bad"})
        self.assertEqual(status, 400)
        self.assertIn("divisor", response["error"])

    def test_cli_and_direct_inspections_return_same_snapshot(self):
        inspected = execute(Namespace(root=self.root, action="coverage", replay="replay-13"))
        self.assertEqual(inspected, self.desk.coverage("replay-13"))
        state = execute(Namespace(root=self.root, action="state"))
        self.assertEqual(state, self.desk.state())
        self.assertEqual(state["step"], 12)
        self.assertEqual(inspected["groups"]["aux"]["stale"], 1)

    def test_bench_measures_real_path_and_fault_replay(self):
        bench = benchmark(3)
        self.assertEqual(bench["runs"], 3)
        self.assertGreater(bench["throughput_per_second"], 0)
        self.assertGreater(bench["peak_bytes"], 0)
        self.assertEqual(fault_replay(4, 66), {"ok": True, "trials": 4, "seed": 66})

    def test_concurrent_capture_ingestion_does_not_drop_either_record(self):
        from concurrent.futures import ThreadPoolExecutor

        inputs = [
            ["replay-13", "lift-12", "aux", capture, "m0", "m1", 10]
            for capture in ("a-current", "a-previous")
        ]
        with ThreadPoolExecutor(max_workers=2) as jobs:
            answers = list(jobs.map(lambda row: self.desk.ingest("replay-13", [row]), inputs))
        self.assertEqual([row["added"] for row in answers], [1, 1])
        self.assertEqual(self.desk.witnesses("replay-13")["count"], 5)
        self.assertEqual(self.desk.coverage("replay-13")["groups"]["aux"]["observed"], 1)
        self.assertEqual(self.desk.coverage("replay-13")["groups"]["aux"]["stale"], 2)

    def test_reconciliation_http_matches_independent_snapshot_read(self):
        self.desk.apply(self.core_plan())
        code, response = route(self.root, "GET", "/reconcile", {})
        self.assertEqual(code, 200)
        self.assertEqual(response["writes"], 1)
        self.assertTrue(response["weights_ok"])
        self.assertEqual(response["mismatches"], {})
        self.assertEqual(route(self.root, "GET", "/verify", {})[1]["wrong_delta"], {})
        self.assertEqual(self.desk.state()["weights"]["core"], 38)
