"""Stat-product IV ranking under an arbitrary CP cap."""

from __future__ import annotations

from itertools import product
from numbers import Real

from .league import find_league_endpoint
from .shared.constants import IV_MAX, IV_MIN
from .shared.models import (
    BaseStats,
    IVRankEntry,
    IVRankEvaluation,
    IVSearchCandidate,
    IVSearchResult,
    IVSearchSummary,
    IVs,
    LeagueEndpoint,
    StatDelta,
)


def _validate_iv_bound(name: str, value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")
    if not IV_MIN <= value <= IV_MAX:
        raise ValueError(f"{name} must be between {IV_MIN} and {IV_MAX}")
    return value


def _validate_search_range(
    name: str,
    low: int,
    high: int,
    pool_floor: int,
    pool_ceiling: int,
) -> tuple[int, int]:
    low_val = _validate_iv_bound(f"{name}_min", low)
    high_val = _validate_iv_bound(f"{name}_max", high)
    if low_val > high_val:
        raise ValueError(
            f"{name} range must satisfy {IV_MIN} <= min <= max <= {IV_MAX}"
        )
    if low_val < pool_floor or high_val > pool_ceiling:
        raise ValueError(
            f"{name} range [{low_val}, {high_val}] must fall within "
            f"the IV pool [{pool_floor}, {pool_ceiling}]"
        )
    return low_val, high_val


def _ranking_key(item: tuple[IVs, LeagueEndpoint]) -> tuple[float, ...]:
    ivs, endpoint = item
    stats = endpoint.stats
    # Stat product is authoritative. Remaining fields only make exact ties
    # deterministic; they do not alter non-tied stat-product ordering.
    return (
        -stats.stat_product,
        -stats.defense,
        -stats.hp,
        -stats.attack,
        -endpoint.level,
        ivs.attack,
        -ivs.defense,
        -ivs.stamina,
    )


def rank_all_iv_spreads(
    base_stats: BaseStats,
    cap: int,
    *,
    min_level: Real = 1.0,
    max_level: Real = 50.0,
    iv_floor: int = 0,
    iv_ceiling: int = 15,
) -> tuple[IVRankEntry, ...]:
    """Rank every IV spread in the requested uniform IV range by stat product.

    Ranking is 1-based. Exact stat-product ties are made deterministic by bulk,
    Attack, level, then IV values. Percentile maps rank 1 to 100 and the final
    candidate to 0. stat_product_percent is relative to the rank-1 result.
    """
    floor = _validate_iv_bound("iv_floor", iv_floor)
    ceiling = _validate_iv_bound("iv_ceiling", iv_ceiling)
    if ceiling < floor:
        raise ValueError("iv_ceiling must be greater than or equal to iv_floor")

    candidates: list[tuple[IVs, LeagueEndpoint]] = []
    for attack, defense, stamina in product(range(floor, ceiling + 1), repeat=3):
        ivs = IVs(attack, defense, stamina)
        endpoint = find_league_endpoint(
            base_stats,
            ivs,
            cap,
            min_level=min_level,
            max_level=max_level,
        )
        if endpoint is not None:
            candidates.append((ivs, endpoint))

    candidates.sort(key=_ranking_key)
    if not candidates:
        return ()

    count = len(candidates)
    best_stat_product = candidates[0][1].stats.stat_product
    results: list[IVRankEntry] = []
    for index, (ivs, endpoint) in enumerate(candidates, start=1):
        percentile = 100.0 if count == 1 else 100.0 * (count - index) / (count - 1)
        stat_product_percent = 100.0 * endpoint.stats.stat_product / best_stat_product
        results.append(
            IVRankEntry(
                ivs=ivs,
                rank=index,
                percentile=percentile,
                candidate_count=count,
                stat_product_percent=stat_product_percent,
                endpoint=endpoint,
            )
        )
    return tuple(results)


def rank_iv_spread(
    base_stats: BaseStats,
    ivs: IVs,
    cap: int,
    *,
    min_level: Real = 1.0,
    max_level: Real = 50.0,
    iv_floor: int = 0,
    iv_ceiling: int = 15,
) -> IVRankEntry | None:
    """Return the rank entry for one IV spread within the requested IV pool.

    Returns None if the IVs are outside the requested pool or cannot fit the cap
    at min_level.
    """
    floor = _validate_iv_bound("iv_floor", iv_floor)
    ceiling = _validate_iv_bound("iv_ceiling", iv_ceiling)
    if ceiling < floor:
        raise ValueError("iv_ceiling must be greater than or equal to iv_floor")
    if not (
        floor <= ivs.attack <= ceiling
        and floor <= ivs.defense <= ceiling
        and floor <= ivs.stamina <= ceiling
    ):
        return None

    for entry in rank_all_iv_spreads(
        base_stats,
        cap,
        min_level=min_level,
        max_level=max_level,
        iv_floor=floor,
        iv_ceiling=ceiling,
    ):
        if entry.ivs == ivs:
            return entry
    return None


def _delta_from_rank_one(entry: IVRankEntry, rank_one: IVRankEntry) -> StatDelta:
    stats = entry.endpoint.stats
    top_stats = rank_one.endpoint.stats
    return StatDelta(
        attack=stats.attack - top_stats.attack,
        defense=stats.defense - top_stats.defense,
        stamina=stats.stamina - top_stats.stamina,
        hp=stats.hp - top_stats.hp,
        stat_product=stats.stat_product - top_stats.stat_product,
        stat_product_percent=entry.stat_product_percent - rank_one.stat_product_percent,
    )


def evaluate_iv_spread(
    base_stats: BaseStats,
    ivs: IVs,
    cap: int,
    *,
    min_level: Real = 1.0,
    max_level: Real = 50.0,
    iv_floor: int = 0,
    iv_ceiling: int = 15,
) -> IVRankEvaluation:
    """Evaluate one IV spread with Rank-1 comparison and explicit ineligibility reason."""
    floor = _validate_iv_bound("iv_floor", iv_floor)
    ceiling = _validate_iv_bound("iv_ceiling", iv_ceiling)
    if ceiling < floor:
        raise ValueError("iv_ceiling must be greater than or equal to iv_floor")

    if not (
        floor <= ivs.attack <= ceiling
        and floor <= ivs.defense <= ceiling
        and floor <= ivs.stamina <= ceiling
    ):
        # Validate cap and level bounds even when IVs fall outside the pool.
        find_league_endpoint(
            base_stats,
            ivs,
            cap,
            min_level=min_level,
            max_level=max_level,
        )
        return IVRankEvaluation(
            eligible=False,
            reason="ivs_outside_pool",
            message=(
                f"IVs {ivs.attack}/{ivs.defense}/{ivs.stamina} fall outside "
                f"the requested IV pool [{floor}, {ceiling}]"
            ),
        )

    rankings = rank_all_iv_spreads(
        base_stats,
        cap,
        min_level=min_level,
        max_level=max_level,
        iv_floor=floor,
        iv_ceiling=ceiling,
    )
    rank_one = rankings[0] if rankings else None
    for entry in rankings:
        if entry.ivs == ivs:
            assert rank_one is not None
            return IVRankEvaluation(
                eligible=True,
                entry=entry,
                rank_one=rank_one,
                delta_from_rank_one=_delta_from_rank_one(entry, rank_one),
            )

    return IVRankEvaluation(
        eligible=False,
        reason="exceeds_cap_at_min_level",
        message=(
            f"IVs {ivs.attack}/{ivs.defense}/{ivs.stamina} exceed CP cap {cap} "
            f"even at min_level {min_level:g}"
        ),
        rank_one=rank_one,
    )


def search_iv_spreads(
    base_stats: BaseStats,
    cap: int,
    *,
    min_level: Real = 1.0,
    max_level: Real = 50.0,
    iv_floor: int = 0,
    iv_ceiling: int = 15,
    attack_min: int | None = None,
    attack_max: int | None = None,
    defense_min: int | None = None,
    defense_max: int | None = None,
    stamina_min: int | None = None,
    stamina_max: int | None = None,
    top: int = 10,
) -> IVSearchResult:
    """Exhaustively enumerate a bounded IV box using the canonical ranking order.

    Candidates are filtered from the ranked reference pool [iv_floor, iv_ceiling],
    so every result preserves exact global rank and stat_product_percent without
    duplicating the tie-breaking sort key.
    """
    floor = _validate_iv_bound("iv_floor", iv_floor)
    ceiling = _validate_iv_bound("iv_ceiling", iv_ceiling)
    if ceiling < floor:
        raise ValueError("iv_ceiling must be greater than or equal to iv_floor")
    if isinstance(top, bool) or not isinstance(top, int) or top < 0:
        raise ValueError("top must be a nonnegative integer")

    atk_low, atk_high = _validate_search_range(
        "attack",
        floor if attack_min is None else attack_min,
        ceiling if attack_max is None else attack_max,
        floor,
        ceiling,
    )
    def_low, def_high = _validate_search_range(
        "defense",
        floor if defense_min is None else defense_min,
        ceiling if defense_max is None else defense_max,
        floor,
        ceiling,
    )
    sta_low, sta_high = _validate_search_range(
        "stamina",
        floor if stamina_min is None else stamina_min,
        ceiling if stamina_max is None else stamina_max,
        floor,
        ceiling,
    )

    pool = rank_all_iv_spreads(
        base_stats,
        cap,
        min_level=min_level,
        max_level=max_level,
        iv_floor=floor,
        iv_ceiling=ceiling,
    )
    pool_rank_one = pool[0] if pool else None

    matches: list[IVSearchCandidate] = []
    for entry in pool:
        ivs = entry.ivs
        if (
            atk_low <= ivs.attack <= atk_high
            and def_low <= ivs.defense <= def_high
            and sta_low <= ivs.stamina <= sta_high
        ):
            matches.append(
                IVSearchCandidate(
                    search_rank=len(matches) + 1,
                    global_rank=entry.rank,
                    percentile=entry.percentile,
                    stat_product_percent=entry.stat_product_percent,
                    ivs=ivs,
                    endpoint=entry.endpoint,
                )
            )

    if not matches:
        summary = IVSearchSummary(
            candidate_count=0,
            pool_candidate_count=len(pool),
            pool_rank_one=pool_rank_one,
        )
        return IVSearchResult(summary=summary, top=())

    stat_products = [item.endpoint.stats.stat_product for item in matches]
    stat_product_percents = [item.stat_product_percent for item in matches]
    cps = [item.endpoint.cp for item in matches]
    levels = [item.endpoint.level for item in matches]
    summary = IVSearchSummary(
        candidate_count=len(matches),
        pool_candidate_count=len(pool),
        pool_rank_one=pool_rank_one,
        stat_product_min=min(stat_products),
        stat_product_max=max(stat_products),
        stat_product_percent_min=min(stat_product_percents),
        stat_product_percent_max=max(stat_product_percents),
        global_rank_best=matches[0].global_rank,
        global_rank_worst=matches[-1].global_rank,
        cp_min=min(cps),
        cp_max=max(cps),
        level_min=min(levels),
        level_max=max(levels),
        best=matches[0],
        worst=matches[-1],
    )
    return IVSearchResult(
        summary=summary,
        top=tuple(matches[:top]) if top else (),
    )
