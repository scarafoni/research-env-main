#!/usr/bin/env python3
"""Deterministic first-pass provenance scoring for Aletheia.

This module contains no model or network calls. It consumes normalized JSON
from the search/provenance phases and writes auditable per-source scores and
manipulation-pattern detections using the Part 5 rubric.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import tempfile
import unicodedata
from collections.abc import Iterable, Mapping
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

RUBRIC_VERSION = "aletheia-part5-v1"
MISSING_STRINGS = {
    "",
    "n/a",
    "na",
    "null",
    "none",
    "unknown",
    "not available",
    "not reported",
    "unreported",
}

INDUSTRY_FUNDERS = (
    "Pfizer",
    "Merck",
    "Johnson & Johnson",
    "Novartis",
    "Roche",
    "Sanofi",
    "GSK",
    "AstraZeneca",
    "Bayer",
    "Eli Lilly",
    "AbbVie",
    "Bristol-Myers Squibb",
    "Amgen",
    "Gilead",
    "Philip Morris",
    "British American Tobacco",
    "Reynolds American",
    "Altria",
    "Imperial Brands",
    "Japan Tobacco",
    "Coca-Cola",
    "PepsiCo",
    "Mars",
    "Nestlé",
    "Mondelez",
    "General Mills",
    "Kellogg",
    "Sugar Association",
    "American Beverage Association",
    "ExxonMobil",
    "Shell",
    "BP",
    "Chevron",
    "Total",
    "Koch Industries",
    "American Petroleum Institute",
    "Meta",
    "Facebook",
    "Google",
    "Alphabet",
    "Amazon",
    "Microsoft",
    "Apple",
    "TikTok",
    "ByteDance",
    "Heartland Institute",
    "Cato Institute",
    "Heritage Foundation",
    "American Enterprise Institute",
    "Manhattan Institute",
)
GOVERNMENT_INDICATORS = (
    "NIH",
    "NSF",
    "Wellcome",
    "Gates Foundation",
    "WHO",
    "National Institute",
    "National Science Foundation",
    "European Commission",
    "Research Council",
)
METHODOLOGY_BASE = {
    "meta_analysis": Decimal("0.95"),
    "systematic_review": Decimal("0.90"),
    "rct": Decimal("0.85"),
    "cohort": Decimal("0.70"),
    "case_control": Decimal("0.55"),
    "cross_sectional": Decimal("0.40"),
    "narrative_review": Decimal("0.45"),
    "review": Decimal("0.50"),
    "case_study": Decimal("0.25"),
    "opinion": Decimal("0.15"),
    "editorial": Decimal("0.10"),
    "industry_white_paper": Decimal("0.05"),
    "unknown": Decimal("0.30"),
}
METHODOLOGY_ALIASES = {
    "randomized_controlled_trial": "rct",
    "randomised_controlled_trial": "rct",
    "randomized_trial": "rct",
    "randomised_trial": "rct",
    "randomized_controlled_trials": "rct",
    "randomised_controlled_trials": "rct",
    "rct": "rct",
    "metaanalysis": "meta_analysis",
    "meta_analysis": "meta_analysis",
    "systematic_review": "systematic_review",
    "case_control": "case_control",
    "crosssectional": "cross_sectional",
    "cross_sectional": "cross_sectional",
    "case_study": "case_study",
    "white_paper": "industry_white_paper",
    "industry_whitepaper": "industry_white_paper",
    "narrative_review": "narrative_review",
}
REPLICATION_SCORES = {
    "replicated_independent": Decimal("1.0"),
    "replicated_non_independent": Decimal("0.7"),
    "not_attempted": Decimal("0.5"),
    "failed_replication": Decimal("0.2"),
    "retracted": Decimal("0.0"),
    "unknown": Decimal("0.5"),
}
FLAGSHIP_BASES = (
    "nature",
    "science",
    "the lancet",
    "nejm",
    "bmj",
    "jama",
    "cell",
    "pnas",
    "plos medicine",
    "cochrane",
    "annals of internal medicine",
)
# The table allows flagship family titles, but a raw prefix would incorrectly
# award journals such as "Science Fiction Journal". Keep the family expansion
# explicit and auditable; base titles above remain exact matches.
FLAGSHIP_FAMILY_TITLES = {
    "nature medicine",
    "nature communications",
    "nature genetics",
    "nature biotechnology",
    "nature methods",
    "nature neuroscience",
    "nature microbiology",
    "nature physics",
    "nature chemistry",
    "nature climate change",
    "nature human behaviour",
    "science advances",
    "science translational medicine",
    "science robotics",
    "science signaling",
    "science immunology",
    "the lancet oncology",
    "the lancet neurology",
    "the lancet psychiatry",
    "the lancet infectious diseases",
    "the lancet public health",
    "the lancet respiratory medicine",
    "bmj open",
    "bmj quality and safety",
    "bmj global health",
    "bmj medicine",
    "bmj oncology",
    "jama network open",
    "jama oncology",
    "jama cardiology",
    "jama neurology",
    "jama psychiatry",
    "jama internal medicine",
    "jama pediatrics",
    "cell reports",
    "cell reports medicine",
    "cell metabolism",
    "cell host and microbe",
    "cell chemical biology",
    "pnas nexus",
    "cochrane database of systematic reviews",
}


class ScoreError(ValueError):
    """Raised for invalid or fatal scorer input."""


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    return isinstance(value, str) and value.strip().casefold() in MISSING_STRINGS


def _clean_string(value: Any) -> str | None:
    return None if _is_missing(value) else str(value).strip()


def _norm(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    text = text.replace("&", " and ")
    text = re.sub(r"[\u2010-\u2015\-_/]+", " ", text)
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def _aliases(values: Iterable[Any]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if _is_missing(value):
            continue
        for part in re.split(r"\s*/\s*", str(value)):
            normalized = _norm(part)
            if normalized and normalized not in seen:
                seen.add(normalized)
                result.append(normalized)
    return result


def _contains_entity(text: str, aliases: Iterable[str]) -> str | None:
    normalized_text = _norm(text)
    for alias in aliases:
        if re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", normalized_text):
            return alias
    return None


def _decimal(value: Any) -> Decimal | None:
    if _is_missing(value) or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError, TypeError):
        return None


def _rounded(value: Decimal, places: int) -> float:
    quantum = Decimal(1).scaleb(-places)
    return float(value.quantize(quantum, rounding=ROUND_HALF_UP))


def _clamp(value: Decimal) -> Decimal:
    return max(Decimal(0), min(Decimal(1), value))


def _trace(
    value: Any,
    rule: str,
    inputs: Mapping[str, Any] | None = None,
    evidence_refs: Iterable[Any] | None = None,
    defaulted: bool = False,
) -> dict[str, Any]:
    return {
        "value": value,
        "rule": rule,
        "inputs": dict(inputs or {}),
        "evidence_refs": [str(v) for v in (evidence_refs or []) if not _is_missing(v)],
        "defaulted": bool(defaulted),
    }


def _landscape_parts(
    landscape: Mapping[str, Any] | None,
) -> tuple[list[dict[str, Any]], list[str]]:
    landscape = landscape or {}
    stakeholders = landscape.get("stakeholders") or []
    if not isinstance(stakeholders, list):
        stakeholders = []
    industry_extra: list[str] = []
    for stakeholder in stakeholders:
        if not isinstance(stakeholder, Mapping):
            continue
        if _norm(stakeholder.get("type")) == "industry" and not _is_missing(
            stakeholder.get("name")
        ):
            industry_extra.append(str(stakeholder["name"]))
    industry_extra.extend(landscape.get("industry_funders") or [])
    industry_extra.extend(landscape.get("commercial_partners") or [])
    return [dict(s) for s in stakeholders if isinstance(s, Mapping)], industry_extra


def _landscape_entities(
    landscape: Mapping[str, Any] | None,
) -> tuple[list[str], list[str], list[str]]:
    stakeholders, industry_extra = _landscape_parts(landscape)
    interested: list[Any] = []
    industry: list[Any] = list(INDUSTRY_FUNDERS) + list(industry_extra)
    government: list[Any] = list(GOVERNMENT_INDICATORS)
    for stakeholder in stakeholders:
        name = stakeholder.get("name")
        orgs = stakeholder.get("key_organizations") or []
        if not _is_missing(name):
            interested.append(name)
        interested.extend(v for v in orgs if not _is_missing(v))
        if _norm(stakeholder.get("type")) == "government":
            if not _is_missing(name):
                government.append(name)
            government.extend(orgs)
    if landscape:
        interested.extend(landscape.get("interested_organizations") or [])
    return _aliases(interested), _aliases(industry), _aliases(government)


def _funding_text(source: Mapping[str, Any]) -> str:
    funders = source.get("funders") or []
    if not isinstance(funders, list):
        funders = [funders]
    values = [str(v) for v in funders if not _is_missing(v)]
    if not _is_missing(source.get("funding_info")):
        values.append(str(source["funding_info"]))
    return " ".join(values)


def _source_id(source: Mapping[str, Any], index: int) -> str:
    value = source.get("id", source.get("source_id"))
    return str(value) if not _is_missing(value) else f"source_{index:04d}"


def _evidence_refs_for(
    field: str, evidence_refs: Mapping[str, Any] | None
) -> list[str]:
    if not isinstance(evidence_refs, Mapping):
        return []
    refs = evidence_refs.get(field, evidence_refs.get("*", []))
    if isinstance(refs, (str, int, float)):
        refs = [refs]
    return [str(v) for v in (refs or []) if not _is_missing(v)]


def _refs_for_fields(
    evidence_refs: Mapping[str, Any] | None, *fields: str
) -> list[str]:
    """Collect field-level provenance refs for one derived score component."""
    refs: list[str] = []
    seen: set[str] = set()
    for field in fields:
        for ref in _evidence_refs_for(field, evidence_refs):
            if ref not in seen:
                seen.add(ref)
                refs.append(ref)
    return refs


def _normalize_methodology(value: Any) -> str:
    if _is_missing(value):
        return "unknown"
    key = re.sub(r"[^a-z0-9]+", "_", str(value).casefold()).strip("_")
    return METHODOLOGY_ALIASES.get(key, key if key in METHODOLOGY_BASE else "unknown")


def _is_empirical(source: Mapping[str, Any]) -> tuple[str, bool]:
    raw = source.get("evidence_type")
    if _is_missing(raw):
        return "empirical", True
    value = str(raw).strip().casefold()
    return value, value == "empirical"


def _score_independence(
    source: Mapping[str, Any],
    landscape: Mapping[str, Any] | None,
    evidence_refs: Mapping[str, Any] | None,
) -> tuple[float, dict[str, Any], bool]:
    text = _funding_text(source)
    interested_aliases, industry_aliases, government_aliases = _landscape_entities(
        landscape
    )
    matched_interest = _contains_entity(text, interested_aliases)
    matched_industry = _contains_entity(text, industry_aliases)
    matched_government = _contains_entity(text, government_aliases)
    if not text.strip():
        value, rule, defaulted = Decimal("0.4"), "independence.no_funders_or_info", True
    elif matched_industry and matched_interest:
        value, rule, defaulted = (
            Decimal("0.2"),
            "independence.interested_known_industry",
            False,
        )
    elif matched_industry:
        value, rule, defaulted = (
            Decimal("0.4"),
            "independence.known_industry_interest_unknown",
            False,
        )
    elif matched_government:
        value, rule, defaulted = (
            Decimal("0.8"),
            "independence.government_or_major_foundation",
            False,
        )
    else:
        value, rule, defaulted = (
            Decimal("0.6"),
            "independence.other_named_funder",
            False,
        )
    bucket_match = _contains_entity(text, _aliases(("NIH", "NSF", "government")))
    trace = _trace(
        _rounded(value, 2),
        rule,
        {
            "funding_text_present": bool(text.strip()),
            "matched_interest": matched_interest,
            "matched_industry": matched_industry,
            "matched_government": matched_government,
        },
        _refs_for_fields(evidence_refs, "funding", "funders", "funding_info"),
        defaulted,
    )
    trace["matched_entities"] = {
        "interest": matched_interest,
        "industry": matched_industry,
        "government": matched_government,
    }
    trace["government_bucket_match"] = bucket_match
    return _rounded(value, 2), trace, matched_interest is not None


def _score_methodology(
    source: Mapping[str, Any], evidence_refs: Mapping[str, Any] | None
) -> tuple[float, dict[str, Any]]:
    raw_type = source.get("methodology_type")
    method = _normalize_methodology(raw_type)
    base = METHODOLOGY_BASE[method]
    n = _decimal(source.get("sample_size"))
    prereg = source.get("pre_registered") is True
    adjustments: list[str] = []
    value = base
    if prereg:
        value += Decimal("0.10")
        adjustments.append("pre_registered:+0.10")
    if n is not None and n > 10000:
        value += Decimal("0.05")
        adjustments.append("sample_size_above_10000:+0.05")
    if n is not None and n < 50:
        value -= Decimal("0.10")
        adjustments.append("sample_size_below_50:-0.10")
    rounded = _rounded(_clamp(value), 2)
    return rounded, _trace(
        rounded,
        "methodology.base_plus_adjustments",
        {
            "raw_type": raw_type,
            "normalized_type": method,
            "base": _rounded(base, 2),
            "sample_size": _rounded(n, 0) if n is not None else None,
            "pre_registered": source.get("pre_registered"),
            "adjustments": adjustments,
        },
        _refs_for_fields(
            evidence_refs,
            "methodology",
            "methodology_type",
            "sample_size",
            "pre_registered",
        ),
        _is_missing(raw_type),
    )


def _score_replication(
    source: Mapping[str, Any], evidence_refs: Mapping[str, Any] | None
) -> tuple[float, dict[str, Any]]:
    retraction = _clean_string(source.get("retraction_status"))
    replication = _clean_string(source.get("replication_status"))
    retraction_key = retraction.casefold() if retraction else None
    replication_key = replication.casefold() if replication else "unknown"
    if retraction_key in {"retracted", "expression_of_concern"}:
        value, rule, defaulted = (
            Decimal("0.0"),
            "replication.retraction_override",
            False,
        )
    else:
        value = REPLICATION_SCORES.get(replication_key, REPLICATION_SCORES["unknown"])
        rule = f"replication.{replication_key if replication_key in REPLICATION_SCORES else 'unknown'}"
        defaulted = replication is None or replication_key not in REPLICATION_SCORES
    rounded = _rounded(value, 2)
    return rounded, _trace(
        rounded,
        rule,
        {"retraction_status": retraction, "replication_status": replication},
        _refs_for_fields(
            evidence_refs, "replication", "replication_status", "retraction_status"
        ),
        defaulted,
    )


def _journal_is_flagship(journal: str) -> bool:
    normalized = _norm(journal)
    return normalized in set(FLAGSHIP_BASES) or normalized in FLAGSHIP_FAMILY_TITLES


def _score_journal(
    source: Mapping[str, Any], evidence_refs: Mapping[str, Any] | None
) -> tuple[float, dict[str, Any]]:
    predatory = source.get("is_predatory") is True
    journal = _clean_string(source.get("journal_name"))
    impact = _decimal(source.get("impact_factor"))
    doaj = source.get("in_doaj") is True
    if predatory:
        value, rule = Decimal("0.05"), "journal.predatory"
    elif journal and _journal_is_flagship(journal):
        value, rule = Decimal("0.95"), "journal.recognized_flagship"
    elif impact is not None:
        if impact > 20:
            value, rule = Decimal("0.90"), "journal.impact_factor_above_20"
        elif impact > 10:
            value, rule = Decimal("0.80"), "journal.impact_factor_above_10"
        elif impact > 5:
            value, rule = Decimal("0.65"), "journal.impact_factor_above_5"
        elif impact > 2:
            value, rule = Decimal("0.50"), "journal.impact_factor_above_2"
        elif impact > 0.5:
            value, rule = Decimal("0.35"), "journal.impact_factor_above_0_5"
        else:
            value, rule = Decimal("0.20"), "journal.impact_factor_at_or_below_0_5"
    elif doaj:
        value, rule = Decimal("0.55"), "journal.doaj"
    else:
        value, rule = Decimal("0.35"), "journal.no_quality_signal"
    rounded = _rounded(value, 2)
    return rounded, _trace(
        rounded,
        rule,
        {
            "journal_name": journal,
            "impact_factor": _rounded(impact, 2) if impact is not None else None,
            "in_doaj": source.get("in_doaj"),
            "is_predatory": source.get("is_predatory"),
        },
        _refs_for_fields(
            evidence_refs,
            "journal",
            "journal_name",
            "impact_factor",
            "in_doaj",
            "is_predatory",
        ),
        rule == "journal.no_quality_signal",
    )


def _stat_flags(source: Mapping[str, Any]) -> list[str]:
    flags: list[str] = []
    p_value = _decimal(source.get("p_value"))
    effect = _decimal(source.get("effect_size"))
    n = _decimal(source.get("sample_size"))
    if p_value is not None and Decimal("0.04") <= p_value < Decimal("0.05"):
        flags.append("p_value_borderline_suspicious")
    if p_value is not None and p_value == Decimal("0.05"):
        flags.append("p_value_exact_threshold")
    effect_type = _clean_string(source.get("effect_size_type"))
    effect_key = (
        re.sub(r"[^a-z0-9]+", "_", effect_type.casefold()).strip("_")
        if effect_type
        else None
    )
    standardized = effect_key is None or effect_key in {
        "standardized",
        "standardised",
        "standardized_effect",
        "standardised_effect",
        "d",
        "hedges_g",
        "cohens_d",
        "cohen_d",
    }
    if effect is not None and standardized and abs(effect) > 2:
        flags.append("implausibly_large_effect_size")
    if n is not None and n < 20:
        flags.append("very_small_sample")
    elif n is not None and 20 <= n < 50:
        flags.append("small_sample")
    if (
        _normalize_methodology(source.get("methodology_type")) in {"rct", "cohort"}
        and source.get("pre_registered") is False
    ):
        flags.append("not_pre_registered")
    return flags


def _score_one(
    source: Mapping[str, Any],
    landscape: Mapping[str, Any] | None,
    index: int,
    evidence_refs: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    source = dict(source)
    source_id = _source_id(source, index)
    evidence_type, empirical = _is_empirical(source)
    refs = evidence_refs if isinstance(evidence_refs, Mapping) else {}
    trace: dict[str, Any] = {
        "rubric_version": RUBRIC_VERSION,
        "source_id": source_id,
        "evidence_type": _trace(
            evidence_type,
            "evidence_type.explicit_or_default_empirical",
            {"raw": source.get("evidence_type")},
            _evidence_refs_for("evidence_type", refs),
            _is_missing(source.get("evidence_type")),
        ),
    }
    output: dict[str, Any] = {
        "source_id": source_id,
        "title": source.get("title"),
        "evidence_type": evidence_type,
        "scores": {
            "independence": None,
            "methodology": None,
            "replication": None,
            "journal_quality": None,
            "composite_reliability": None,
        },
        "trace": trace,
        "red_flags": [],
        "green_flags": [],
    }
    if not empirical:
        trace["classification"] = _trace(
            None,
            "evidence_type.nonempirical_excluded_from_composite",
            {"excluded_from_aggregate_and_detectors": True},
            _evidence_refs_for("evidence_type", refs),
            False,
        )
        return output
    independence, ind_trace, interested = _score_independence(source, landscape, refs)
    methodology, meth_trace = _score_methodology(source, refs)
    replication, repl_trace = _score_replication(source, refs)
    journal_quality, journal_trace = _score_journal(source, refs)
    composite_decimal = (
        Decimal(str(independence)) * Decimal("0.35")
        + Decimal(str(methodology)) * Decimal("0.30")
        + Decimal(str(replication)) * Decimal("0.20")
        + Decimal(str(journal_quality)) * Decimal("0.15")
    )
    composite = _rounded(composite_decimal, 3)
    flags = _stat_flags(source)
    retraction = _clean_string(source.get("retraction_status"))
    if retraction and retraction.casefold() in {"retracted", "expression_of_concern"}:
        flags.append("retracted_or_concern")
    if source.get("is_predatory") is True:
        flags.append("predatory_journal")
    if interested and independence < 0.3:
        flags.append("interested_funder_low_independence")
    green: list[str] = []
    if independence > 0.7:
        green.append("highly_independent")
    if source.get("pre_registered") is True:
        green.append("pre_registered")
    if methodology > 0.8:
        green.append("strong_methodology")
    if journal_quality > 0.8:
        green.append("top_tier_journal")
    output["scores"] = {
        "independence": independence,
        "methodology": methodology,
        "replication": replication,
        "journal_quality": journal_quality,
        "composite_reliability": composite,
    }
    trace.update(
        {
            "independence": ind_trace,
            "methodology": meth_trace,
            "replication": repl_trace,
            "journal_quality": journal_trace,
            "composite_reliability": _trace(
                composite,
                "composite.weighted_sum",
                {
                    "independence": independence,
                    "methodology": methodology,
                    "replication": replication,
                    "journal_quality": journal_quality,
                    "weights": {
                        "independence": 0.35,
                        "methodology": 0.30,
                        "replication": 0.20,
                        "journal_quality": 0.15,
                    },
                },
                _evidence_refs_for("composite", refs),
                False,
            ),
            "statistical_flags": _trace(
                flags,
                "statistical_flags.thresholds",
                {
                    "p_value": source.get("p_value"),
                    "effect_size": source.get("effect_size"),
                    "sample_size": source.get("sample_size"),
                    "methodology_type": source.get("methodology_type"),
                },
                _refs_for_fields(
                    refs,
                    "statistics",
                    "p_value",
                    "effect_size",
                    "effect_size_type",
                    "sample_size",
                    "methodology_type",
                    "pre_registered",
                ),
                False,
            ),
        }
    )
    output["red_flags"] = flags
    output["green_flags"] = green
    return output


def _load_json(path: str | Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ScoreError(f"cannot read JSON {path}: {exc}") from exc


def load_landscape(value: Any) -> dict[str, Any]:
    """Accept canonical landscape, wrapped scope, or a JSON file path."""
    data = _load_json(value) if isinstance(value, (str, Path)) else value
    if not isinstance(data, Mapping):
        raise ScoreError("landscape must be a JSON object")
    if isinstance(data.get("adversarial_landscape"), Mapping):
        return dict(data["adversarial_landscape"])
    return dict(data)


def _provenance_entries(provenance: Any) -> dict[str, dict[str, Any]]:
    if provenance is None:
        return {}
    data = _load_json(provenance) if isinstance(provenance, (str, Path)) else provenance
    if not isinstance(data, Mapping):
        return {}
    entries = data.get("provenance_registry", data.get("entries", data))
    if isinstance(entries, Mapping):
        entries = [
            dict(v, source_id=k) if isinstance(v, Mapping) else {"source_id": k}
            for k, v in entries.items()
        ]
    if not isinstance(entries, list):
        return {}
    result: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        sid = entry.get("source_id", entry.get("id"))
        if not _is_missing(sid):
            result[str(sid)] = dict(entry)
    return result


def _apply_provenance(
    source: Mapping[str, Any], entry: Mapping[str, Any] | None
) -> tuple[dict[str, Any], dict[str, Any], bool, list[str]]:
    updated = dict(source)
    if not entry or entry.get("verified") is False:
        return updated, {}, False, []
    raw_updates = entry.get("updates") or {}
    if not isinstance(raw_updates, Mapping):
        return updated, {}, False, []
    field_refs = entry.get("evidence_refs", entry.get("field_evidence", {}))
    if not isinstance(field_refs, Mapping):
        field_refs = {}
    refs: dict[str, list[str]] = {}
    applied = False
    skipped_uncited: list[str] = []
    for field, raw_value in raw_updates.items():
        value = raw_value
        local_refs = field_refs.get(field, [])
        if isinstance(raw_value, Mapping) and "value" in raw_value:
            value = raw_value.get("value")
            local_refs = raw_value.get("evidence_refs", local_refs)
        if isinstance(local_refs, (str, int, float)):
            local_refs = [local_refs]
        normalized_refs = [str(v) for v in (local_refs or []) if not _is_missing(v)]
        # An update claiming to be verified is only admissible when its own
        # field has a non-empty evidence reference. Do not let one cited field
        # launder an unrelated uncited update.
        if not normalized_refs:
            skipped_uncited.append(str(field))
            continue
        updated[str(field)] = value
        refs[str(field)] = normalized_refs
        applied = True
    return updated, refs, applied, skipped_uncited


def _aggregate(scored_sources: list[dict[str, Any]]) -> dict[str, Any]:
    empirical = [s for s in scored_sources if s.get("evidence_type") == "empirical"]
    total, n = len(scored_sources), len(empirical)
    if n == 0:
        return {
            "total_sources": total,
            "empirical_sources": 0,
            "nonempirical_sources": total,
            "nonempirical_only": total > 0,
            "evidence_base_health": "no_empirical_sources",
            "health_reason": "Input contained no empirical sources; no empirical aggregate or detectors were computed.",
            "sources_with_red_flags": 0,
            "retractions": 0,
            "predatory_journals": 0,
            "average_composite_reliability": None,
            "funding_distribution": {
                "independent": 0,
                "industry": 0,
                "government": 0,
                "unknown": 0,
            },
            "methodology_distribution": {},
        }
    red = sum(bool(s.get("red_flags")) for s in empirical)
    retractions = sum(
        "retracted_or_concern" in s.get("red_flags", []) for s in empirical
    )
    predatory = sum("predatory_journal" in s.get("red_flags", []) for s in empirical)
    composites = [s["scores"]["composite_reliability"] for s in empirical]
    avg = _rounded(
        sum((Decimal(str(v)) for v in composites), Decimal(0)) / Decimal(n), 3
    )
    funding = {"independent": 0, "industry": 0, "government": 0, "unknown": 0}
    methods: dict[str, int] = {}
    for source in empirical:
        score = source["scores"]["independence"]
        # Part 5.6 intentionally uses the narrower NIH/NSF/"government"
        # bucket test, even though Part 5.2 gives 0.8 to other public agencies
        # and major foundations as well.
        matched_gov = (
            source["trace"].get("independence", {}).get("government_bucket_match")
        )
        if score >= 0.7 and matched_gov:
            bucket = "government"
        elif score >= 0.7:
            bucket = "independent"
        elif score <= 0.3:
            bucket = "industry"
        else:
            bucket = "unknown"
        funding[bucket] += 1
        method = (source["trace"].get("methodology", {}).get("inputs") or {}).get(
            "normalized_type", "unknown"
        )
        methods[method] = methods.get(method, 0) + 1
    red_ratio, ret_ratio, pred_ratio = red / n, retractions / n, predatory / n
    if ret_ratio > 0.10 or pred_ratio > 0.15:
        health = "heavily_compromised"
    elif red_ratio > 0.30 or ret_ratio > 0.05:
        health = "compromised"
    elif red_ratio > 0.15:
        health = "concerning"
    else:
        health = "healthy"
    return {
        "total_sources": total,
        "empirical_sources": n,
        "nonempirical_sources": total - n,
        "nonempirical_only": False,
        "sources_with_red_flags": red,
        "red_flag_ratio": red_ratio,
        "retractions": retractions,
        "retraction_ratio": ret_ratio,
        "predatory_journals": predatory,
        "predatory_ratio": pred_ratio,
        "average_composite_reliability": avg,
        "funding_distribution": funding,
        "methodology_distribution": methods,
        "evidence_base_health": health,
    }


def _pattern(
    playbook: str, confidence: str, evidence: list[Any], description: str
) -> dict[str, Any]:
    return {
        "playbook": playbook,
        "confidence": confidence,
        "evidence": evidence,
        "description": description,
    }


def detect_patterns(scored_sources: list[dict[str, Any]]) -> dict[str, Any]:
    empirical = [s for s in scored_sources if s.get("evidence_type") == "empirical"]
    n = len(empirical)
    if n == 0:
        return {
            "patterns_detected": [],
            "pattern_count": 0,
            "overall_manipulation_level": "none_detected",
            "playbooks_matched": [],
            "denominator": 0,
            "note": "No empirical sources; detectors omitted.",
        }
    ids = lambda values: [s["source_id"] for s in values]
    patterns: list[dict[str, Any]] = []
    pred = [s for s in empirical if "predatory_journal" in s.get("red_flags", [])]
    pred_ratio = len(pred) / n
    if pred_ratio > 0.10:
        patterns.append(
            _pattern(
                "predatory_flood",
                "high" if pred_ratio > 0.20 else "medium",
                ids(pred),
                f"{len(pred)}/{n} empirical sources are predatory ({pred_ratio:.3f}).",
            )
        )
    interested = [
        s
        for s in empirical
        if s.get("trace", {})
        .get("independence", {})
        .get("matched_entities", {})
        .get("interest")
    ]
    high_ind = [
        s
        for s in empirical
        if s["scores"].get("independence") is not None
        and s["scores"]["independence"] >= 0.7
    ]
    if interested and high_ind and len(interested) / n > 0.40:
        patterns.append(
            _pattern(
                "tobacco",
                "medium",
                ids(interested),
                f"Interested-funder sources are {len(interested)}/{n} ({len(interested) / n:.3f}) and at least one source has independence >= 0.7.",
            )
        )
    retracted = [
        s for s in empirical if "retracted_or_concern" in s.get("red_flags", [])
    ]
    if retracted:
        patterns.append(
            _pattern(
                "retraction_contamination",
                "high",
                ids(retracted),
                f"{len(retracted)} empirical source(s) are retracted or under an expression of concern.",
            )
        )
    low_ind = [
        s
        for s in empirical
        if s["scores"].get("independence") is not None
        and s["scores"]["independence"] < 0.3
    ]
    low_ind_ratio = len(low_ind) / n
    if low_ind_ratio > 0.30:
        patterns.append(
            _pattern(
                "astroturf",
                "low" if low_ind_ratio < 0.50 else "medium",
                ids(low_ind),
                f"Low-independence sources are {len(low_ind)}/{n} ({low_ind_ratio:.3f}).",
            )
        )
    weak = [
        s
        for s in empirical
        if s["scores"].get("methodology") is not None
        and s["scores"]["methodology"] < 0.4
    ]
    strong = [
        s
        for s in empirical
        if s["scores"].get("methodology") is not None
        and s["scores"]["methodology"] >= 0.7
    ]
    if len(weak) > 2 * len(strong) and len(weak) > 5:
        patterns.append(
            _pattern(
                "selective_reporting",
                "low",
                ids(weak),
                f"Weak-method sources ({len(weak)}) exceed twice strong-method sources ({len(strong)}), with more than five weak sources.",
            )
        )
    stat_flags = {
        "p_value_borderline_suspicious",
        "p_value_exact_threshold",
        "implausibly_large_effect_size",
        "very_small_sample",
        "small_sample",
        "not_pre_registered",
    }
    stat_sources = [
        s
        for s in empirical
        if any(flag in stat_flags for flag in s.get("red_flags", []))
    ]
    p_flags = sum(
        flag in {"p_value_borderline_suspicious", "p_value_exact_threshold"}
        for s in empirical
        for flag in s.get("red_flags", [])
    )
    if len(stat_sources) / n > 0.20 and p_flags >= 3:
        patterns.append(
            _pattern(
                "p_hacking",
                "medium" if p_flags >= 5 else "low",
                ids(stat_sources),
                f"{len(stat_sources)}/{n} sources have statistical flags and there are {p_flags} borderline/exact-threshold p-value flags.",
            )
        )
    confidences = {p["confidence"] for p in patterns}
    if not patterns:
        level = "none_detected"
    elif "high" in confidences:
        level = "high"
    elif "medium" in confidences or len(patterns) >= 3:
        level = "moderate"
    else:
        level = "low"
    return {
        "patterns_detected": patterns,
        "pattern_count": len(patterns),
        "overall_manipulation_level": level,
        "playbooks_matched": [p["playbook"] for p in patterns],
        "denominator": n,
    }


def score_catalog(
    catalog: Any, landscape: Any, provenance: Any = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    raw_sources = catalog.get("sources") if isinstance(catalog, Mapping) else catalog
    if not isinstance(raw_sources, list):
        raise ScoreError("catalog must contain a list under 'sources'")
    if not raw_sources:
        raise ScoreError("catalog contains zero sources")
    normalized_landscape = load_landscape(landscape)
    entries = _provenance_entries(provenance)
    scored: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_sources, 1):
        if not isinstance(raw, Mapping):
            raise ScoreError(f"catalog source {index} is not an object")
        source = dict(raw)
        sid = _source_id(source, index)
        entry = entries.get(sid)
        first = _score_one(source, normalized_landscape, index)
        updated_source, field_refs, applied, skipped_uncited = _apply_provenance(
            source, entry
        )
        final = first
        if applied:
            final = _score_one(updated_source, normalized_landscape, index, field_refs)
            final["first_pass_scores"] = copy.deepcopy(first["scores"])
            final["updated_scores"] = copy.deepcopy(final["scores"])
            final["first_pass_trace"] = copy.deepcopy(first["trace"])
            final["updated_trace"] = copy.deepcopy(final["trace"])
            final["provenance_update"] = {
                "applied": True,
                "source_id": sid,
                "updated_fields": sorted(field_refs),
                "evidence_refs": field_refs,
                "skipped_uncited_fields": skipped_uncited,
            }
        elif skipped_uncited:
            final["provenance_update"] = {
                "applied": False,
                "reason": "uncited provenance updates skipped",
                "source_id": sid,
                "skipped_uncited_fields": skipped_uncited,
            }
        elif entry and entry.get("verified") is False:
            final["provenance_update"] = {
                "applied": False,
                "reason": "provenance entry marked unverified",
                "source_id": sid,
            }
        scored.append(final)
    scores = {
        "rubric_version": RUBRIC_VERSION,
        "scored_sources": scored,
        "aggregate": _aggregate(scored),
    }
    return scores, detect_patterns(scored)


def _write_json(path: str | Path, payload: Any) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    # Never leave a partially written phase artifact if the process is
    # interrupted. The temporary file is created beside the destination so
    # os.replace remains atomic on the same filesystem.
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", dir=str(target.parent), text=True
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, target)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Score an Aletheia source catalog deterministically"
    )
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--landscape", required=True)
    parser.add_argument("--scores", required=True)
    parser.add_argument("--patterns", required=True)
    parser.add_argument("--provenance")
    args = parser.parse_args(argv)
    try:
        catalog = _load_json(args.catalog)
        landscape = load_landscape(args.landscape)
        provenance = _load_json(args.provenance) if args.provenance else None
        scores, patterns = score_catalog(catalog, landscape, provenance)
        _write_json(args.scores, scores)
        _write_json(args.patterns, patterns)
    except ScoreError as exc:
        print(f"score.py: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
