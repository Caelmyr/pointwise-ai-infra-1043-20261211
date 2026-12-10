from dataclasses import dataclass
from itertools import combinations

from ..schedule.contracts import Group, Replay, identifier, integer


@dataclass(frozen=True)
class Witness:
    replay: str
    checkpoint: str
    group: str
    capture: str
    left: str
    right: str
    dot: int

    @classmethod
    def parse(cls, raw: list) -> "Witness":
        if not isinstance(raw, list) or len(raw) != 7:
            raise ValueError("witness must have seven fields")
        names = ("replay", "checkpoint", "group", "capture", "microbatch", "microbatch")
        replay, checkpoint, group, capture, left, right = [identifier(v, k) for v, k in zip(raw, names)]
        if left == right:
            raise ValueError("cross witness must name distinct microbatches")
        return cls(replay, checkpoint, group, capture, *sorted((left, right)), integer(raw[-1], "dot"))

    def key(self) -> tuple[str, str, str, str, str, str]:
        return self.replay, self.checkpoint, self.group, self.capture, self.left, self.right

    def record(self) -> list:
        return [*self.key(), self.dot]

    def match(self, replay: Replay, group: Group) -> bool:
        return self.key()[:4] == (replay.name, replay.checkpoint, group.name, group.capture)


def expected_pairs(group: Group) -> set[tuple[str, str]]:
    return set(combinations(sorted(group.microbatches), 2))
