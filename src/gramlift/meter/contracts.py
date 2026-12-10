from dataclasses import dataclass

from ..schedule.contracts import integer, identifier


@dataclass(frozen=True)
class Energy:
    group: str
    capture: str
    estimated: int
    count: int
    observed: int
    missing: int
    stale: int
    status: str

    def record(self) -> dict:
        return {
            "group": self.group,
            "capture": self.capture,
            "energy": self.estimated,
            "microbatches": self.count,
            "observed_pairs": self.observed,
            "missing_pairs": self.missing,
            "stale_pairs": self.stale,
            "status": self.status,
        }


@dataclass(frozen=True)
class Preview:
    replay: str
    checkpoint: str
    limit: int
    groups: tuple[Energy, ...]

    def record(self) -> dict:
        count = {}
        for group in self.groups:
            count[group.status] = count.get(group.status, 0) + 1
        return {"replay": self.replay, "checkpoint": self.checkpoint, "limit": self.limit,
                "groups": [group.record() for group in self.groups], "status_counts": count}


def validate_limits(limits: list) -> tuple[int, ...]:
    if not isinstance(limits, list) or not 1 <= len(limits) <= 128:
        raise ValueError("provide 1 to 128 energy limits")
    return tuple(sorted({integer(x, "limit", 0) for x in limits}))


def group_id(value: str) -> str:
    return identifier(value, "group")
