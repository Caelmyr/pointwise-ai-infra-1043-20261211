from ..schedule.contracts import Replay, identifier, integer
from .contracts import Handoff, parse_groups


def delta_for(replay: Replay, groups: tuple[str, ...], divisor: int) -> dict[str, int]:
    if divisor not in replay.factors:
        raise ValueError("divisor unsupported by the worker")
    result = {}
    for key in groups:
        if key not in replay.groups:
            raise ValueError(f"group is not part of the replay: {key}")
        raw = replay.groups[key].delta
        value, remainder = divmod(raw, divisor)
        if remainder:
            raise ValueError(f"group cannot be scaled in exact units: {key}")
        result[key] = value
    return result


def compose(replay: Replay, raw_groups: list, divisor: int, delivery: str) -> Handoff:
    groups = parse_groups(raw_groups)
    divisor = integer(divisor, "divisor", 1, 256)
    payload = delta_for(replay, groups, divisor)
    return Handoff(replay.name, replay.checkpoint, replay.step, identifier(delivery, "delivery"), groups, divisor, payload)


def validate(replay: Replay, plan: Handoff) -> None:
    if (plan.replay, plan.checkpoint, plan.step) != (replay.name, replay.checkpoint, replay.step):
        raise ValueError("handoff disagrees with replay scope")
    if plan.delta != delta_for(replay, plan.groups, plan.divisor):
        raise ValueError("handoff changes the staged update")


def representable(replay: Replay, groups: tuple[str, ...]) -> tuple[int, ...]:
    if any(group not in replay.groups for group in groups):
        raise ValueError("selected groups must be staged")
    return tuple(divisor for divisor in replay.factors
                 if all(replay.groups[group].delta % divisor == 0 for group in groups))


def divisor_report(replay: Replay) -> list[dict]:
    matrix = []
    for divisor in replay.factors:
        exact = []
        blocked = []
        for group, info in sorted(replay.groups.items()):
            if info.delta % divisor == 0:
                exact.append(group)
            else:
                blocked.append(group)
        matrix.append({"divisor": divisor, "exact": exact, "non_integral": blocked})
    return matrix


def projection(plan: Handoff, current: dict) -> dict:
    if not isinstance(current, dict) or not plan.delta.keys() <= current.keys():
        raise ValueError("projection requires a starting weight for each selected group")
    predicted = {}
    for group, delta in plan.delta.items():
        original = integer(current[group], "starting weight")
        predicted[group] = {
            "before": original,
            "delta": delta,
            "after": integer(original + delta, "projected weight"),
        }
    return predicted
