from collections import defaultdict
from collections.abc import Iterable

from .contracts import WriteEvent


def history(raw: list) -> tuple[WriteEvent, ...]:
    return tuple(WriteEvent.parse(value) for value in raw)


def duplicates(rows: Iterable[WriteEvent]) -> dict[str, tuple[int, ...]]:
    indices = defaultdict(list)
    for event in rows:
        indices[event.handoff.delivery].append(event.sequence)
    return {key: tuple(values) for key, values in sorted(indices.items()) if len(values) > 1}


def discontinuities(rows: Iterable[WriteEvent]) -> list[dict]:
    last = {}
    broken = []
    for event in rows:
        for group in event.handoff.groups:
            previous = last.get((event.handoff.checkpoint, group))
            if previous is not None and previous != event.before[group]:
                broken.append({"sequence": event.sequence, "group": group, "expected": previous,
                               "observed": event.before[group]})
            last[event.handoff.checkpoint, group] = event.after[group]
    return broken


def split_by_replay(rows: Iterable[WriteEvent]) -> dict[str, list[dict]]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row.handoff.replay].append(row.summary())
    return dict(sorted(grouped.items()))


def replay_weights(weights: dict[str, int], events: Iterable[WriteEvent]) -> dict:
    current = weights.copy()
    errors = []
    for event in events:
        for group, expected in event.before.items():
            actual = current.get(group)
            if actual != expected:
                errors.append({
                    "sequence": event.sequence,
                    "group": group,
                    "kind": "before_mismatch",
                    "declared": expected,
                    "replayed": actual,
                })
            if actual is not None:
                current[group] = actual + event.handoff.delta[group]
    return {"weights": current, "errors": errors}


def delivery_id_conflicts(events: Iterable[WriteEvent]) -> dict[str, list[str]]:
    details = defaultdict(set)
    for event in events:
        details[event.handoff.delivery].add(event.summary()["digest"])
    return {delivery: sorted(values) for delivery, values in sorted(details.items()) if len(values) > 1}
