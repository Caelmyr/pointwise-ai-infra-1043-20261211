from pathlib import Path

from .contracts import Replay, identifier
from .manifests import Manifests


class Schedule:
    def __init__(self, root: Path):
        self.manifests = Manifests(root)

    def stage(self, raw: dict) -> dict:
        return self.manifests.write(Replay.parse(raw))

    def replay(self, name: str) -> Replay:
        return self.manifests.load(name)

    def inventory(self) -> list[dict]:
        return [self.summary(replay) for replay in self.manifests.listed()]

    def details(self, name: str) -> dict:
        return self.replay(name).record()

    def summary(self, name: str) -> dict:
        replay = self.replay(name)
        return {
            "replay": replay.name,
            "checkpoint": replay.checkpoint,
            "step": replay.step,
            "group_count": len(replay.groups),
            "microbatch_counts": {key: len(group.microbatches) for key, group in sorted(replay.groups.items())},
        }

    def differences(self, original: str, changed: str) -> dict:
        left, right = self.replay(original), self.replay(changed)
        shared = left.groups.keys() & right.groups.keys()
        return {"old": left.name, "new": right.name,
                "added": sorted(right.groups.keys() - left.groups.keys()),
                "removed": sorted(left.groups.keys() - right.groups.keys()),
                "changed": sorted(key for key in shared if left.groups[key] != right.groups[key])}

    def group_timeline(self, group: str) -> dict:

        key = identifier(group, "group")
        occurrences = []
        for replay in self.manifests.listed():
            file = self.replay(replay)
            if key in file.groups:
                occurrences.append({"replay": replay, "step": file.step,
                                    "checkpoint": file.checkpoint, "group": file.groups[key].record()})
        return {"group": key, "occurrences": sorted(occurrences, key=lambda row: (row["step"], row["replay"]))}

    def for_checkpoint(self, checkpoint: str) -> dict:

        key = identifier(checkpoint, "checkpoint")
        matching = [detail for detail in self.inventory() if detail["checkpoint"] == key]
        return {"checkpoint": key, "replays": sorted(matching, key=lambda row: (row["step"], row["replay"]))}
