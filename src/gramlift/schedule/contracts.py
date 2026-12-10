from dataclasses import dataclass
import re


KEY = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,47}\Z")
MAX_MAGNITUDE = 10**30
MAX_STEP = 2**31 - 1


def identifier(raw: object, field: str) -> str:
    if not isinstance(raw, str) or KEY.fullmatch(raw) is None:
        raise ValueError(f"invalid {field}")
    return raw


def integer(raw: object, field: str, minimum: int = -MAX_MAGNITUDE, maximum: int = MAX_MAGNITUDE) -> int:
    if type(raw) is not int or not minimum <= raw <= maximum:
        raise ValueError(f"{field} must be an integer in [{minimum}, {maximum}]")
    return raw


def fields(raw: object, required: set[str], name: str) -> dict:
    if not isinstance(raw, dict) or raw.keys() != required:
        raise ValueError(f"invalid fields for {name}")
    return raw


@dataclass(frozen=True)
class Group:
    name: str
    capture: str
    delta: int
    microbatches: dict[str, int]

    @classmethod
    def parse(cls, value: dict) -> "Group":
        data = fields(value, {"name", "capture", "delta", "microbatches"}, "group")
        stats = data["microbatches"]
        if not isinstance(stats, dict) or not 1 <= len(stats) <= 64:
            raise ValueError("a group requires 1 to 64 microbatches")
        moments = {identifier(key, "microbatch"): integer(energy, "energy", 0) for key, energy in stats.items()}
        return cls(identifier(data["name"], "group"), identifier(data["capture"], "capture"),
                   integer(data["delta"], "delta"), moments)

    def record(self) -> dict:
        return {"name": self.name, "capture": self.capture,
                "delta": self.delta, "microbatches": self.microbatches}


@dataclass(frozen=True)
class Replay:
    name: str
    checkpoint: str
    step: int
    limit: int
    factors: tuple[int, ...]
    groups: dict[str, Group]

    @classmethod
    def parse(cls, value: dict) -> "Replay":
        data = fields(value, {"name", "checkpoint", "step", "limit", "factors", "groups"}, "replay")
        factors = data["factors"]
        if not isinstance(factors, list) or not factors:
            raise ValueError("replay requires at least one factor")
        denominators = tuple(sorted({integer(x, "divisor", 1, 256) for x in factors}))
        if len(denominators) != len(factors):
            raise ValueError("duplicate supported divisor")
        if not isinstance(data["groups"], list) or not 1 <= len(data["groups"]) <= 128:
            raise ValueError("replay requires 1 to 128 groups")
        groups = {}
        for raw in data["groups"]:
            group = Group.parse(raw)
            if group.name in groups:
                raise ValueError("duplicate replay group")
            groups[group.name] = group
        return cls(identifier(data["name"], "replay"), identifier(data["checkpoint"], "checkpoint"),
                   integer(data["step"], "step", 1, MAX_STEP), integer(data["limit"], "limit", 0), denominators, groups)

    def record(self) -> dict:
        return {"name": self.name, "checkpoint": self.checkpoint, "step": self.step,
                "limit": self.limit, "factors": list(self.factors),
                "groups": [row.record() for _, row in sorted(self.groups.items())]}
