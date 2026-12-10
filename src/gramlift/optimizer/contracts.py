from dataclasses import dataclass

from ..schedule.contracts import MAX_STEP, fields, identifier, integer


@dataclass(frozen=True)
class Checkpoint:
    name: str
    step: int
    weights: dict[str, int]

    @classmethod
    def parse(cls, raw: dict) -> "Checkpoint":
        data = fields(raw, {"name", "step", "weights"}, "checkpoint")
        vector = data["weights"]
        if not isinstance(vector, dict) or not 1 <= len(vector) <= 128:
            raise ValueError("checkpoint requires 1 to 128 group weights")
        weights = {identifier(key, "weight group"): integer(value, "weight") for key, value in vector.items()}
        return cls(identifier(data["name"], "checkpoint"), integer(data["step"], "step", 0, MAX_STEP), weights)

    def record(self) -> dict:
        return {"name": self.name, "step": self.step, "weights": self.weights}


@dataclass(frozen=True)
class TrainingState:
    original: Checkpoint
    current: Checkpoint
    events: list[dict]

    @classmethod
    def parse(cls, raw: dict) -> "TrainingState":
        data = fields(raw, {"original", "current", "events"}, "training file")
        original = Checkpoint.parse(data["original"])
        current = Checkpoint.parse(data["current"])
        if original.name != current.name or original.step > current.step or original.weights.keys() != current.weights.keys():
            raise RuntimeError("inconsistent checkpoint lineage")
        if not isinstance(data["events"], list):
            raise RuntimeError("weight change log must be an array")
        return cls(original, current, data["events"])

    def record(self) -> dict:
        return {"original": self.original.record(), "current": self.current.record(), "events": self.events}
