from collections import Counter
from collections.abc import Iterable
from math import isqrt

from ..gramlog.contracts import Witness, expected_pairs
from ..schedule.contracts import Group, Replay
from .contracts import Energy


def ceil_sqrt(value: int) -> int:
    """Smallest integer c with c*c >= value (value is non-negative)."""
    root = isqrt(value)
    return root + (root * root != value)


def pair_bound(norm_left: int, norm_right: int) -> int:
    """Integer upper bound on |dot(left, right)| from Cauchy-Schwarz."""
    return ceil_sqrt(norm_left * norm_right)


def measure(replay: Replay, group: Group, witnesses: Iterable[Witness]) -> Energy:
    reports = tuple(witnesses)
    accepted = {(row.left, row.right): row.dot for row in reports if row.match(replay, group)}
    norms = group.microbatches
    diagonal = sum(norms.values())
    required = expected_pairs(group)

    exact_cross = 0
    unknown_cross = 0
    for pair in required:
        if pair in accepted:
            exact_cross += accepted[pair]
        else:
            unknown_cross += pair_bound(norms[pair[0]], norms[pair[1]])
    observed_cross = 2 * exact_cross
    unknown_span = 2 * unknown_cross

    lower_bound = diagonal + observed_cross - unknown_span
    upper_bound = diagonal + observed_cross + unknown_span
    missing = required - accepted.keys()
    complete = not missing
    combined = diagonal + observed_cross if complete else None

    if complete:
        status = "within" if combined <= replay.limit else "above"
    else:
        # Evidence is insufficient for an exact norm. Still state what the
        # available evidence can prove about the limit.
        if upper_bound <= replay.limit:
            status = "within"
        elif lower_bound > replay.limit:
            status = "above"
        else:
            status = "inconclusive"

    return Energy(
        group.name, group.capture, diagonal, combined, lower_bound, upper_bound,
        len(norms), len(accepted), len(missing), len(reports) - len(accepted), complete, status,
    )


def limit_curve(rows: tuple[Energy, ...], limits: tuple[int, ...]) -> list[dict]:
    values = sorted(row.upper_bound for row in rows)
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
    ranked = sorted(rows, key=lambda row: (-row.diagonal, row.group))
    return tuple(ranked[:limit])


def shift_rows(before: tuple[Energy, ...], after: tuple[Energy, ...]) -> tuple[dict, ...]:
    old = {row.group: row for row in before}
    new = {row.group: row for row in after}
    output = []
    for group in sorted(old.keys() | new.keys()):
        left = old.get(group)
        right = new.get(group)
        change = right.diagonal - left.diagonal if left and right else None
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
