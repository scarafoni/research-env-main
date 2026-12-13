"""Exercise Aletheia's file-based phase and review transitions."""

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[1] / ".agents/skills/aletheia/scripts/run.py"
SCORER = RUNNER.with_name("score.py")


class AletheiaRunTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.run = None

    def cli(self, *args, okay=True):
        process = subprocess.run(
            [sys.executable, str(RUNNER), *map(str, args)],
            capture_output=True,
            text=True,
            check=False,
        )
        if not okay:
            self.assertNotEqual(process.returncode, 0)
            return process.stderr
        self.assertEqual(process.returncode, 0, process.stderr)
        return process.stdout.strip()

    def write(self, name, data):
        (self.folder / name).write_text(json.dumps(data), encoding="utf-8")

    def start(self, topic, options=()):
        result = self.cli("init", "--topic", topic, "--root", self.root, *options)
        self.run = Path(result)
        self.folder = self.run

    def step(self, phase, *opts):
        return json.loads(self.cli("advance", self.run, phase, *opts))

    def state(self):
        return json.loads(self.cli("status", self.run))

    def scope(self):
        self.write(
            "01_scope.json",
            {
                "research_plan": {
                    "sub_questions": [
                        {
                            "question": "What does the source support?",
                            "search_queries": ["original"],
                        }
                    ]
                },
                "adversarial_landscape": {"counter_evidence_queries": ["critique"]},
            },
        )
        self.assertEqual(self.step("scope")["phase"], "search")
        self.assertTrue((self.folder / "01b_landscape.json").exists())

    def catalog(self, *sources, affected=None):
        entries = [
            {
                "title": title,
                "id": key,
                "url": f"https://example.com/{key}",
                "evidence_type": kind,
            }
            for key, title, kind in sources
        ]
        catalog = {
            "sources": entries,
            "coverage_assessment": {"sub_question_1": {"sources_found": len(entries)}},
            "counter_evidence_searches": [
                {"query": "critique", "outcome": "fixture checked"}
            ],
        }
        if affected is not None:
            catalog["affected_claim_ids"] = affected
        self.write("02_catalog.json", catalog)
        self.assertEqual(self.step("search")["phase"], "provenance")

    def score(self, scores, patterns, *extra):
        subprocess.run(
            [
                sys.executable,
                str(SCORER),
                "--catalog",
                str(self.folder / "02_catalog.json"),
                "--landscape",
                str(self.folder / "01b_landscape.json"),
                "--scores",
                str(self.folder / scores),
                "--patterns",
                str(self.folder / patterns),
                *extra,
            ],
            check=True,
        )
        return json.loads((self.folder / scores).read_text(encoding="utf-8"))

    def provenance(self, *ids, degraded=None, expected="redteam"):
        scores = self.score("03a_scores.json", "03a_patterns.json")
        self.assertEqual(
            {row["source_id"] for row in scores["scored_sources"]}, set(ids)
        )
        if degraded:
            settings = ("--degraded", degraded)
        else:
            self.write("03b_prober.json", {"provenance_registry": []})
            self.score(
                "03c_rescored.json",
                "03c_patterns.json",
                "--provenance",
                str(self.folder / "03b_prober.json"),
            )
            settings = ()
        self.assertEqual(self.step("provenance", *settings)["phase"], expected)

    def claims(self, *claims):
        self.write(
            "04_claims.json",
            {
                "claims": [{"id": key, "claim": wording} for key, wording in claims],
            },
        )

    def redteam(self, *records):
        self.write(
            "04_redteam.json",
            {
                "adversarial_report": {"claims_attacked": list(records)},
            },
        )
        self.assertEqual(self.step("redteam")["phase"], "tribunal")

    def verdict(self, *records):
        self.write(
            "05_tribunal.json", {"tribunal_results": {"verdicts": list(records)}}
        )

    def sections(self, count, tag="Original"):
        folder = self.folder / "06_report"
        folder.mkdir(exist_ok=True)
        topics = [
            "Summary",
            "Method",
            "Landscape",
            *[f"Finding {i}" for i in range(1, count + 1)],
            "Confidence Map",
            "Limitations",
            "Provenance",
            "Funding",
            "Red Team",
            "Bibliography",
        ]
        for number, topic in reversed(list(enumerate(topics, 1))):
            (folder / f"{number:02d}_{topic.replace(' ', '_')}.md").write_text(
                f"## {topic}\n\n{tag}\n",
                encoding="utf-8",
            )

    def test_claim_mining_degraded_phases_and_skip_review(self):
        self.start("Check an outlet's fictional article fixture", ("--skip-review",))
        self.assertIn(
            "review gate is closed",
            self.cli("review", self.run, "--approve", okay=False),
        )
        self.scope()
        self.write("02_catalog.json", {"sources": []})
        self.assertIn("no sources", self.cli("advance", self.run, "search", okay=False))
        self.assertEqual(self.state()["phase"], "search")
        self.catalog(
            ("article", "Outlet: fictional claim", "claim_origin"),
            ("filing", "Independent filing fixture", "public_record"),
        )
        self.provenance("article", "filing", degraded="Registry unavailable")
        self.claims(("claim-event", "The reported event took place"))
        self.step("redteam", "--degraded", "Red-team tools unavailable")
        self.verdict(
            {
                "claim_id": "claim-event",
                "verdict": {"confidence": 85, "category": "established"},
            }
        )
        self.assertIn(
            "provisional verdict", self.cli("advance", self.run, "tribunal", okay=False)
        )
        self.step("tribunal", "--degraded", "No defensible verdict")
        self.sections(1)
        finished = self.step("write")
        self.assertEqual(finished["phase"], "complete")
        self.assertIsNone(finished["review_deadline"])
        self.assertEqual(
            [error["phase"] for error in finished["errors"]],
            ["provenance", "redteam", "tribunal"],
        )
        self.assertEqual(
            json.loads((self.run / "05_tribunal.json").read_text())["tribunal_results"][
                "omitted_claim_ids"
            ],
            ["claim-event"],
        )

    def test_comparative_apologetics_scoped_revision_and_rollback(self):
        self.start("Compare fictional traditions' historical and philosophical claims")
        self.scope()
        self.catalog(
            ("text-a", "First tradition's text", "textual"),
            ("text-b", "Second tradition's argument", "argument"),
        )
        self.provenance("text-a", "text-b")
        self.claims(
            ("claim-1", "A dated event occurred"), ("claim-2", "A premise is coherent")
        )
        stable_attack = {"claim_id": "claim-2", "evidence": "conceptual objection"}
        original_attack = {"claim_id": "claim-1", "evidence": "textual witness"}
        self.redteam(original_attack, stable_attack)
        stable_verdict = {
            "claim_id": "claim-2",
            "verdict": {"confidence": 55, "category": "contested"},
        }
        original_verdict = {
            "claim_id": "claim-1",
            "verdict": {"confidence": 20, "category": "insufficient"},
        }
        self.verdict(original_verdict, stable_verdict)
        self.step("tribunal")
        self.sections(2)
        before = self.step("write")
        current_report = Path(before["report_path"])
        self.assertEqual(before["phase"], "review")
        self.assertTrue(current_report.read_text().startswith("## Summary"))
        original_report = current_report.read_text()

        review = json.loads(
            self.cli(
                "review",
                self.run,
                "--action",
                "search",
                "--feedback",
                "Find an independent witness",
            )
        )
        self.assertEqual(review["previous_artifact_dir"], str(self.run))
        self.assertEqual(review["report_path"], str(current_report))
        self.folder = Path(review["artifact_dir"])
        self.catalog(
            ("text-a", "First tradition's text", "textual"),
            ("text-b", "Second tradition's argument", "argument"),
            ("archive", "An independent archive", "public_record"),
            affected=["claim-1"],
        )
        self.provenance("text-a", "text-b", "archive")
        revised_attack = {**original_attack, "evidence": "independent archive"}
        self.redteam(revised_attack, stable_attack)
        revised_verdict = {
            **original_verdict,
            "verdict": {"confidence": 60, "category": "contested"},
        }
        modified_unaffected = {
            **stable_verdict,
            "verdict": {"confidence": 51, "category": "contested"},
        }
        self.verdict(revised_verdict, modified_unaffected)
        self.assertIn(
            "unaffected claims", self.cli("advance", self.run, "tribunal", okay=False)
        )
        self.verdict(revised_verdict, stable_verdict)
        self.step("tribunal")
        self.sections(2, "Search revision")
        after = self.step("write")
        changed_report = Path(after["report_path"])
        self.assertNotEqual(current_report, changed_report)
        self.assertIn("Search revision", changed_report.read_text())
        self.assertEqual(current_report.read_text(), original_report)
        self.assertEqual(after["review_deadline"], before["review_deadline"])

        revision = json.loads(
            self.cli(
                "review",
                self.run,
                "--action",
                "rewrite",
                "--feedback",
                "Tighten the prose",
            )
        )
        self.assertEqual(revision["phase"], "write")
        self.assertEqual(revision["report_path"], str(changed_report))
        self.cli("advance", self.run, "write", okay=False)
        failed = json.loads(self.cli("fail", self.run, "Revision did not compile"))
        self.assertEqual(failed["report_path"], str(changed_report))
        self.assertEqual(failed["phase"], "review")
        self.assertEqual(
            json.loads(self.cli("review", self.run, "--approve"))["phase"], "complete"
        )

    def test_review_deadline_stops_approval(self):
        self.start("A scoped deadline fixture")
        path = self.run / "state.json"
        state = json.loads(path.read_text())
        state["phase"] = "review"
        state["review_deadline"] = datetime(2000, 1, 1, tzinfo=timezone.utc).isoformat()
        path.write_text(json.dumps(state), encoding="utf-8")
        self.assertIn(
            "review gate is closed",
            self.cli("review", self.run, "--approve", okay=False),
        )
        after = self.state()
        self.assertEqual(after["phase"], "failed")
        self.assertIn("timed out", after["errors"][-1]["message"])


if __name__ == "__main__":
    unittest.main()
