from collections import Counter
from collections.abc import Iterable

from ..gramlog.contracts import Witness, expected_pairs
from ..schedule.contracts import Group, Replay
from .contracts import Energy


def measure(replay: Replay, group: Group, witnesses: Iterable[Witness]) -> Energy:
    reports = tuple(witnesses)
    accepted = {(row.left, row.right) for row in reports if row.match(replay, group)}
    diagonal = sum(group.microbatches.values())
    required = expected_pairs(group)
    status = "within" if diagonal <= replay.limit else "above"
    return Energy(group.name, group.capture, diagonal, len(group.microbatches), len(accepted),
                  len(required - accepted), len(reports) - len(accepted), status)


def limit_curve(rows: tuple[Energy, ...], limits: tuple[int, ...]) -> list[dict]:
    values = sorted(row.estimated for row in rows)
    count = 0
    curve = []
    for limit in limits:
        while count < len(values) and values[count] <= limit:
            count += 1
        curve.append({"limit": limit, "within": count, "above": len(values) - count})
    return curve


def counts_by_capture(rows: tuple[Energy, ...]) -> dict[str, int]:
    counts = Counter(row.capture for row in rows)
    return dict(sorted(counts.items()))


def greatest_diagonals(rows: tuple[Energy, ...], limit: int) -> tuple[Energy, ...]:
    ranked = sorted(rows, key=lambda row: (-row.estimated, row.group))
    return tuple(ranked[:limit])


def shift_rows(before: tuple[Energy, ...], after: tuple[Energy, ...]) -> tuple[dict, ...]:
    old = {row.group: row for row in before}
    new = {row.group: row for row in after}
    output = []
    for group in sorted(old.keys() | new.keys()):
        left = old.get(group)
        right = new.get(group)
        change = right.estimated - left.estimated if left and right else None
        output.append({
            "group": group,
            "from": left.record() if left else None,
            "to": right.record() if right else None,
            "energy_change": change,
        })
    return tuple(output)


def summarize_coverage(rows: tuple[Energy, ...]) -> dict:
    missing = sum(row.missing for row in rows)
    received = sum(row.observed for row in rows)
    return {"groups": len(rows), "completed": sum(row.missing == 0 for row in rows),
            "observed_pairs": received, "missing_pairs": missing,
            "stale_pairs": sum(row.stale for row in rows)}
