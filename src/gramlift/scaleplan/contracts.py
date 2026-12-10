from dataclasses import dataclass

from ..schedule.contracts import MAX_STEP, fields, identifier, integer


@dataclass(frozen=True)
class Handoff:
    replay: str
    checkpoint: str
    step: int
    delivery: str
    groups: tuple[str, ...]
    divisor: int
    delta: dict[str, int]

    @classmethod
    def parse(cls, raw: dict) -> "Handoff":
        data = fields(raw, {"replay", "checkpoint", "step", "delivery", "groups", "divisor", "delta"}, "handoff")
        groups = parse_groups(data["groups"])
        delta = data["delta"]
        if not isinstance(delta, dict) or delta.keys() != set(groups):
            raise ValueError("delta writers must match selected groups")
        vector = {name: integer(delta[name], "delta") for name in groups}
        return cls(
            identifier(data["replay"], "replay"),
            identifier(data["checkpoint"], "checkpoint"),
            integer(data["step"], "step", 1, MAX_STEP),
            identifier(data["delivery"], "delivery"),
            groups,
            integer(data["divisor"], "divisor", 1, 256),
            vector,
        )

    def record(self) -> dict:
        return {
            "replay": self.replay,
            "checkpoint": self.checkpoint,
            "step": self.step,
            "delivery": self.delivery,
            "groups": list(self.groups),
            "divisor": self.divisor,
            "delta": self.delta,
        }


def parse_groups(raw: list) -> tuple[str, ...]:
    if not isinstance(raw, list) or not 1 <= len(raw) <= 128:
        raise ValueError("select at least one group")
    original = [identifier(value, "group") for value in raw]
    if len(set(original)) != len(raw):
        raise ValueError("groups must be unique")
    return tuple(sorted(original))
