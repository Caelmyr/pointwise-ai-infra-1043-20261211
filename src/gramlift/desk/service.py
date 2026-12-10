from pathlib import Path

from ..delivery.service import Deliveries
from ..files import work_lock
from ..gramlog.service import GramLog
from ..meter.service import Meter
from ..optimizer.service import Optimizer
from ..recovery.engine import decide
from ..scaleplan.contracts import Handoff
from ..scaleplan.service import Plans
from ..schedule.service import Schedule
from .contracts import RecoveryBundle


class Desk:
    def __init__(self, root: Path):
        self.root = root
        self.schedule = Schedule(root)
        self.log = GramLog(root)
        self.meter = Meter()
        self.plans = Plans()
        self.optimizer = Optimizer(root)
        self.deliveries = Deliveries()

    def bundle(self, raw: dict) -> dict:
        build = RecoveryBundle.parse(raw)
        return self._load(build)

    def load(self, path: Path) -> dict:
        return self._load(RecoveryBundle.from_file(path))

    def _load(self, build: RecoveryBundle) -> dict:
        with work_lock(self.root):
            self.optimizer.check_initial(build.checkpoint)
            self.log.validate(build.replay, build.witnesses)
            manifest = self.schedule.stage(build.replay.record())
            witnesses = self.log.import_rows(build.replay, build.witnesses)
            checkpoint = self.optimizer.initialize(build.checkpoint.record())
            return {
                "stage": manifest,
                "witnesses": witnesses,
                "checkpoint": checkpoint,
            }

    def stage(self, manifest: dict) -> dict:
        with work_lock(self.root):
            return self.schedule.stage(manifest)

    def ingest(self, replay: str, witnesses: list) -> dict:
        with work_lock(self.root):
            return self.log.import_rows(self.schedule.replay(replay), witnesses)

    def preview(self, replay: str) -> dict:
        manifest = self.schedule.replay(replay)
        return self.meter.preview(manifest, self.log.rows(replay)).record()

    def diagnostic(self, replay: str):
        manifest = self.schedule.replay(replay)
        return self.meter.preview(manifest, self.log.rows(replay))

    def recover(self, replay: str, delivery: str) -> dict:
        """Default fault-step recovery driven by the energy diagnostic.

        Chooses one worker factor and the maximal provably safe group set at that
        factor, builds the integer handoff and applies exactly one update to the
        worker checkpoint. Re-sending the same delivery is idempotent.
        """
        with work_lock(self.root):
            manifest = self.schedule.replay(replay)
            report = self.meter.preview(manifest, self.log.rows(replay))
            decision = decide(manifest, report.groups)
            handoff = self.plans.make(manifest, list(decision.groups),
                                      decision.divisor, delivery)
            outcome = self.optimizer.apply(Handoff.parse(handoff))
            return {
                "diagnostic": report.record(),
                "decision": decision.record(),
                "handoff": handoff,
                "outcome": outcome,
                "weights_written": self.state(),
            }

    def coverage(self, replay: str) -> dict:
        return self.log.coverage(self.schedule.replay(replay))

    def witnesses(self, replay: str, group: str | None = None) -> dict:
        return self.log.history(self.schedule.replay(replay), group)

    def plan(self, replay: str, groups: list, divisor: int, delivery: str) -> dict:
        return self.plans.make(self.schedule.replay(replay), groups, divisor, delivery)

    def possible_divisors(self, replay: str, groups: list) -> dict:
        return self.plans.divisors(self.schedule.replay(replay), groups)

    def apply(self, handoff: dict) -> dict:
        plan = Handoff.parse(handoff)
        with work_lock(self.root):
            replay = self.schedule.replay(plan.replay)
            validated = self.plans.check(replay, handoff)
            return self.optimizer.apply(validated)

    def state(self) -> dict:
        return self.optimizer.snapshot()

    def audit(self, replay: str | None = None) -> dict:
        return self.deliveries.trail(self.optimizer.events(), replay)

    def delivery(self, delivery: str) -> dict:
        return self.deliveries.inspect(self.optimizer.events(), delivery)

    def inspect(self, replay: str, group: str) -> dict:
        return self.meter.spotlight(self.schedule.replay(replay), self.log.rows(replay), group)

    def curve(self, replay: str, limits: list) -> dict:
        return self.meter.curve(self.schedule.replay(replay), self.log.rows(replay), limits)

    def compare(self, original: str, changed: str) -> dict:
        return self.schedule.differences(original, changed)

    def timeline(self, after: int, size: int) -> dict:
        return self.deliveries.slice(self.optimizer.events(), after, size)

    def status(self) -> dict:
        return {
            "training": self.state(),
            "staged": self.schedule.inventory(),
        }

    def diff(self, group: str | None = None) -> dict:
        return self.optimizer.diff(group)

    def reconcile(self) -> dict:
        line = self.optimizer.lineage()
        return self.deliveries.reconcile(line["initial_weights"], line["current_weights"], line["events"])

    def verify(self) -> dict:
        return self.deliveries.verify(self.optimizer.events())

    def capture_versions(self, replay: str) -> dict:
        return self.log.captures(self.schedule.replay(replay))

    def capture_gaps(self, replay: str, group: str) -> dict:
        return self.log.missing_for(self.schedule.replay(replay), group)

    def compare_energy(self, original: str, changed: str) -> dict:
        before, after = self.schedule.replay(original), self.schedule.replay(changed)
        return self.meter.compare(
            before,
            self.log.rows(original),
            after,
            self.log.rows(changed),
        )

    def intake_summary(self, replay: str) -> dict:
        return self.meter.intake_overview(self.schedule.replay(replay), self.log.rows(replay))

    def scale_matrix(self, replay: str) -> dict:
        return self.plans.matrix(self.schedule.replay(replay))

    def simulate(self, handoff: dict) -> dict:
        plan = Handoff.parse(handoff)
        manifest = self.schedule.replay(plan.replay)
        verified = self.plans.check(manifest, handoff)
        return self.optimizer.preview_scope(verified)

    def project(self, handoff: dict) -> dict:
        plan = Handoff.parse(handoff)
        original = self.optimizer.lineage()["initial_weights"]
        return self.plans.project(self.schedule.replay(plan.replay), handoff, original)

    def starts(self) -> dict:
        return {"first_writes": self.deliveries.replay_start_events(self.optimizer.events())}

    def group_timeline(self, group: str) -> dict:
        return self.schedule.group_timeline(group)

    def checkpoint_replays(self, checkpoint: str) -> dict:
        return self.schedule.for_checkpoint(checkpoint)
