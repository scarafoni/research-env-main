#!/usr/bin/env python3
"""
search_claims.py — search canonical claims in the knowledge base.

Usage:
    python3 search_claims.py "rollback time"
    python3 search_claims.py "performance" --all       # include non-canonical
    python3 search_claims.py "security" --limit 5

Output (one claim per result):
    [claim-NNNN] (CONFIDENCE) <claim text>
"""

import sys
import os
import re
import argparse

CLAIMS_DIR = os.path.join(os.path.dirname(__file__), "claims")

CONFIDENCE_ORDER = ["ESTABLISHED", "STRONG", "MODERATE", "PRELIMINARY", "SPECULATIVE"]


def parse_claim(path):
    with open(path, encoding="utf-8") as f:
        raw = f.read()

    # Split frontmatter from body
    if not raw.startswith("---"):
        return None
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return None

    fm_text = parts[1]
    body = parts[2].strip()
    if not body:
        return None

    # Parse key fields (avoid pulling in PyYAML for portability)
    def get(key):
        m = re.search(rf"^{key}:\s*(.+)$", fm_text, re.MULTILINE)
        return m.group(1).strip() if m else ""

    return {
        "id": get("id"),
        "cluster": get("cluster"),
        "status": get("status"),
        "confidence": get("confidence"),
        "body": body,
        "path": os.path.relpath(path, os.path.dirname(__file__)),
    }


def search(query, canonical_only=True, limit=20):
    terms = query.lower().split()
    results = []

    for root, _, files in os.walk(CLAIMS_DIR):
        for fname in files:
            if not fname.endswith(".md") or fname == ".gitkeep":
                continue
            claim = parse_claim(os.path.join(root, fname))
            if claim is None:
                continue
            if canonical_only and claim["status"] != "canonical":
                continue

            # Match: all terms must appear somewhere in body or cluster
            haystack = (claim["body"] + " " + claim["cluster"]).lower()
            if all(t in haystack for t in terms):
                results.append(claim)

    # Sort by confidence tier
    def confidence_rank(c):
        try:
            return CONFIDENCE_ORDER.index(c["confidence"])
        except ValueError:
            return len(CONFIDENCE_ORDER)

    results.sort(key=confidence_rank)
    return results[:limit]


def main():
    parser = argparse.ArgumentParser(description="Search canonical claims")
    parser.add_argument("query", help="Search terms")
    parser.add_argument("--all", action="store_true", help="Include non-canonical claims")
    parser.add_argument("--limit", type=int, default=20, help="Max results (default 20)")
    args = parser.parse_args()

    results = search(args.query, canonical_only=not args.all, limit=args.limit)

    if not results:
        print(f"No {'canonical ' if not args.all else ''}claims found for: {args.query}")
        sys.exit(0)

    print(f"Found {len(results)} claim(s) for '{args.query}':\n")
    for r in results:
        print(f"[{r['id']}] ({r['confidence']}) {r['body']}")
        print()


if __name__ == "__main__":
    main()
