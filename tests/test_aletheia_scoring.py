import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = (
    Path(__file__).resolve().parents[1] / ".agents" / "skills" / "aletheia" / "scripts"
)
sys.path.insert(0, str(SCRIPT_DIR))

import score

LANDSCAPE = {
    "domain_risk_level": "high",
    "stakeholders": [
        {
            "name": "Sugar Association",
            "type": "industry",
            "key_organizations": ["Sugar Association"],
        },
    ],
}


def source_a():
    return {
        "id": "a",
        "title": "Source A",
        "funders": ["NIH"],
        "methodology_type": "RCT",
        "sample_size": 2400,
        "pre_registered": True,
        "replication_status": "replicated_independent",
        "retraction_status": "clean",
        "journal_name": "Journal of Example Medicine",
        "impact_factor": 24,
        "p_value": 0.01,
    }


def source_b():
    return {
        "id": "b",
        "title": "Source B",
        "funders": ["Sugar Association"],
        "methodology_type": "cohort",
        "sample_size": 40,
        "pre_registered": False,
        "replication_status": "not_attempted",
        "retraction_status": "clean",
        "journal_name": "Example Journal",
        "impact_factor": 3.0,
        "p_value": 0.048,
    }


class ScoringTests(unittest.TestCase):
    def run_score(self, sources, landscape=LANDSCAPE, provenance=None):
        return score.score_catalog({"sources": sources}, landscape, provenance)

    def test_original_source_a_arithmetic(self):
        scores, patterns = self.run_score([source_a()])
        item = scores["scored_sources"][0]
        self.assertEqual(
            item["scores"],
            {
                "independence": 0.8,
                "methodology": 0.95,
                "replication": 1.0,
                "journal_quality": 0.9,
                "composite_reliability": 0.9,
            },
        )
        self.assertEqual(item["red_flags"], [])
        self.assertEqual(
            item["green_flags"],
            [
                "highly_independent",
                "pre_registered",
                "strong_methodology",
                "top_tier_journal",
            ],
        )
        self.assertEqual(patterns["pattern_count"], 0)

    def test_original_source_b_arithmetic(self):
        scores, _ = self.run_score([source_b()])
        item = scores["scored_sources"][0]
        self.assertEqual(
            item["scores"],
            {
                "independence": 0.2,
                "methodology": 0.6,
                "replication": 0.5,
                "journal_quality": 0.5,
                "composite_reliability": 0.425,
            },
        )
        self.assertEqual(
            item["red_flags"],
            [
                "p_value_borderline_suspicious",
                "small_sample",
                "not_pre_registered",
                "interested_funder_low_independence",
            ],
        )
        self.assertEqual(scores["aggregate"]["evidence_base_health"], "compromised")

    def test_original_two_source_detectors(self):
        scores, patterns = self.run_score([source_a(), source_b()])
        self.assertEqual(scores["aggregate"]["sources_with_red_flags"], 1)
        self.assertEqual(patterns["denominator"], 2)
        self.assertEqual(patterns["playbooks_matched"], ["tobacco", "astroturf"])
        self.assertEqual(patterns["overall_manipulation_level"], "moderate")

    def test_no_funding_uses_unknown_default(self):
        scores, _ = self.run_score(
            [
                {
                    "id": "missing",
                    "methodology_type": "opinion",
                    "journal_name": "Example",
                }
            ]
        )
        item = scores["scored_sources"][0]
        self.assertEqual(item["scores"]["independence"], 0.4)
        self.assertTrue(item["trace"]["independence"]["defaulted"])

    def test_no_journal_quality_signal_is_defaulted(self):
        scores, _ = self.run_score([{"id": "journal-missing"}])
        item = scores["scored_sources"][0]
        self.assertEqual(item["scores"]["journal_quality"], 0.35)
        self.assertTrue(item["trace"]["journal_quality"]["defaulted"])

    def test_methodology_and_journal_boundaries(self):
        source = {
            "id": "boundaries",
            "funders": ["NIH"],
            "methodology_type": "RCT",
            "sample_size": 50,
            "pre_registered": False,
            "replication_status": "unknown",
            "journal_name": "Science of Fiction Journal",
            "impact_factor": 20,
            "in_doaj": True,
            "is_predatory": False,
        }
        scores, _ = self.run_score([source])
        item = scores["scored_sources"][0]
        self.assertEqual(item["scores"]["methodology"], 0.85)
        self.assertEqual(item["scores"]["journal_quality"], 0.8)
        self.assertNotIn("top_tier_journal", item["green_flags"])

    def test_explicit_flagship_family_title_is_recognized(self):
        source = source_a()
        source.update(
            {"id": "family", "journal_name": "Science Advances", "impact_factor": 1}
        )
        scores, _ = self.run_score([source])
        self.assertEqual(scores["scored_sources"][0]["scores"]["journal_quality"], 0.95)

    def test_retraction_overrides_replication(self):
        source = source_a()
        source.update(
            {
                "id": "retracted",
                "retraction_status": "expression_of_concern",
                "replication_status": "replicated_independent",
            }
        )
        scores, _ = self.run_score([source])
        item = scores["scored_sources"][0]
        self.assertEqual(item["scores"]["replication"], 0.0)
        self.assertIn("retracted_or_concern", item["red_flags"])

    def test_predatory_precedes_flagship_and_doaj(self):
        source = source_a()
        source.update(
            {
                "id": "pred",
                "is_predatory": True,
                "journal_name": "Nature",
                "in_doaj": True,
            }
        )
        scores, _ = self.run_score([source])
        self.assertEqual(scores["scored_sources"][0]["scores"]["journal_quality"], 0.05)

    def test_nonempirical_is_recorded_but_excluded(self):
        source = {
            "id": "text",
            "title": "A primary text",
            "evidence_type": "textual",
            "funders": ["NIH"],
        }
        scores, patterns = self.run_score([source])
        item = scores["scored_sources"][0]
        self.assertEqual(item["evidence_type"], "textual")
        self.assertIsNone(item["scores"]["composite_reliability"])
        self.assertEqual(
            scores["aggregate"]["evidence_base_health"], "no_empirical_sources"
        )
        self.assertEqual(patterns["denominator"], 0)

    def test_mixed_empirical_and_nonempirical_uses_empirical_denominator(self):
        scores, patterns = self.run_score(
            [source_a(), {"id": "history", "evidence_type": "historical"}]
        )
        self.assertEqual(scores["aggregate"]["total_sources"], 2)
        self.assertEqual(scores["aggregate"]["empirical_sources"], 1)
        self.assertEqual(patterns["denominator"], 1)

    def test_na_display_values_are_missing(self):
        source = {
            "id": "na",
            "funders": ["N/A"],
            "funding_info": "not reported",
            "methodology_type": "unknown",
        }
        scores, _ = self.run_score([source])
        item = scores["scored_sources"][0]
        self.assertEqual(item["scores"]["independence"], 0.4)
        self.assertTrue(item["trace"]["independence"]["defaulted"])

    def test_provenance_patch_preserves_first_and_updated_scores(self):
        provenance = {
            "provenance_registry": [
                {
                    "source_id": "a",
                    "updates": {
                        "funders": {
                            "value": ["FlowMax Inc."],
                            "evidence_refs": ["investigation-1"],
                        }
                    },
                    "verified": True,
                }
            ]
        }
        landscape = {
            "stakeholders": [
                {"name": "FlowMax Inc.", "type": "industry", "key_organizations": []}
            ]
        }
        scores, _ = self.run_score([source_a()], landscape, provenance)
        item = scores["scored_sources"][0]
        self.assertEqual(item["first_pass_scores"]["independence"], 0.8)
        self.assertEqual(item["updated_scores"]["independence"], 0.2)
        self.assertEqual(item["scores"]["independence"], 0.2)
        self.assertEqual(
            item["provenance_update"]["evidence_refs"]["funders"], ["investigation-1"]
        )
        self.assertEqual(
            item["trace"]["independence"]["evidence_refs"], ["investigation-1"]
        )

    def test_uncited_verified_provenance_field_is_skipped(self):
        provenance = {
            "provenance_registry": [
                {
                    "source_id": "a",
                    "verified": True,
                    "updates": {
                        "funders": ["FlowMax Inc."],
                        "replication_status": {
                            "value": "failed_replication",
                            "evidence_refs": ["replication-1"],
                        },
                    },
                    "evidence_refs": {"funders": []},
                }
            ]
        }
        landscape = {
            "stakeholders": [
                {"name": "FlowMax Inc.", "type": "industry", "key_organizations": []}
            ]
        }
        scores, _ = self.run_score([source_a()], landscape, provenance)
        item = scores["scored_sources"][0]
        self.assertEqual(item["scores"]["independence"], 0.8)
        self.assertEqual(item["scores"]["replication"], 0.2)
        self.assertEqual(
            item["provenance_update"]["skipped_uncited_fields"], ["funders"]
        )

    def test_government_bucket_is_narrower_than_government_score(self):
        source = source_a()
        source.update({"id": "who", "funders": ["WHO"]})
        scores, _ = self.run_score([source])
        item = scores["scored_sources"][0]
        self.assertEqual(item["scores"]["independence"], 0.8)
        self.assertEqual(scores["aggregate"]["funding_distribution"]["government"], 0)
        self.assertEqual(scores["aggregate"]["funding_distribution"]["independent"], 1)

    def test_standardized_effect_alias_uses_statistical_flag(self):
        source = source_a()
        source.update(
            {
                "id": "effect",
                "effect_size": 2.1,
                "effect_size_type": "standardized effect",
            }
        )
        scores, _ = self.run_score([source])
        self.assertIn(
            "implausibly_large_effect_size", scores["scored_sources"][0]["red_flags"]
        )

    def test_unverified_provenance_is_not_applied(self):
        provenance = {
            "provenance_registry": [
                {
                    "source_id": "a",
                    "verified": False,
                    "updates": {"funders": ["Sugar Association"]},
                }
            ]
        }
        scores, _ = self.run_score([source_a()], LANDSCAPE, provenance)
        item = scores["scored_sources"][0]
        self.assertNotIn("updated_scores", item)
        self.assertEqual(item["scores"]["independence"], 0.8)

    def test_p_hacking_detector_thresholds(self):
        sources = []
        for i in range(10):
            item = source_a()
            item["id"] = f"p{i}"
            item["p_value"] = 0.048 if i < 3 else 0.01
            sources.append(item)
        _, patterns = self.run_score(sources)
        self.assertIn("p_hacking", patterns["playbooks_matched"])
        detected = next(
            p for p in patterns["patterns_detected"] if p["playbook"] == "p_hacking"
        )
        self.assertEqual(detected["confidence"], "low")

    def test_zero_catalog_is_fatal(self):
        with self.assertRaises(score.ScoreError):
            self.run_score([])

    def test_cli_writes_both_outputs_and_accepts_wrapped_landscape(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog_path, landscape_path = root / "catalog.json", root / "scope.json"
            scores_path, patterns_path = root / "scores.json", root / "patterns.json"
            catalog_path.write_text(
                json.dumps({"sources": [source_a()]}), encoding="utf-8"
            )
            landscape_path.write_text(
                json.dumps({"research_plan": {}, "adversarial_landscape": LANDSCAPE}),
                encoding="utf-8",
            )
            command = [
                sys.executable,
                str(SCRIPT_DIR / "score.py"),
                "--catalog",
                str(catalog_path),
                "--landscape",
                str(landscape_path),
                "--scores",
                str(scores_path),
                "--patterns",
                str(patterns_path),
            ]
            result = subprocess.run(
                command, text=True, capture_output=True, check=False
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                json.loads(scores_path.read_text())["aggregate"]["empirical_sources"], 1
            )
            self.assertEqual(json.loads(patterns_path.read_text())["pattern_count"], 0)


if __name__ == "__main__":
    unittest.main()
