from support import DeskCase, case


class TestScalePlan(DeskCase):
    def test_common_half_factor_has_exact_integer_deltas(self):
        plan = self.desk.plan("replay-13", ["head", "aux", "core"], 2, "half")
        self.assertEqual(plan["groups"], ["aux", "core", "head"])
        self.assertEqual(plan["divisor"], 2)
        self.assertEqual(plan["checkpoint"], "lift-12")
        self.assertEqual(plan["step"], 13)
        self.assertEqual(plan["delta"], {"aux": 4, "core": -1, "head": -4})
        self.assertEqual(self.desk.state()["writes"], 0)

    def test_factor_report_respects_fixed_point_resolution(self):
        report = self.desk.scale_matrix("replay-13")
        by_divisor = {row["divisor"]: row for row in report["divisors"]}
        self.assertEqual(by_divisor[4]["non_integral"], ["core"])
        self.assertEqual(by_divisor[4]["exact"], ["aux", "head"])
        self.assertEqual(by_divisor[2]["non_integral"], [])
        self.assertEqual(self.desk.possible_divisors("replay-13", ["core", "head"])["representable"], [1, 2])

    def test_unsupported_or_fractional_handoff_rejected(self):
        checks = ((3, "unsupported"), (4, "exact units"))
        for divisor, error in checks:
            with self.subTest(divisor=divisor), self.assertRaisesRegex(ValueError, error):
                self.desk.plan("replay-13", ["core"], divisor, "invalid")
        self.assertEqual(self.desk.state()["step"], 12)
        self.assertEqual(self.desk.state()["writes"], 0)

    def test_shape_and_manifest_are_both_verified(self):
        plan = self.core_plan()
        with self.assertRaisesRegex(ValueError, "delta writers"):
            self.desk.apply(dict(plan, delta={"head": -2}))
        with self.assertRaisesRegex(ValueError, "changes the staged update"):
            self.desk.apply(dict(plan, delta={"core": -3}))
        with self.assertRaisesRegex(ValueError, "disagrees with replay scope"):
            self.desk.apply(dict(plan, step=17))
        self.assertEqual(self.desk.state()["weights"], case()["checkpoint"]["weights"])

    def test_preview_projection_is_read_only(self):
        plan = self.core_plan()
        report = self.desk.project(plan)
        self.assertEqual(report["projected"], {"core": {"before": 40, "delta": -2, "after": 38}})
        self.assertEqual(report["delivery"], plan["delivery"])
        snapshot = self.desk.state()
        self.assertEqual(snapshot["step"], 12)
        self.assertEqual(snapshot["weights"]["core"], 40)

    def test_normalized_plans_compare_actual_deltas(self):
        manifest = self.desk.schedule.replay("replay-13")
        single = self.core_plan("shared")
        broad = self.desk.plan("replay-13", ["head", "aux", "core"], 2, "shared")
        report = self.desk.plans.compare(manifest, single, broad)
        self.assertEqual(report["changes"]["core"], {"before": -2, "after": -1})
        self.assertEqual(report["changes"]["aux"], {"before": None, "after": 4})
        self.assertNotEqual(report["before"], report["after"])
        self.assertEqual(self.desk.plans.history(manifest, [broad, single])["conflicting_deliveries"], ["shared"])

    def test_groups_validate_before_packet_generation(self):
        for groups in ([], ["core", "core"], ["unknown"]):
            with self.subTest(groups=groups), self.assertRaises(ValueError):
                self.desk.plan("replay-13", groups, 1, "invalid-groups")
        self.assertTrue(self.desk.schedule.details("replay-13")["groups"])
        self.assertEqual(self.desk.state()["writes"], 0)

    def test_digest_and_summary_do_not_depend_on_group_order(self):
        replay = self.desk.schedule.replay("replay-13")
        first = self.desk.plan("replay-13", ["head", "aux"], 2, "transport")
        second = dict(first, groups=list(reversed(first["groups"])))
        summary = self.desk.plans.summarize(replay, first)
        expected = self.desk.plans.summarize(replay, second)
        self.assertEqual(summary, expected)
        self.assertEqual(summary["n_groups"], 2)
        self.assertEqual(summary["largest_delta"], 4)
        self.assertEqual(self.desk.plans.history(replay, [first, second])["conflicting_deliveries"], [])
