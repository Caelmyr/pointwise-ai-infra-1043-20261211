from pathlib import Path

from ..files import digest, read, replace
from .contracts import Replay, identifier


class Manifests:
    def __init__(self, root: Path):
        self.home = root / "replays"

    def file(self, replay: str) -> Path:
        return self.home / (identifier(replay, "replay") + ".json")

    def load(self, replay: str) -> Replay:
        path = self.file(replay)
        try:
            raw = read(path)
        except FileNotFoundError:
            raise LookupError(f"replay not staged: {replay}") from None
        body = raw["manifest"]
        if raw["digest"] != digest(body):
            raise RuntimeError(f"manifest checksum mismatch: {replay}")
        if body["name"] != replay:
            raise RuntimeError(f"manifest name mismatch: {replay}")
        return Replay.parse(body)

    def write(self, replay: Replay) -> dict:
        path = self.file(replay.name)
        payload = replay.record()
        checksum = digest(payload)
        if path.exists():
            if self.load(replay.name).record() != payload:
                raise ValueError(f"different manifest already staged: {replay.name}")
            return {"staged": False, "replay": replay.name, "digest": checksum}
        replace(path, {"digest": checksum, "manifest": payload})
        return {"staged": True, "replay": replay.name, "digest": checksum}

    def listed(self) -> tuple[str, ...]:
        return tuple(path.stem for path in sorted(self.home.glob("*.json")))
