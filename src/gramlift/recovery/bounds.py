from ..meter.contracts import Energy
from ..schedule.contracts import Replay


def scaled_upper(energy: Energy, divisor: int) -> int:
    """Safe integer upper bound on the scaled squared norm: E / divisor**2.

    ceil(E_ub / d**2) is an integer upper bound for the real value E/d**2.
    """
    scale = divisor * divisor
    value, remainder = divmod(energy.upper_bound, scale)
    return value + (1 if remainder else 0)


def scaled_lower(energy: Energy, divisor: int) -> int:
    """Integer lower bound on the scaled squared norm: floor(E_lb / d**2)."""
    return energy.lower_bound // (divisor * divisor)


def representable(replay: Replay, group: str, divisor: int) -> bool:
    return replay.groups[group].delta % divisor == 0
