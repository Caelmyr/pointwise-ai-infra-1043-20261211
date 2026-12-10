from ..schedule.contracts import identifier, integer
from .history import (
    delivery_id_conflicts, discontinuities, duplicates, history, replay_weights, split_by_replay,
)


class Deliveries:
    def trail(self, raw: list, replay: str | None = None) -> dict:
        if replay is not None:
            identifier(replay, "replay")
        selected = tuple(row for row in history(raw) if replay is None or row.handoff.replay == replay)
        return {"attempts": len(selected), "replay": replay, "groups": split_by_replay(selected),
                "repeated_delivery_ids": duplicates(selected)}

    def inspect(self, raw: list, delivery: str) -> dict:
        identity = identifier(delivery, "delivery")
        matching = [row.record() for row in history(raw) if row.handoff.delivery == identity]
        if not matching:
            raise LookupError(f"delivery is absent: {identity}")
        return {"delivery": identity, "observed_writes": len(matching), "events": matching}

    def verify(self, raw: list) -> dict:
        events = history(raw)
        out_of_order = [event.sequence for expected, event in enumerate(events, 1) if expected != event.sequence]
        incorrect = {event.sequence: event.mismatched() for event in events if event.mismatched()}
        return {"events": len(events), "out_of_order": out_of_order, "wrong_delta": incorrect,
                "discontinuities": discontinuities(events), "repeated_delivery_ids": duplicates(events)}

    def slice(self, raw: list, after: int, size: int) -> dict:
        start = integer(after, "after", 0)
        limit = integer(size, "size", 1, 128)
        events = history(raw)
        found = [row.summary() for row in events if row.sequence > start]
        last = found[limit - 1]["sequence"] if len(found) > limit else None
        return {"after": start, "events": found[:limit], "next": last}

    def reconcile(self, initial: dict, current: dict, raw: list) -> dict:
        events = history(raw)
        replayed = replay_weights(initial, events)
        current_groups = current.keys() | replayed["weights"].keys()
        mismatches = {}
        for group in sorted(current_groups):
            stored = current.get(group)
            expected = replayed["weights"].get(group)
            if stored != expected:
                mismatches[group] = {"stored": stored, "replayed": expected}
        return {
            "writes": len(events),
            "weights_ok": not mismatches and not replayed["errors"],
            "mismatches": mismatches,
            "errors": replayed["errors"],
            "repeated_deliveries": duplicates(events),
            "id_conflicts": delivery_id_conflicts(events),
        }

    def replay_start_events(self, raw: list) -> list[dict]:
        first_by_step = {}
        for event in history(raw):
            plan = event.handoff
            key = (plan.checkpoint, plan.step)
            if key not in first_by_step:
                first_by_step[key] = event.summary()
        return [first_by_step[key] for key in sorted(first_by_step)]
