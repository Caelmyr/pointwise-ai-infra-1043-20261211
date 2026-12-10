from ..files import digest
from ..schedule.contracts import Replay
from .contracts import Handoff, parse_groups
from .payloads import compose, divisor_report, projection, representable, validate


class Plans:
    def make(self, replay: Replay, groups: list, divisor: int, delivery: str) -> dict:
        return compose(replay, groups, divisor, delivery).record()

    def check(self, replay: Replay, raw: dict) -> Handoff:
        proposed = Handoff.parse(raw)
        validate(replay, proposed)
        return proposed

    def divisors(self, replay: Replay, groups: list) -> dict:
        selected = parse_groups(groups)
        compatible = representable(replay, selected)
        return {"replay": replay.name, "groups": list(selected), "supported": list(replay.factors),
                "representable": list(compatible)}

    def compare(self, replay: Replay, old: dict, new: dict) -> dict:
        left = self.check(replay, old)
        right = self.check(replay, new)
        keys = sorted(left.delta.keys() | right.delta.keys())
        changes = {key: {"before": left.delta.get(key), "after": right.delta.get(key)}
                   for key in keys if left.delta.get(key) != right.delta.get(key)}
        return {"before": digest(left.record()), "after": digest(right.record()), "changes": changes}

    def summarize(self, replay: Replay, raw: dict) -> dict:
        plan = self.check(replay, raw)
        return {"delivery": plan.delivery, "replay": plan.replay, "step": plan.step,
                "n_groups": len(plan.groups), "largest_delta": max(map(abs, plan.delta.values())),
                "divisor": plan.divisor, "digest": digest(plan.record())}

    def matrix(self, replay: Replay) -> dict:
        return {"replay": replay.name, "checkpoint": replay.checkpoint, "divisors": divisor_report(replay)}

    def project(self, replay: Replay, raw: dict, weights: dict) -> dict:
        plan = self.check(replay, raw)
        return {"replay": plan.replay, "checkpoint": plan.checkpoint, "step": plan.step,
                "delivery": plan.delivery, "divisor": plan.divisor, "projected": projection(plan, weights)}

    def history(self, replay: Replay, raw: list[dict]) -> dict:
        if not isinstance(raw, list) or not raw:
            raise ValueError("plan history needs a non-empty sequence")
        summaries = [self.summarize(replay, item) for item in raw]
        identities = {}
        for row in summaries:
            identities.setdefault(row["delivery"], set()).add(row["digest"])
        conflicts = sorted(delivery for delivery, digests in identities.items() if len(digests) > 1)
        return {"replay": replay.name, "plans": summaries, "conflicting_deliveries": conflicts}
