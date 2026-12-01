import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
CALCULATE_PY = SCRIPTS_DIR / "calculate.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CALCULATE_PY), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class CalculateCliTests(unittest.TestCase):
    def test_cp_and_stats_commands(self):
        cp_proc = run_cli(
            "cp",
            "--base-attack", "223",
            "--base-defense", "173",
            "--base-stamina", "186",
            "--iv-attack", "15",
            "--iv-defense", "15",
            "--iv-stamina", "15",
            "--level", "40",
        )
        self.assertEqual(cp_proc.returncode, 0, cp_proc.stderr)
        cp_data = json.loads(cp_proc.stdout)
        self.assertEqual(cp_data["operation"], "cp")
        self.assertEqual(cp_data["result"]["cp"], 2889)

        stats_proc = run_cli(
            "stats",
            "--base-attack", "112",
            "--base-defense", "152",
            "--base-stamina", "225",
            "--iv-attack", "0",
            "--iv-defense", "15",
            "--iv-stamina", "15",
            "--level", "45.5",
        )
        self.assertEqual(stats_proc.returncode, 0, stats_proc.stderr)
        stats_data = json.loads(stats_proc.stdout)
        self.assertEqual(stats_data["operation"], "stats")
        self.assertEqual(stats_data["result"]["hp"], 196)

    def test_league_command(self):
        proc = run_cli(
            "league",
            "--base-attack", "112",
            "--base-defense", "152",
            "--base-stamina", "225",
            "--iv-attack", "0",
            "--iv-defense", "15",
            "--iv-stamina", "15",
            "--cap", "1500",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["result"]["level"], 45.5)
        self.assertEqual(data["result"]["cp"], 1499)
        self.assertEqual(data["result"]["headroom"], 1)

    def test_iv_rank_eligible_and_ineligible_outputs(self):
        eligible = run_cli(
            "iv-rank",
            "--base-attack", "112",
            "--base-defense", "152",
            "--base-stamina", "225",
            "--iv-attack", "15",
            "--iv-defense", "15",
            "--iv-stamina", "15",
            "--cap", "1500",
        )
        self.assertEqual(eligible.returncode, 0, eligible.stderr)
        data = json.loads(eligible.stdout)
        result = data["result"]
        self.assertTrue(result["eligible"])
        self.assertGreater(result["rank"], 1)
        self.assertEqual(result["rank_one"]["ivs"], {"attack": 0, "defense": 15, "stamina": 15})
        self.assertLess(result["delta_from_rank_one"]["stat_product"], 0.0)

        outside = run_cli(
            "iv-rank",
            "--base-attack", "112",
            "--base-defense", "152",
            "--base-stamina", "225",
            "--iv-attack", "0",
            "--iv-defense", "15",
            "--iv-stamina", "15",
            "--cap", "1500",
            "--iv-floor", "10",
        )
        self.assertEqual(outside.returncode, 0, outside.stderr)
        outside_result = json.loads(outside.stdout)["result"]
        self.assertFalse(outside_result["eligible"])
        self.assertEqual(outside_result["reason"], "ivs_outside_pool")

        over_cap = run_cli(
            "iv-rank",
            "--base-attack", "400",
            "--base-defense", "400",
            "--base-stamina", "400",
            "--iv-attack", "15",
            "--iv-defense", "15",
            "--iv-stamina", "15",
            "--cap", "500",
            "--min-level", "50",
            "--max-level", "50",
        )
        self.assertEqual(over_cap.returncode, 0, over_cap.stderr)
        over_result = json.loads(over_cap.stdout)["result"]
        self.assertFalse(over_result["eligible"])
        self.assertEqual(over_result["reason"], "exceeds_cap_at_min_level")

    def test_iv_search_includes_global_rank_and_pool_context(self):
        proc = run_cli(
            "iv-search",
            "--base-attack", "112",
            "--base-defense", "152",
            "--base-stamina", "225",
            "--cap", "1500",
            "--attack-min", "0",
            "--attack-max", "2",
            "--defense-min", "14",
            "--defense-max", "15",
            "--stamina-min", "14",
            "--stamina-max", "15",
            "--top", "3",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        summary = data["result"]["summary"]
        self.assertEqual(summary["candidate_count"], 12)
        self.assertEqual(summary["pool_candidate_count"], 4096)
        self.assertEqual(summary["global_rank_best"], 1)
        self.assertEqual(len(data["result"]["top"]), 3)
        self.assertEqual(data["result"]["top"][0]["global_rank"], 1)
        self.assertAlmostEqual(data["result"]["top"][0]["stat_product_percent"], 100.0)

    def test_powerup_cost_command(self):
        proc = run_cli(
            "powerup-cost",
            "--start-level", "1",
            "--target-level", "50",
            "--form", "purified",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)["result"]
        self.assertEqual(result["stardust"], 468000)
        self.assertEqual(result["candy"], 294)
        self.assertEqual(result["candy_xl"], 272)

    def test_showcase_score_displayed_zero_weight_and_exact_mode(self):
        displayed = run_cli(
            "showcase-score",
            "--height", "0.30",
            "--weight", "0.00",
            "--mean-height", "0.30",
            "--mean-weight", "0.10",
            "--xxl-class", "1.75",
            "--iv-sum", "30",
            "--xxl-status", "no",
            "--measurement-mode", "displayed",
        )
        self.assertEqual(displayed.returncode, 0, displayed.stderr)
        d_data = json.loads(displayed.stdout)
        self.assertEqual(d_data["inputs"]["weight_kg"], 0.0)
        self.assertEqual(d_data["result"]["weight_interval_kg"], [0.0, 0.005])
        self.assertEqual(d_data["result"]["minimum"]["weight_points"], 0.0)

        exact = run_cli(
            "showcase-score",
            "--height", "1.75",
            "--weight", "2.25",
            "--mean-height", "1.0",
            "--mean-weight", "1.0",
            "--xxl-class", "1.75",
            "--iv-sum", "45",
            "--xxl-status", "yes",
            "--measurement-mode", "exact",
        )
        self.assertEqual(exact.returncode, 0, exact.stderr)
        e_data = json.loads(exact.stdout)
        self.assertAlmostEqual(e_data["result"]["total"], 1178.0)

    def test_errors_emit_structured_json_for_domain_and_argument_failures(self):
        domain_err = run_cli(
            "powerup-cost",
            "--start-level", "20",
            "--target-level", "25",
            "--form", "shadow",
            "--lucky",
        )
        self.assertEqual(domain_err.returncode, 2)
        self.assertEqual(domain_err.stdout, "")
        domain_payload = json.loads(domain_err.stderr)
        self.assertEqual(domain_payload["error"], "ValueError")
        self.assertIn("Shadow", domain_payload["message"])

        arg_err = run_cli("cp", "--base-attack", "100")
        self.assertEqual(arg_err.returncode, 2)
        self.assertEqual(arg_err.stdout, "")
        arg_payload = json.loads(arg_err.stderr)
        self.assertEqual(arg_payload["error"], "ArgumentError")
        self.assertIn("required", arg_payload["message"])


if __name__ == "__main__":
    unittest.main()
