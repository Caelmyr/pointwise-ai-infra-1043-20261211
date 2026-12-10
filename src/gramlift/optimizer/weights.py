from pathlib import Path

from ..delivery.contracts import WriteEvent
from ..files import digest, read, replace
from ..scaleplan.contracts import Handoff
from ..schedule.contracts import integer
from .contracts import Checkpoint, TrainingState


class WeightFile:
    def __init__(self, root: Path):
        self.path = root / "training.json"

    def state(self) -> TrainingState:
        try:
            raw = read(self.path)
        except FileNotFoundError:
            raise LookupError("load a checkpoint before writing weights") from None
        if raw["digest"] != digest(raw["state"]):
            raise RuntimeError("training checksum mismatch")
        return TrainingState.parse(raw["state"])

    def save(self, state: TrainingState) -> None:
        payload = state.record()
        replace(self.path, {"state": payload, "digest": digest(payload)})

    def start(self, original: Checkpoint) -> bool:
        if self.path.exists():
            existing = self.state()
            if existing.original != original:
                raise ValueError("training checkpoint already initialized")
            return False
        self.save(TrainingState(original, original, []))
        return True


def apply_update(state: TrainingState, plan: Handoff) -> tuple[TrainingState, WriteEvent]:
    checkpoint = state.current
    if plan.checkpoint != checkpoint.name:
        raise ValueError("handoff targets a different checkpoint")
    if not checkpoint.step <= plan.step <= checkpoint.step + 1 or plan.step <= state.original.step:
        raise ValueError("handoff is outside the current replay step")
    if not set(plan.groups) <= checkpoint.weights.keys():
        raise ValueError("handoff names a weight group missing from the checkpoint")
    before = {group: checkpoint.weights[group] for group in plan.groups}
    after = {group: integer(before[group] + plan.delta[group], "updated weight") for group in plan.groups}
    current = Checkpoint(checkpoint.name, plan.step, checkpoint.weights | after)
    event = WriteEvent(len(state.events) + 1, plan, before, after)
    updated = TrainingState(state.original, current, [*state.events, event.record()])
    return updated, event
