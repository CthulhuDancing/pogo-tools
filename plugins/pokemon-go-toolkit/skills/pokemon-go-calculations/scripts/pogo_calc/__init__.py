"""Deterministic Pokemon GO calculation primitives."""

from .cp import calculate_at_level, calculate_cp
from .iv_rank import (
    evaluate_iv_spread,
    rank_all_iv_spreads,
    rank_iv_spread,
    search_iv_spreads,
)
from .league import find_league_endpoint, fits_cp_cap, is_level_eligible
from .powerup_cost import calculate_power_up_cost, power_up_step_cost
from .stats import calculate_effective_stats
from .showcase import calculate_displayed_showcase_range, calculate_showcase_score
from .shared.models import (
    BaseStats,
    IVRankEvaluation,
    IVSearchCandidate,
    IVSearchResult,
    IVSearchSummary,
    IVs,
    PowerUpForm,
    StatDelta,
)

__all__ = [
    "BaseStats",
    "IVRankEvaluation",
    "IVSearchCandidate",
    "IVSearchResult",
    "IVSearchSummary",
    "IVs",
    "PowerUpForm",
    "StatDelta",
    "calculate_at_level",
    "calculate_cp",
    "calculate_effective_stats",
    "calculate_power_up_cost",
    "calculate_displayed_showcase_range",
    "calculate_showcase_score",
    "evaluate_iv_spread",
    "find_league_endpoint",
    "fits_cp_cap",
    "is_level_eligible",
    "power_up_step_cost",
    "rank_all_iv_spreads",
    "rank_iv_spread",
    "search_iv_spreads",
]
