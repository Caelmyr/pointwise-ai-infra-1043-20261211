from dataclasses import dataclass
from pathlib import Path

from ..files import read
from ..optimizer.contracts import Checkpoint
from ..schedule.contracts import Replay, fields


@dataclass(frozen=True)
class RecoveryBundle:
    replay: Replay
    checkpoint: Checkpoint
    witnesses: list

    @classmethod
    def parse(cls, raw: dict) -> "RecoveryBundle":
        data = fields(raw, {"replay", "checkpoint", "witnesses"}, "recovery bundle")
        replay = Replay.parse(data["replay"])
        checkpoint = Checkpoint.parse(data["checkpoint"])
        if replay.checkpoint != checkpoint.name or replay.step != checkpoint.step + 1:
            raise ValueError("bundle replay is not the next step of its checkpoint")
        if not replay.groups.keys() <= checkpoint.weights.keys():
            raise ValueError("bundle names groups missing from its checkpoint")
        if not isinstance(data["witnesses"], list):
            raise ValueError("bundle witnesses must be an array")
        return cls(replay, checkpoint, data["witnesses"])

    @classmethod
    def from_file(cls, path: Path) -> "RecoveryBundle":
        return cls.parse(read(path))
