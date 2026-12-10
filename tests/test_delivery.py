from support import DeskCase, case


class TestDelivery(DeskCase):
    def test_delta_audit_checks_exact_written_values(self):
        self.desk.apply(self.core_plan())
        report = self.desk.audit("replay-13")
        self.assertEqual(report["attempts"], 1)
        self.assertEqual(report["repeated_delivery_ids"], {})
        item, = self.desk.delivery("sample-13")["events"]
        self.assertEqual(item["before"], {"core": 40})
        self.assertEqual(item["after"], {"core": 38})
        self.assertEqual(item["handoff"]["delta"], {"core": -2})

    def test_ledger_verification_detects_invalid_delta(self):
        self.desk.apply(self.core_plan())
        raw = self.desk.optimizer.events()
        raw[0]["after"]["core"] = 39
        raw[0]["sequence"] = 3
        report = self.desk.deliveries.verify(raw)
        self.assertEqual(report["wrong_delta"], {3: ("core",)})
        self.assertEqual(report["out_of_order"], [3])
        self.assertEqual(report["events"], 1)

    def test_independent_reconstruction_detects_snapshot_difference(self):
        self.desk.apply(self.core_plan())
        line = self.desk.optimizer.lineage()
        modified = dict(line["current_weights"], core=37)
        report = self.desk.deliveries.reconcile(line["initial_weights"], modified, line["events"])
        self.assertFalse(report["weights_ok"])
        self.assertEqual(report["mismatches"], {"core": {"stored": 37, "replayed": 38}})
        self.assertEqual(report["errors"], [])
        self.assertTrue(self.desk.reconcile()["weights_ok"])

    def test_query_and_timeline_cover_consecutive_steps(self):
        self.desk.apply(self.core_plan())
        future = case()["replay"]
        future.update(name="next", step=14)
        self.desk.stage(future)
        self.desk.apply(self.desk.plan("next", ["head"], 1, "next-14"))
        first = self.desk.timeline(0, 1)
        self.assertEqual(first["next"], 1)
        self.assertEqual(first["events"][0]["delivery"], "sample-13")
        tail = self.desk.timeline(first["next"], 1)
        self.assertIsNone(tail["next"])
        self.assertEqual([row["step"] for row in self.desk.starts()["first_writes"]], [13, 14])

    def test_empty_log_and_missing_delivery_differ(self):
        self.assertEqual(self.desk.audit()["attempts"], 0)
        self.assertEqual(self.desk.timeline(0, 50)["events"], [])
        self.assertEqual(self.desk.starts()["first_writes"], [])
        with self.assertRaisesRegex(LookupError, "delivery is absent"):
            self.desk.delivery("never-fired")
        with self.assertRaises(ValueError):
            self.desk.timeline(0, 0)

    def test_checkpoints_stay_in_readback_payload(self):
        self.desk.apply(self.core_plan())
        actual = self.desk.delivery("sample-13")["events"][0]["handoff"]
        self.assertEqual(actual["checkpoint"], "lift-12")
        self.assertEqual(actual["step"], 13)
        self.assertEqual(actual["divisor"], 1)
        self.assertEqual(actual["groups"], ["core"])
        self.assertEqual(self.desk.verify()["discontinuities"], [])

    def test_audit_identifies_reported_starting_weight_discontinuity(self):
        self.desk.apply(self.core_plan())
        follow = case()["replay"]
        follow.update(name="next-step", step=14)
        self.desk.stage(follow)
        packet = self.desk.plan("next-step", ["core"], 1, "other-step")
        self.desk.apply(packet)
        events = self.desk.optimizer.events()
        events[1]["before"]["core"] = 39
        verification = self.desk.deliveries.verify(events)
        self.assertEqual(verification["discontinuities"], [
            {"sequence": 2, "group": "core", "expected": 38, "observed": 39},
        ])
        self.assertEqual(verification["wrong_delta"], {2: ("core",)})

    def test_receipt_summary_digest_matches_original_handoff(self):
        from gramlift.files import digest

        packet = self.core_plan()
        result = self.desk.apply(packet)
        replayed = self.desk.audit()["groups"]["replay-13"][0]
        self.assertEqual(result["receipt"], replayed)
        self.assertEqual(replayed["digest"], digest(packet))
        self.assertEqual(replayed["delivery"], packet["delivery"])
