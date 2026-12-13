#!/usr/bin/env python3
"""Manage Aletheia run artifacts, report versions, and review state."""

import argparse
import fcntl
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

PHASES = ("scope", "search", "provenance", "redteam", "tribunal", "write")
CATEGORIES = {
    "established",
    "contested",
    "manufactured_doubt",
    "manufactured_consensus",
    "insufficient",
}
SCORE_FILE = "03a_scores.json"
PATTERN_FILE = "03a_patterns.json"
CLAIMS_FILE = "04_claims.json"
REDTEAM_FILE = "04_redteam.json"
TRIBUNAL_FILE = "05_tribunal.json"
REDTEAM = ("adversarial_report", "claims_attacked")
TRIBUNAL = ("tribunal_results", "verdicts")
REVIEW_HOURS = 72


def now():
    return datetime.now(timezone.utc)


def atomic_text(path, content):
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as file:
        temporary = Path(file.name)
        try:
            file.write(content)
            file.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def save(path, data):
    atomic_text(
        path, json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    )


def read(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path.name} is not valid JSON: {error}") from error
    require(isinstance(data, dict), f"{path.name} must contain a JSON object")
    return data


def require(condition, message):
    if not condition:
        raise ValueError(message)


def version_dir(run, revision):
    return run if revision == 0 else run / "revisions" / f"{revision:03d}"


def status(run, state):
    report_revision = state["report_revision"]
    return {
        **state,
        "artifact_dir": str(version_dir(run, state["active_revision"])),
        "previous_artifact_dir": (
            str(version_dir(run, report_revision))
            if report_revision is not None
            and report_revision != state["active_revision"]
            else None
        ),
        "report_path": (
            str(version_dir(run, report_revision) / "report.md")
            if report_revision is not None
            else None
        ),
    }


def init(args):
    require(args.topic.strip(), "topic must be non-empty")
    run = args.root.resolve() / f"{now():%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}"
    run.mkdir(parents=True)
    save(
        run / "00_input.json",
        {
            "topic": args.topic,
            "guidance": args.guidance,
            "skip_review": args.skip_review,
        },
    )
    save(
        run / "state.json",
        {
            "phase": "scope",
            "revision_count": 0,
            "active_revision": 0,
            "report_revision": None,
            "review_deadline": None,
            "revision_action": None,
            "feedback": None,
            "errors": [],
        },
    )
    print(run)


def add_error(state, message):
    state["errors"].append(
        {
            "phase": state["phase"],
            "revision": state["active_revision"],
            "recorded_at": now().isoformat(),
            "message": message,
        }
    )


def split_scope(folder):
    scope = read(folder / "01_scope.json")
    plan = scope.get("research_plan", {})
    landscape = scope.get("adversarial_landscape", {})
    require(
        isinstance(plan, dict) and isinstance(landscape, dict),
        "scope needs research_plan and adversarial_landscape objects",
    )
    questions = plan.get("sub_questions")
    require(
        isinstance(questions, list)
        and questions
        and all(
            isinstance(q, dict)
            and q.get("question")
            and isinstance(q.get("search_queries"), list)
            and q["search_queries"]
            for q in questions
        ),
        "research_plan needs sub_questions with a question and search_queries",
    )
    counter_queries = landscape.get("counter_evidence_queries")
    require(
        isinstance(counter_queries, list) and counter_queries,
        "adversarial_landscape needs counter_evidence_queries",
    )
    save(folder / "01a_plan.json", plan)
    save(folder / "01b_landscape.json", landscape)


def record_ids(records, key, label):
    require(isinstance(records, list), f"{label} must be a list")
    ids = set()
    for record in records:
        identifier = record.get(key) if isinstance(record, dict) else None
        require(
            isinstance(identifier, str) and identifier.strip(),
            f"each entry in {label} needs a non-empty {key}",
        )
        require(identifier not in ids, f"duplicate {key} in {label}: {identifier}")
        ids.add(identifier)
    return ids


def known_text(value):
    return isinstance(value, str) and value.strip().casefold() not in {
        "",
        "n/a",
        "not available",
        "unknown",
        "null",
        "none",
    }


def catalog_ids(folder, search_revision):
    catalog = read(folder / "02_catalog.json")
    sources = catalog.get("sources")
    ids = record_ids(sources, "id", "catalog sources")
    require(ids, "catalog contains no sources")
    for source in sources:
        require(
            known_text(source.get("title"))
            and any(
                known_text(source.get(key))
                for key in ("doi", "url", "document_locator", "archive_url")
            ),
            f"source {source['id']} needs a title and stable locator",
        )
    questions = read(folder / "01a_plan.json")["sub_questions"]
    coverage = catalog.get("coverage_assessment")
    require(
        isinstance(coverage, dict)
        and all(
            coverage.get(question.get("id", f"sub_question_{i}"))
            for i, question in enumerate(questions, 1)
        ),
        "catalog needs coverage for every scoped sub-question",
    )
    counter_searches = catalog.get("counter_evidence_searches")
    require(
        isinstance(counter_searches, list)
        and counter_searches
        and all(
            isinstance(search, dict)
            and known_text(search.get("query"))
            and known_text(search.get("outcome"))
            for search in counter_searches
        ),
        "catalog needs logged counter-evidence queries and outcomes",
    )
    if search_revision:
        affected = catalog.get("affected_claim_ids")
        require(
            isinstance(affected, list)
            and all(isinstance(claim, str) and claim.strip() for claim in affected)
            and len(set(affected)) == len(affected),
            "search revision needs a unique list of affected_claim_ids, which may be empty",
        )
    return ids


def check_scores(folder, filename, ids):
    scores = read(folder / filename)
    records = scores.get("scored_sources")
    aggregate = scores.get("aggregate")
    require(
        record_ids(records, "source_id", filename) == ids,
        f"{filename} needs a score record for every catalog source",
    )
    require(
        known_text(scores.get("rubric_version"))
        and isinstance(aggregate, dict)
        and aggregate.get("total_sources") == len(ids),
        f"{filename} needs the scorer's rubric version and aggregate",
    )
    require(
        all(
            isinstance(record.get("scores"), dict)
            and "composite_reliability" in record["scores"]
            and isinstance(record.get("trace"), dict)
            and record["trace"]
            for record in records
        ),
        f"{filename} needs per-source scores and rule traces",
    )


def check_patterns(folder, filename):
    require(
        isinstance(read(folder / filename).get("patterns_detected"), list),
        f"{filename} needs a patterns_detected list",
    )


def check_provenance(folder, search_revision, degraded):
    ids = catalog_ids(folder, search_revision)
    check_scores(folder, SCORE_FILE, ids)
    check_patterns(folder, PATTERN_FILE)
    if not search_revision:
        if degraded:
            save(
                folder / "03b_prober.json",
                {
                    "status": "degraded",
                    "reason": degraded,
                    "provenance_registry": [],
                },
            )
        else:
            require(
                isinstance(
                    read(folder / "03b_prober.json").get("provenance_registry"), list
                ),
                "03b_prober.json needs a provenance_registry list",
            )
    if not degraded:
        check_scores(folder, "03c_rescored.json", ids)
        check_patterns(folder, "03c_patterns.json")


def claim_ids(folder):
    register = read(folder / CLAIMS_FILE)
    claims = register.get("claims")
    ids = record_ids(claims, "id", "claim register")
    require(
        all(claim.get("claim") for claim in claims),
        "each registered claim needs its wording",
    )
    require(
        ids or register.get("coverage_reason"),
        "an empty claim register needs a coverage reason",
    )
    return ids


def evaluation(path, keys):
    wrapper, array = keys
    section = read(path).get(wrapper)
    require(isinstance(section, dict), f"{path.name} needs {wrapper}")
    record_ids(section.get(array), "claim_id", f"{path.name}/{array}")
    omitted = section.get("omitted_claim_ids", [])
    require(
        isinstance(omitted, list) and all(isinstance(key, str) for key in omitted),
        f"{path.name} omitted_claim_ids must be a list of IDs",
    )
    return section, set(omitted)


def check_redteam_or_tribunal(folder, phase, prior_folder, degraded):
    all_claims = claim_ids(folder)
    affected = (
        set(read(folder / "02_catalog.json")["affected_claim_ids"])
        if prior_folder
        else all_claims
    )
    require(
        affected <= all_claims, "affected_claim_ids includes an unregistered claim ID"
    )
    filename, keys = (
        (REDTEAM_FILE, REDTEAM) if phase == "redteam" else (TRIBUNAL_FILE, TRIBUNAL)
    )
    wrapper, array = keys
    path = folder / filename
    if degraded:
        section, missed = {array: []}, set()
        if prior_folder:
            section, missed = evaluation(prior_folder / filename, keys)
        section[array] = [
            entry for entry in section[array] if entry["claim_id"] not in affected
        ]
        section["omitted_claim_ids"] = sorted(missed | affected)
        section["status"] = "degraded"
        section["reason"] = degraded
        save(path, {wrapper: section})
        return
    section, missed = evaluation(path, keys)
    actual = {entry["claim_id"] for entry in section[array]}
    require(
        not (actual & missed)
        and actual | missed == all_claims
        and not (affected & missed),
        f"{filename} needs a result for every claim under review and an accounting for prior omissions",
    )
    if prior_folder:
        former, former_missed = evaluation(prior_folder / filename, keys)
        former_entries = {entry["claim_id"]: entry for entry in former[array]}
        current_entries = {entry["claim_id"]: entry for entry in section[array]}
        unchanged = (
            all(
                current_entries.get(key) == former_entries.get(key)
                for key in all_claims - affected
            )
            and missed - affected == former_missed - affected
        )
        require(unchanged, f"{filename} changed results for unaffected claims")
    if phase == "tribunal":
        _, missing_redteam = evaluation(folder / REDTEAM_FILE, REDTEAM)
        for item in section[array]:
            verdict = item.get("verdict", {})
            require(
                isinstance(verdict, dict),
                f"verdict for {item['claim_id']} must be an object",
            )
            confidence = verdict.get("confidence")
            category = verdict.get("category")
            require(
                type(confidence) in (int, float)
                and 0 <= confidence <= 100
                and isinstance(category, str)
                and category in CATEGORIES,
                f"invalid confidence or category for {item['claim_id']}",
            )
            if item["claim_id"] in missing_redteam:
                require(
                    confidence <= 70 and category != "established",
                    f"{item['claim_id']} lacks red team review and must use a provisional verdict",
                )
            require(
                category != "established" or confidence >= 80,
                f"established verdict requires confidence of at least 80 for {item['claim_id']}",
            )


def compile_report(folder):
    sections = []
    for path in (folder / "06_report").glob("*.md"):
        match = re.fullmatch(r"(\d{2,})_.+\.md", path.name)
        require(match, f"report section needs a numbered filename: {path.name}")
        sections.append((int(match[1]), path))
    sections.sort(key=lambda section: section[0])
    numbers = [number for number, _ in sections]
    require(
        len(numbers) >= 9 + len(claim_ids(folder))
        and numbers == list(range(1, len(numbers) + 1)),
        "report needs contiguous section numbers, all required sections and one finding per claim",
    )
    contents = []
    for _, path in sections:
        content = path.read_text(encoding="utf-8").strip()
        require(
            content.startswith("#"),
            f"report section needs a Markdown heading: {path.name}",
        )
        contents.append(content)
    atomic_text(folder / "report.md", "\n\n".join(contents) + "\n")


def advance(run, state, args):
    phase = args.phase
    require(state["phase"] == phase, f"run is at {state['phase']}, not {phase}")
    degraded = args.degraded
    require(
        degraded is None
        or (degraded.strip() and phase in ("provenance", "redteam", "tribunal")),
        "degraded completion requires a reason and is available for provenance, redteam, or tribunal",
    )
    folder = version_dir(run, state["active_revision"])
    search_revision = (
        state["active_revision"] > 0 and state["revision_action"] == "search"
    )
    next_phase = PHASES[PHASES.index(phase) + 1] if phase != "write" else "review"
    if phase == "scope":
        split_scope(folder)
    elif phase == "search":
        catalog_ids(folder, search_revision)
    elif phase == "provenance":
        check_provenance(folder, search_revision, degraded)
        if search_revision:
            affected = set(read(folder / "02_catalog.json")["affected_claim_ids"])
            previous = claim_ids(version_dir(run, state["report_revision"]))
            current = claim_ids(folder)
            require(
                previous <= current and current - previous <= affected <= current,
                "preserve existing claims and include newly registered claims in affected_claim_ids",
            )
            if not affected:
                next_phase = "write"
    elif phase in ("redteam", "tribunal"):
        prior_folder = (
            version_dir(run, state["report_revision"]) if search_revision else None
        )
        check_redteam_or_tribunal(folder, phase, prior_folder, degraded)
    elif phase == "write":
        compile_report(folder)
        state["report_revision"] = state["active_revision"]
        if read(run / "00_input.json")["skip_review"]:
            next_phase = "complete"
        elif state["review_deadline"] is None:
            state["review_deadline"] = (
                now() + timedelta(hours=REVIEW_HOURS)
            ).isoformat()
    if degraded:
        add_error(state, degraded)
    state["phase"] = next_phase


def review(run, state, args):
    require(state["phase"] == "review", f"review gate is closed ({state['phase']})")
    if args.approve:
        require(args.feedback is None, "approval takes no revision feedback")
        state["phase"] = "complete"
        return
    require(args.feedback and args.feedback.strip(), "revision requires feedback")
    sent = state["report_revision"]
    former = version_dir(run, sent)
    revision = state["revision_count"] + 1
    folder = version_dir(run, revision)
    while folder.exists():
        revision += 1
        folder = version_dir(run, revision)
    folder.mkdir(parents=True)
    for path in former.glob("0*.json"):
        if args.action == "search" and path.name in (
            SCORE_FILE,
            PATTERN_FILE,
            "03c_rescored.json",
            "03c_patterns.json",
        ):
            continue
        if args.action == "search" and path.name == "02_catalog.json":
            catalog = read(path)
            catalog.pop("affected_claim_ids", None)
            save(folder / path.name, catalog)
        else:
            shutil.copyfile(path, folder / path.name)
    state.update(
        {
            "active_revision": revision,
            "revision_count": revision,
            "revision_action": args.action,
            "feedback": args.feedback,
            "phase": "search" if args.action == "search" else "write",
        }
    )


def fail(state, reason):
    require(state["phase"] in PHASES, f"run is at {state['phase']}")
    require(reason.strip(), "failure requires a reason")
    add_error(state, reason)
    if (
        state["active_revision"] != state["report_revision"]
        and state["report_revision"] is not None
    ):
        state["active_revision"] = state["report_revision"]
        state["phase"] = "review"
    else:
        state["phase"] = "failed"


def check_timeout(state):
    deadline = state["review_deadline"]
    if (
        state["phase"] == "review"
        and deadline
        and now() >= datetime.fromisoformat(deadline)
    ):
        add_error(state, "review timed out, no feedback received")
        state["phase"] = "failed"
        return True
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    initialize = commands.add_parser("init")
    initialize.add_argument("--topic", required=True)
    initialize.add_argument("--guidance", default="")
    initialize.add_argument("--skip-review", action="store_true")
    initialize.add_argument(
        "--root", type=Path, default=Path(".research/aletheia/runs")
    )
    for name in ("status", "advance", "fail", "review"):
        command = commands.add_parser(name)
        command.add_argument("run", type=Path)
        if name == "advance":
            command.add_argument("phase", choices=PHASES)
            command.add_argument("--degraded")
        elif name == "fail":
            command.add_argument("reason")
        elif name == "review":
            choice = command.add_mutually_exclusive_group(required=True)
            choice.add_argument("--approve", action="store_true")
            choice.add_argument(
                "--action", choices=("search", "restructure", "rewrite")
            )
            command.add_argument("--feedback")
    args = parser.parse_args()
    try:
        if args.command == "init":
            init(args)
            return 0
        run = args.run.resolve()
        path = run / "state.json"
        require(path.is_file(), "run has no state.json")
        with (run / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = read(path)
            if check_timeout(state):
                save(path, state)
            if args.command == "advance":
                advance(run, state, args)
            elif args.command == "review":
                review(run, state, args)
            elif args.command == "fail":
                fail(state, args.reason)
            if args.command != "status":
                save(path, state)
            print(json.dumps(status(run, state), indent=2))
        return 0
    except (OSError, ValueError) as error:
        print(f"aletheia: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
