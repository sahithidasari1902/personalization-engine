#!/usr/bin/env python3
"""Demo CLI: generates one mock session per archetype, classifies each,
and prints a human-readable report.

Usage:
    python cli.py                 # uses ANTHROPIC_API_KEY if set, else rule fallback
    ANTHROPIC_API_KEY=sk-... python cli.py
"""

from __future__ import annotations

import json
import sys

from engine import generate_mock_session, classify_session
from engine.rules import STATE_DEFINITIONS

ARCHETYPES = ["browser", "comparer", "discount_seeker", "cart_abandoner", "loyal_customer"]


def print_report(archetype: str, report: dict) -> None:
    c = report["classification"]
    label = STATE_DEFINITIONS.get(c["state"], {}).get("label", c["state"])
    print(f"\n{'=' * 70}")
    print(f"Session generated as: {archetype:<18} -> classified as: {label}")
    print(f"{'=' * 70}")
    print(f"confidence: {c['confidence']:.2f}   source: {c.get('source', 'llm')}")
    if c.get("secondary_state"):
        print(f"secondary state: {c['secondary_state']}")
    print("evidence:")
    for e in c.get("evidence_summary", []):
        print(f"  - {e}")
    print(f"recommended action:\n  {c['recommended_action']}")
    print(f"rationale:\n  {c['rationale']}")
    if c.get("llm_error"):
        print(f"[note: LLM call failed, used fallback -- {c['llm_error']}]")


def main():
    seed = 42
    results = []
    for i, archetype in enumerate(ARCHETYPES):
        session = generate_mock_session(archetype=archetype, seed=seed + i)
        report = classify_session(session)
        print_report(archetype, report)
        results.append({"generated_as": archetype, **report})

    correct = sum(1 for r in results if r["classification"]["state"] == r["generated_as"])
    print(f"\n{'-' * 70}\naccuracy vs. generator ground truth: {correct}/{len(results)}")

    if "--json" in sys.argv:
        with open("last_run.json", "w") as f:
            json.dump(results, f, indent=2)
        print("full report written to last_run.json")


if __name__ == "__main__":
    main()
