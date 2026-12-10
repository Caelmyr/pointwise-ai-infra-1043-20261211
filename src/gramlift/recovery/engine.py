from dataclasses import dataclass

from ..meter.contracts import Energy
from ..schedule.contracts import Replay
from .bounds import representable, scaled_lower, scaled_upper


POLICY = (
    "default recovery covers the maximum number of groups that share one worker "
    "factor and are provably safe at that factor; ties keep the smallest divisor so "
    "the provably safe groups retain the largest possible magnitude"
)


@dataclass(frozen=True)
class GroupVerdict:
    group: str
    divisor: int
    exact_scaled_energy: int | None
    scaled_upper_bound: int
    scaled_lower_bound: int
    representable: bool
    safe: bool
    reason: str

    def record(self) -> dict:
        return {
            "group": self.group,
            "divisor": self.divisor,
            "exact_scaled_energy": self.exact_scaled_energy,
            "scaled_upper_bound": self.scaled_upper_bound,
            "scaled_lower_bound": self.scaled_lower_bound,
            "representable": self.representable,
            "safe": self.safe,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class TierOption:
    divisor: int
    groups: tuple[str, ...]
    rejected: tuple[GroupVerdict, ...]

    def record(self) -> dict:
        return {"divisor": self.divisor, "groups": list(self.groups),
                "rejected": [verdict.record() for verdict in self.rejected]}


@dataclass(frozen=True)
class RecoveryDecision:
    replay: str
    checkpoint: str
    step: int
    limit: int
    policy: str
    options: tuple[TierOption, ...]
    divisor: int
    groups: tuple[str, ...]
    verdicts: tuple[GroupVerdict, ...]

    def record(self) -> dict:
        return {
            "replay": self.replay,
            "checkpoint": self.checkpoint,
            "step": self.step,
            "limit": self.limit,
            "policy": self.policy,
            "options": [option.record() for option in self.options],
            "divisor": self.divisor,
            "groups": list(self.groups),
            "verdicts": [verdict.record() for verdict in self.verdicts],
        }


def _verdict(replay: Replay, energy: Energy, divisor: int) -> GroupVerdict:
    integral = representable(replay, energy.group, divisor)
    upper = scaled_upper(energy, divisor)
    lower = scaled_lower(energy, divisor)
    exact = None
    if energy.combined is not None:
        exact, remainder = divmod(energy.combined, divisor * divisor)
        assert remainder == 0
    safe = upper <= replay.limit
    if not integral:
        reason = "delta is not an integer update at this factor"
    elif safe:
        if energy.combined is not None:
            reason = f"exact scaled energy {exact} is within limit {replay.limit}"
        else:
            reason = (f"safe upper bound {upper} on the scaled energy is within "
                      f"limit {replay.limit} despite incomplete evidence")
    else:
        if energy.combined is not None:
            reason = f"exact scaled energy {exact} exceeds limit {replay.limit}"
        elif lower > replay.limit:
            reason = f"scaled lower bound {lower} already exceeds limit {replay.limit}"
        else:
            reason = (f"cannot prove safety: scaled energy lies in [{lower}, {upper}] "
                      f"across limit {replay.limit}")
    return GroupVerdict(energy.group, divisor, exact, upper, lower, integral, safe, reason)


def decide(replay: Replay, energies: tuple[Energy, ...]) -> RecoveryDecision:
    """Pick the default compliant recovery update from the energy diagnostic.

    A group is eligible at a worker factor only when its integer delta survives
    the factor and current evidence proves the scaled squared norm stays within
    the limit. Groups whose exact norm is missing may still be eligible through
    a proven safe upper bound.
    """
    by_group = {row.group: row for row in energies}
    options = []
    for divisor in replay.factors:
        verdicts = tuple(_verdict(replay, by_group[name], divisor)
                         for name in sorted(replay.groups))
        chosen = tuple(verdict.group for verdict in verdicts
                       if verdict.representable and verdict.safe)
        options.append(TierOption(divisor, chosen, tuple(
            verdict for verdict in verdicts if verdict.group not in chosen)))
    if not any(option.groups for option in options):
        raise ValueError("no factor yields a provably safe update; recovery cannot write weights")
    # Maximum coverage first, then smallest divisor to preserve magnitude.
    best = max(options, key=lambda option: (len(option.groups), -option.divisor))
    selected_verdicts = tuple(
        _verdict(replay, by_group[name], best.divisor) for name in best.groups
    )
    return RecoveryDecision(
        replay.name, replay.checkpoint, replay.step, replay.limit, POLICY,
        tuple(options), best.divisor, best.groups, selected_verdicts,
    )
