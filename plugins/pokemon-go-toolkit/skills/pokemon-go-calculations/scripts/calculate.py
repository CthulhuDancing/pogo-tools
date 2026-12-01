#!/usr/bin/env python3
"""Stable CLI dispatcher for deterministic Pokemon GO calculations."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, is_dataclass
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any, NoReturn

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from pogo_calc import (  # noqa: E402
    BaseStats,
    IVs,
    PowerUpForm,
    calculate_at_level,
    calculate_displayed_showcase_range,
    calculate_effective_stats,
    calculate_power_up_cost,
    calculate_showcase_score,
    evaluate_iv_spread,
    find_league_endpoint,
    search_iv_spreads,
)


class _JsonArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that emits structured JSON errors to stderr."""

    def error(self, message: str) -> NoReturn:
        print(
            json.dumps({"error": "ArgumentError", "message": message}),
            file=sys.stderr,
        )
        raise SystemExit(2)


def _jsonable(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return {key: _jsonable(item) for key, item in asdict(value).items()}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, tuple):
        return [_jsonable(item) for item in value]
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def _base_stats(args: argparse.Namespace) -> BaseStats:
    return BaseStats(args.base_attack, args.base_defense, args.base_stamina)


def _ivs(args: argparse.Namespace) -> IVs:
    return IVs(args.iv_attack, args.iv_defense, args.iv_stamina)


def _common_stats(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--base-attack", type=int, required=True)
    parser.add_argument("--base-defense", type=int, required=True)
    parser.add_argument("--base-stamina", type=int, required=True)


def _common_ivs(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--iv-attack", type=int, required=True)
    parser.add_argument("--iv-defense", type=int, required=True)
    parser.add_argument("--iv-stamina", type=int, required=True)


def _common_cap(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--cap", type=int, required=True)
    parser.add_argument("--min-level", type=float, default=1.0)
    parser.add_argument("--max-level", type=float, default=50.0)


def _result(operation: str, inputs: dict[str, Any], result: Any) -> dict[str, Any]:
    return {"operation": operation, "inputs": inputs, "result": _jsonable(result)}


def cmd_cp(args: argparse.Namespace) -> dict[str, Any]:
    base = _base_stats(args)
    ivs = _ivs(args)
    calc = calculate_at_level(base, ivs, args.level)
    return _result(
        "cp",
        {"base_stats": asdict(base), "ivs": asdict(ivs), "level": args.level},
        {"level": calc.level, "cpm": calc.cpm, "cp": calc.cp},
    )


def cmd_stats(args: argparse.Namespace) -> dict[str, Any]:
    base = _base_stats(args)
    ivs = _ivs(args)
    stats = calculate_effective_stats(base, ivs, args.level)
    return _result(
        "stats",
        {"base_stats": asdict(base), "ivs": asdict(ivs), "level": args.level},
        stats,
    )


def cmd_league(args: argparse.Namespace) -> dict[str, Any]:
    base = _base_stats(args)
    ivs = _ivs(args)
    endpoint = find_league_endpoint(
        base,
        ivs,
        args.cap,
        min_level=args.min_level,
        max_level=args.max_level,
    )
    return _result(
        "league",
        {
            "base_stats": asdict(base),
            "ivs": asdict(ivs),
            "cap": args.cap,
            "min_level": args.min_level,
            "max_level": args.max_level,
        },
        endpoint,
    )


def cmd_iv_rank(args: argparse.Namespace) -> dict[str, Any]:
    base = _base_stats(args)
    ivs = _ivs(args)
    evaluation = evaluate_iv_spread(
        base,
        ivs,
        args.cap,
        min_level=args.min_level,
        max_level=args.max_level,
        iv_floor=args.iv_floor,
        iv_ceiling=args.iv_ceiling,
    )
    if evaluation.eligible:
        assert evaluation.entry is not None
        payload: dict[str, Any] = {
            "eligible": True,
            **_jsonable(evaluation.entry),
            "rank_one": evaluation.rank_one,
            "delta_from_rank_one": evaluation.delta_from_rank_one,
        }
    else:
        payload = {
            "eligible": False,
            "reason": evaluation.reason,
            "message": evaluation.message,
            "rank_one": evaluation.rank_one,
        }
    return _result(
        "iv-rank",
        {
            "base_stats": asdict(base),
            "ivs": asdict(ivs),
            "cap": args.cap,
            "min_level": args.min_level,
            "max_level": args.max_level,
            "iv_floor": args.iv_floor,
            "iv_ceiling": args.iv_ceiling,
        },
        payload,
    )


def cmd_iv_search(args: argparse.Namespace) -> dict[str, Any]:
    base = _base_stats(args)
    attack_min = args.iv_floor if args.attack_min is None else args.attack_min
    attack_max = args.iv_ceiling if args.attack_max is None else args.attack_max
    defense_min = args.iv_floor if args.defense_min is None else args.defense_min
    defense_max = args.iv_ceiling if args.defense_max is None else args.defense_max
    stamina_min = args.iv_floor if args.stamina_min is None else args.stamina_min
    stamina_max = args.iv_ceiling if args.stamina_max is None else args.stamina_max

    search_result = search_iv_spreads(
        base,
        args.cap,
        min_level=args.min_level,
        max_level=args.max_level,
        iv_floor=args.iv_floor,
        iv_ceiling=args.iv_ceiling,
        attack_min=attack_min,
        attack_max=attack_max,
        defense_min=defense_min,
        defense_max=defense_max,
        stamina_min=stamina_min,
        stamina_max=stamina_max,
        top=args.top,
    )
    return _result(
        "iv-search",
        {
            "base_stats": asdict(base),
            "cap": args.cap,
            "min_level": args.min_level,
            "max_level": args.max_level,
            "iv_floor": args.iv_floor,
            "iv_ceiling": args.iv_ceiling,
            "attack_range": [attack_min, attack_max],
            "defense_range": [defense_min, defense_max],
            "stamina_range": [stamina_min, stamina_max],
        },
        search_result,
    )


def cmd_powerup_cost(args: argparse.Namespace) -> dict[str, Any]:
    result = calculate_power_up_cost(
        args.start_level,
        args.target_level,
        form=PowerUpForm(args.form),
        lucky=args.lucky,
    )
    return _result(
        "powerup-cost",
        {
            "start_level": args.start_level,
            "target_level": args.target_level,
            "form": args.form,
            "lucky": args.lucky,
        },
        result,
    )


def cmd_showcase_score(args: argparse.Namespace) -> dict[str, Any]:
    is_xxl = args.xxl_status == "yes"
    common = {
        "mean_height_m": args.mean_height,
        "mean_weight_kg": args.mean_weight,
        "xxl_height_class": args.xxl_class,
        "iv_sum": args.iv_sum,
        "is_xxl": is_xxl,
    }
    if args.measurement_mode == "exact":
        result = calculate_showcase_score(
            height_m=args.height,
            weight_kg=args.weight,
            **common,
        )
    else:
        result = calculate_displayed_showcase_range(
            displayed_height_m=args.height,
            displayed_weight_kg=args.weight,
            height_resolution_m=args.height_resolution,
            weight_resolution_kg=args.weight_resolution,
            **common,
        )
    return _result(
        "showcase-score",
        {
            "height_m": float(Decimal(args.height)),
            "weight_kg": float(Decimal(args.weight)),
            "mean_height_m": float(Decimal(args.mean_height)),
            "mean_weight_kg": float(Decimal(args.mean_weight)),
            "xxl_height_class": float(Decimal(args.xxl_class)),
            "iv_sum": args.iv_sum,
            "is_xxl": is_xxl,
            "measurement_mode": args.measurement_mode,
            "height_resolution_m": (
                float(Decimal(args.height_resolution))
                if args.measurement_mode == "displayed"
                else None
            ),
            "weight_resolution_kg": (
                float(Decimal(args.weight_resolution))
                if args.measurement_mode == "displayed"
                else None
            ),
        },
        result,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = _JsonArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    cp = sub.add_parser("cp")
    _common_stats(cp)
    _common_ivs(cp)
    cp.add_argument("--level", type=float, required=True)
    cp.set_defaults(func=cmd_cp)

    stats = sub.add_parser("stats")
    _common_stats(stats)
    _common_ivs(stats)
    stats.add_argument("--level", type=float, required=True)
    stats.set_defaults(func=cmd_stats)

    league = sub.add_parser("league")
    _common_stats(league)
    _common_ivs(league)
    _common_cap(league)
    league.set_defaults(func=cmd_league)

    rank = sub.add_parser("iv-rank")
    _common_stats(rank)
    _common_ivs(rank)
    _common_cap(rank)
    rank.add_argument("--iv-floor", type=int, default=0)
    rank.add_argument("--iv-ceiling", type=int, default=15)
    rank.set_defaults(func=cmd_iv_rank)

    search = sub.add_parser("iv-search")
    _common_stats(search)
    _common_cap(search)
    search.add_argument("--iv-floor", type=int, default=0)
    search.add_argument("--iv-ceiling", type=int, default=15)
    search.add_argument("--attack-min", type=int, default=None)
    search.add_argument("--attack-max", type=int, default=None)
    search.add_argument("--defense-min", type=int, default=None)
    search.add_argument("--defense-max", type=int, default=None)
    search.add_argument("--stamina-min", type=int, default=None)
    search.add_argument("--stamina-max", type=int, default=None)
    search.add_argument("--top", type=int, default=10)
    search.set_defaults(func=cmd_iv_search)

    cost = sub.add_parser("powerup-cost")
    cost.add_argument("--start-level", type=float, required=True)
    cost.add_argument("--target-level", type=float, required=True)
    cost.add_argument(
        "--form",
        choices=[member.value for member in PowerUpForm],
        default=PowerUpForm.NORMAL.value,
    )
    cost.add_argument("--lucky", action="store_true")
    cost.set_defaults(func=cmd_powerup_cost)

    showcase = sub.add_parser("showcase-score")
    showcase.add_argument("--height", type=str, required=True)
    showcase.add_argument("--weight", type=str, required=True)
    showcase.add_argument("--mean-height", type=str, required=True)
    showcase.add_argument("--mean-weight", type=str, required=True)
    showcase.add_argument("--xxl-class", type=str, required=True)
    showcase.add_argument("--iv-sum", type=int, required=True)
    showcase.add_argument(
        "--measurement-mode",
        choices=["displayed", "exact"],
        default="displayed",
    )
    showcase.add_argument("--height-resolution", type=str, default="0.01")
    showcase.add_argument("--weight-resolution", type=str, default="0.01")
    showcase.add_argument(
        "--xxl-status",
        choices=["yes", "no"],
        required=True,
        help="Use the specimen's in-game XXL classification; do not infer from rounded height.",
    )
    showcase.set_defaults(func=cmd_showcase_score)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        payload = args.func(args)
    except (TypeError, ValueError) as exc:
        print(
            json.dumps({"error": type(exc).__name__, "message": str(exc)}),
            file=sys.stderr,
        )
        return 2
    print(json.dumps(_jsonable(payload), sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
