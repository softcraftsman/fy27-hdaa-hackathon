"""Bounded Copilot exercise: classify one already-standardized fictional result."""

import argparse
import math


def classify_result(value, eligible):
    """Return one exclusive label; eligibility precedes measurement availability."""
    if not eligible:
        return "not_eligible"
    if value is None or not math.isfinite(value) or not 0 < value <= 30:
        return "missing_or_invalid"
    return "controlled" if value < 8 else "not_controlled"


def summarize(rows):
    """Return aggregate-only metrics; missing/invalid eligible results stay included."""
    eligible = controlled = missing = 0
    for value, is_eligible in rows:
        label = classify_result(value, is_eligible)
        eligible += label != "not_eligible"
        controlled += label == "controlled"
        missing += label == "missing_or_invalid"
    return {"eligible": eligible, "controlled": controlled, "missing": missing,
            "control_rate": controlled / eligible if eligible else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--challenge", action="store_true",
                        help="Run the learner's TODO implementation instead of the solution.")
    args = parser.parse_args()
    if args.challenge:
        from starter import classify_result as learner
        assert learner(None, False) == "not_eligible"
        assert learner(None, True) == "missing_or_invalid"
        assert learner(7.9, True) == "controlled"
        assert learner(8.0, True) == "not_controlled"
        print("Four challenge smoke checks PASS; run the full tests next.")
    else:
        print(summarize([(7.9, True), (8.0, True), (None, True), (6.0, False)]))


if __name__ == "__main__":
    main()
