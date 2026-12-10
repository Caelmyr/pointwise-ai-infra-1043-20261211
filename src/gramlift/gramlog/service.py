from collections import Counter, defaultdict
from pathlib import Path

from ..schedule.contracts import Replay
from .contracts import Witness, expected_pairs
from .journal import Journal


class GramLog:
    def __init__(self, root: Path):
        self.journal = Journal(root)

    def validate(self, replay: Replay, raw: list) -> tuple[Witness, ...]:
        if not isinstance(raw, list):
            raise ValueError("witness batch must be an array")
        rows = tuple(Witness.parse(value) for value in raw)
        for row in rows:
            if row.replay != replay.name or row.group not in replay.groups:
                raise ValueError("witness is out of replay scope")
            group = replay.groups[row.group]
            if row.match(replay, group):
                diag = group.microbatches
                if row.left not in diag or row.right not in diag:
                    raise ValueError("witness names an absent microbatch")
                if row.dot ** 2 > diag[row.left] * diag[row.right]:
                    raise ValueError("witness magnitude exceeds both norms")
        return rows

    def import_rows(self, replay: Replay, raw: list) -> dict:
        return self.journal.append(replay.name, self.validate(replay, raw))

    def rows(self, replay: str) -> tuple[Witness, ...]:
        return self.journal.rows(replay)

    def coverage(self, replay: Replay) -> dict:
        by_group = defaultdict(set)
        stale = Counter()
        for row in self.rows(replay.name):
            if row.match(replay, replay.groups[row.group]):
                by_group[row.group].add((row.left, row.right))
            else:
                stale[row.group] += 1
        groups = {}
        for key, group in sorted(replay.groups.items()):
            actual = by_group[key]
            expected = expected_pairs(group)
            groups[key] = {
                "observed": len(actual),
                "expected": len(expected),
                "stale": stale[key],
                "missing": sorted(expected - actual),
            }
        return {"replay": replay.name, "groups": groups}

    def history(self, replay: Replay, group: str | None = None) -> dict:
        if group is not None and group not in replay.groups:
            raise LookupError(f"unknown group: {group}")
        recorded = [row.record() for row in self.rows(replay.name) if group is None or group == row.group]
        return {"replay": replay.name, "group": group, "witnesses": recorded, "count": len(recorded)}

    def captures(self, replay: Replay) -> dict:
        rows = self.journal.rows(replay.name)
        grouped = defaultdict(Counter)
        for row in rows:
            grouped[row.group][(row.checkpoint, row.capture)] += 1
        records = {}
        for group, versions in sorted(grouped.items()):
            records[group] = [
                {"checkpoint": key[0], "capture": key[1], "rows": count,
                 "current": key == (replay.checkpoint, replay.groups[group].capture)}
                for key, count in sorted(versions.items())
            ]
        return {"replay": replay.name, "groups": records}

    def missing_for(self, replay: Replay, group: str) -> dict:
        if group not in replay.groups:
            raise LookupError(f"unknown group: {group}")
        result = self.coverage(replay)["groups"][group]
        return {
            "replay": replay.name,
            "checkpoint": replay.checkpoint,
            "group": group,
            "capture": replay.groups[group].capture,
            "missing": result["missing"],
        }
