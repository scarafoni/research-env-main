#!/usr/bin/env python3
"""verify.py — epistemic gate over claims/.

One of THREE gates with non-overlapping concerns (see .llmwiki/README.md):

  - `llmwiki lint` / review policy  → wiki/, .llmwiki/ : page GENERATION QUALITY
  - `factbase check`                → claims/          : fact-level CONTRADICTION
  - verify.py (this file)           → claims/          : frontmatter EPISTEMIC INVARIANTS

This gate validates ONLY the structural/epistemic integrity of claim files under
claims/. It does NOT do contradiction detection (factbase's job) or page-quality
checks (llmwiki's job).

Invariants enforced:
  1. Each claim sits in a valid framing folder        (claims/<framing>/...).
  2. Each claim has a valid confidence tier.
  3. Each claim has >=1 citation that resolves to a real sources/ file.
  4. A settled claim (status canonical|superseded) has settled_by + settled_at.
  5. Claim IDs are unique across claims/.
  6. At most ONE canonical claim per cluster (two canonicals => arbitration needed).
  7. status is one of the allowed values; defaults to "candidate" if absent.
  8. If frontmatter carries a `framing` field, it MUST match the parent folder.

Exit codes:  0 = clean | 1 = validation errors | 2 = fatal (no claims/ dir).

Run from repo root:  python3 verify.py
"""

import hashlib
import pathlib
import sys

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parent
CLAIMS_DIR = REPO_ROOT / "claims"
SOURCES_DIR = REPO_ROOT / "sources"

# --- allowed-value constants (single source of truth) ---------------------
FRAMINGS = {
    "what-it-is",
    "what-it-does",
    "what-it-promises",
    "architecture",
    "deployment",
}
TIERS = {"ESTABLISHED", "STRONG", "MODERATE", "PRELIMINARY"}
STATUSES = {"candidate", "canonical", "superseded", "rejected"}
SETTLED_STATUSES = {"canonical", "superseded"}
REQUIRED_KEYS = {"id", "cluster", "confidence", "sources"}


def parse_frontmatter(path):
    """Return (frontmatter_dict, error_str). Exactly one is None."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None, "missing YAML frontmatter (no leading '---')"
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None, "malformed frontmatter (no closing '---')"
    try:
        fm = yaml.safe_load(parts[1])
    except yaml.YAMLError as exc:
        return None, f"invalid YAML frontmatter: {exc}"
    if not isinstance(fm, dict):
        return None, "frontmatter is not a mapping"
    return fm, None


def find_claim_files():
    return sorted(p for p in CLAIMS_DIR.rglob("*.md") if p.name != ".gitkeep")


def check_claim(path, errors, ids, canonical_by_cluster):
    rel = path.relative_to(REPO_ROOT)

    # Invariant 1: valid framing folder (immediate parent of the file).
    framing = path.parent.name
    if framing not in FRAMINGS:
        errors.append(f"{rel}: not in a valid framing folder (got '{framing}', "
                      f"allowed: {sorted(FRAMINGS)})")

    fm, err = parse_frontmatter(path)
    if err:
        errors.append(f"{rel}: {err}")
        return
    fm = fm or {}

    missing = REQUIRED_KEYS - fm.keys()
    if missing:
        errors.append(f"{rel}: frontmatter missing keys: {sorted(missing)}")

    # Invariant 8: frontmatter framing (if present) must match the folder.
    if "framing" in fm and fm["framing"] != framing:
        errors.append(f"{rel}: frontmatter framing '{fm['framing']}' != "
                      f"folder '{framing}'")

    # Invariant 2: confidence tier.
    if fm.get("confidence") not in TIERS:
        errors.append(f"{rel}: bad/missing confidence "
                      f"'{fm.get('confidence')}' (allowed: {sorted(TIERS)})")

    # Invariant 3: >=1 citation, each resolving to a real sources/ file.
    sources = fm.get("sources") or []
    if not sources:
        errors.append(f"{rel}: needs >=1 citation in 'sources'")
    for s in sources:
        src = s.get("src") if isinstance(s, dict) else s
        if not src:
            errors.append(f"{rel}: source entry missing 'src'")
            continue
        if not (REPO_ROOT / src).exists():
            errors.append(f"{rel}: dangling citation -> '{src}' (no such file)")
        elif isinstance(s, dict) and "sha256" in s and s["sha256"] != "PENDING-EXTRACTION":
            # Snapshot-rot detection: warn if the cited source's current hash
            # diverges from the hash stamped at distillation time.
            body = _source_body(REPO_ROOT / src)
            actual = hashlib.sha256(body.encode("utf-8")).hexdigest()
            if actual != s["sha256"]:
                print(f"WARN {rel}: source '{src}' sha256 drift "
                      f"(claim {s['sha256'][:12]}.. vs current {actual[:12]}..) "
                      f"-> consider re-distilling", file=sys.stderr)

    # Invariant 7: status.
    status = fm.get("status", "candidate")
    if status not in STATUSES:
        errors.append(f"{rel}: bad status '{status}' (allowed: {sorted(STATUSES)})")

    # Invariant 4: settled claims need approver + timestamp.
    if status in SETTLED_STATUSES:
        if not fm.get("settled_by") or not fm.get("settled_at"):
            errors.append(f"{rel}: status '{status}' requires "
                          f"settled_by + settled_at")

    # Invariant 5: unique IDs.
    cid = fm.get("id")
    if cid:
        if cid in ids:
            errors.append(f"{rel}: duplicate claim id '{cid}'")
        ids.add(cid)

    # Invariant 6: track canonical-per-cluster.
    if status == "canonical":
        cluster = fm.get("cluster")
        if cluster:
            canonical_by_cluster.setdefault(cluster, []).append(str(rel))


def _source_body(path):
    """Return the post-frontmatter body of a source file (for hashing)."""
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            return parts[2].lstrip("\n")
    return text


def main():
    if not CLAIMS_DIR.is_dir():
        print(f"FATAL: claims/ directory missing at {CLAIMS_DIR}")
        sys.exit(2)

    errors = []
    ids = set()
    canonical_by_cluster = {}

    files = find_claim_files()
    for path in files:
        check_claim(path, errors, ids, canonical_by_cluster)

    # Invariant 6: at most one canonical per cluster.
    for cluster, paths in canonical_by_cluster.items():
        if len(paths) > 1:
            errors.append(f"cluster '{cluster}': {len(paths)} canonical claims "
                          f"(must be exactly 1) -> {paths}")

    if errors:
        print(f"FAIL — {len(files)} claim files checked, {len(errors)} errors:")
        for err in errors:
            print(f"  {err}")
        sys.exit(1)

    print(f"OK — {len(files)} claim files checked, no errors.")


if __name__ == "__main__":
    main()
