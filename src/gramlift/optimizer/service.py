from pathlib import Path

from ..delivery.contracts import WriteEvent
from ..scaleplan.contracts import Handoff
from ..schedule.contracts import identifier
from .contracts import Checkpoint
from .weights import WeightFile, apply_update


class Optimizer:
    """Applies the staged integer update to the local trainer checkpoint."""

    def __init__(self, root: Path):
        self.file = WeightFile(root)

    def initialize(self, raw: dict) -> dict:
        original = Checkpoint.parse(raw)
        created = self.file.start(original)
        return dict(self.snapshot(), initialized=created)

    def snapshot(self) -> dict:
        state = self.file.state()
        return dict(state.current.record(), writes=len(state.events))

    def apply(self, plan: Handoff) -> dict:
        current = self.file.state()
        updated, event, outcome = apply_update(current, plan)
        if event is not None:
            self.file.save(updated)
        return outcome

    def events(self) -> list[dict]:
        return self.file.state().events

    def diff(self, group: str | None = None) -> dict:
        state = self.file.state()
        if group is None:
            names = sorted(state.original.weights)
        else:
            key = identifier(group, "weight group")
            if key not in state.original.weights:
                raise LookupError(f"weight group is absent: {key}")
            names = [key]
        rows = {}
        for key in names:
            initial, current = state.original.weights[key], state.current.weights[key]
            rows[key] = {"initial": initial, "current": current, "delta": current - initial}
        return {
            "name": state.current.name,
            "step": state.current.step,
            "applied_writes": len(state.events),
            "groups": rows,
        }

    def check_initial(self, checkpoint: Checkpoint) -> None:
        try:
            state = self.file.state()
        except LookupError:
            return
        if state.original != checkpoint:
            raise ValueError("training checkpoint already initialized")

    def lineage(self) -> dict:
        state = self.file.state()
        return {
            "checkpoint": state.original.name,
            "first_step": state.original.step,
            "current_step": state.current.step,
            "initial_weights": state.original.weights,
            "current_weights": state.current.weights,
            "events": state.events,
        }

    def preview_scope(self, plan: Handoff) -> dict:
        state = self.file.state()
        current = state.current
        trial, event, _ = apply_update(state, plan)
        if event is None:
            stored = next(WriteEvent.parse(item) for item in state.events
                          if item["handoff"]["delivery"] == plan.delivery)
            return {
                "deduped": True,
                "before": current.record(),
                "after": current.record(),
                "group_changes": {key: {"from": stored.before[key], "to": stored.after[key]}
                                  for key in plan.groups},
            }
        return {
            "deduped": False,
            "before": current.record(),
            "after": trial.current.record(),
            "group_changes": {key: {"from": event.before[key], "to": event.after[key]} for key in plan.groups},
        }
