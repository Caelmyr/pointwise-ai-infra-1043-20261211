from dataclasses import dataclass

from ..files import digest
from ..scaleplan.contracts import Handoff
from ..schedule.contracts import fields, integer


@dataclass(frozen=True)
class WriteEvent:
    sequence: int
    handoff: Handoff
    before: dict[str, int]
    after: dict[str, int]

    @classmethod
    def parse(cls, value: dict) -> "WriteEvent":
        data = fields(value, {"sequence", "handoff", "before", "after"}, "write event")
        plan = Handoff.parse(data["handoff"])
        touched = set(plan.groups)
        coordinates = (data["before"], data["after"])
        if any(not isinstance(side, dict) or side.keys() != touched for side in coordinates):
            raise ValueError("event weights differ from selected groups")
        before, after = ({key: integer(value, "weight") for key, value in side.items()} for side in coordinates)
        return cls(integer(data["sequence"], "sequence", 1), plan, before, after)

    def record(self) -> dict:
        return {
            "sequence": self.sequence,
            "handoff": self.handoff.record(),
            "before": self.before,
            "after": self.after,
        }

    def summary(self) -> dict:
        plan = self.handoff
        return {
            "sequence": self.sequence,
            "delivery": plan.delivery,
            "replay": plan.replay,
            "step": plan.step,
            "groups": list(plan.groups),
            "digest": digest(plan.record()),
        }

    def mismatched(self) -> tuple[str, ...]:
        return tuple(group for group in self.handoff.groups
                     if self.after[group] - self.before[group] != self.handoff.delta[group])
