from pathlib import Path

from ..files import digest, read, replace
from ..schedule.contracts import identifier
from .contracts import Witness


class Journal:
    def __init__(self, root: Path):
        self.root = root / "gram-log"

    def _file(self, replay: str) -> Path:
        return self.root / (identifier(replay, "replay") + ".json")

    def rows(self, replay: str) -> tuple[Witness, ...]:
        path = self._file(replay)
        try:
            data = read(path)
        except FileNotFoundError:
            return ()
        if digest(data["rows"]) != data["digest"]:
            raise RuntimeError("witness log checksum mismatch")
        rows = tuple(Witness.parse(row) for row in data["rows"])
        if any(row.replay != replay for row in rows):
            raise RuntimeError("witness log replay mismatch")
        return rows

    def append(self, replay: str, incoming: tuple[Witness, ...]) -> dict:
        current = {row.key(): row for row in self.rows(replay)}
        added = repeated = 0
        for row in incoming:
            saved = current.get(row.key())
            if saved is None:
                current[row.key()] = row
                added += 1
            elif saved.dot == row.dot:
                repeated += 1
            else:
                raise ValueError(f"conflicting witness for {row.group}:{row.left},{row.right}")
        if added:
            body = [current[key].record() for key in sorted(current)]
            replace(self._file(replay), {"rows": body, "digest": digest(body)})
        return {"added": added, "repeated": repeated, "stored": len(current)}
