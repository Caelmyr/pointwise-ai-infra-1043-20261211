from collections import defaultdict

from ..gramlog.contracts import Witness
from ..schedule.contracts import Replay, integer
from .contracts import Preview, group_id, validate_limits
from .totals import counts_by_capture, greatest_diagonals, limit_curve, measure, shift_rows, summarize_coverage


class Meter:
    def preview(self, replay: Replay, rows: tuple[Witness, ...]) -> Preview:
        by_group = defaultdict(list)
        for row in rows:
            by_group[row.group].append(row)
        groups = tuple(measure(replay, group, by_group[name]) for name, group in sorted(replay.groups.items()))
        return Preview(replay.name, replay.checkpoint, replay.limit, groups)

    def curve(self, replay: Replay, rows: tuple[Witness, ...], limits: list) -> dict:
        proposed = validate_limits(limits)
        report = self.preview(replay, rows)
        return {"replay": replay.name, "curve": limit_curve(report.groups, proposed)}

    def spotlight(self, replay: Replay, rows: tuple[Witness, ...], group: str) -> dict:
        key = group_id(group)
        if key not in replay.groups:
            raise LookupError(f"group not in replay: {key}")
        found = [row for row in rows if row.group == key]
        return {
            "replay": replay.name,
            "group": measure(replay, replay.groups[key], found).record(),
            "capture": replay.groups[key].record(),
            "witnesses": [row.record() for row in found],
        }

    def busiest(self, replay: Replay, rows: tuple[Witness, ...], count: int) -> dict:
        count = integer(count, "count", 1, 128)
        report = self.preview(replay, rows)
        top = greatest_diagonals(report.groups, count)
        return {
            "replay": replay.name,
            "groups": [group.record() for group in top],
            "captures": counts_by_capture(report.groups),
        }

    def compare(self, left: Replay, first: tuple[Witness, ...], right: Replay, second: tuple[Witness, ...]) -> dict:
        if left.checkpoint != right.checkpoint:
            raise ValueError("compare diagnostic reports from the same checkpoint")
        before = self.preview(left, first)
        after = self.preview(right, second)
        return {
            "before": left.name,
            "after": right.name,
            "groups": shift_rows(before.groups, after.groups),
            "coverage_before": summarize_coverage(before.groups),
            "coverage_after": summarize_coverage(after.groups),
        }

    def intake_overview(self, replay: Replay, rows: tuple[Witness, ...]) -> dict:
        reports = self.preview(replay, rows)
        return {"replay": replay.name, "checkpoint": replay.checkpoint,
                "coverage": summarize_coverage(reports.groups)}
