"""
Dataset Validator — Quality checks on extracted question data.

Validates:
  - Required fields are present and non-empty
  - question_type is one of the valid types
  - difficulty is one of the valid levels
  - MCQs have exactly 4 options
  - No duplicate question_ids
  - Minimum question count threshold

Usage (CLI):
    python -m app.ai.data_pipeline.validate_dataset \\
        --input ./questions_dataset.json \\
        --min-questions 5000

Usage (Python):
    from app.ai.data_pipeline.validate_dataset import validate_dataset
    report = validate_dataset(questions_list)
"""

import json
import logging
from collections import Counter
from pathlib import Path

logger = logging.getLogger(__name__)

VALID_TYPES = {"MCQ", "Short Answer", "Long Answer", "Numerical"}
VALID_DIFFICULTIES = {"Easy", "Moderate", "Hard"}
REQUIRED_FIELDS = {"question_id", "question_text", "question_type", "metadata"}


def validate_dataset(
    questions: list[dict],
    min_questions: int = 100,
) -> dict:
    """
    Run quality checks on the extracted question dataset.

    Args:
        questions: List of question dicts to validate.
        min_questions: Minimum required count (fails if below this).

    Returns:
        A report dict with:
          - total: total questions
          - valid: count of valid questions
          - errors: list of error strings
          - warnings: list of warning strings
          - by_type: counts per question_type
          - by_difficulty: counts per difficulty
          - by_class: counts per class level
    """
    errors: list[str] = []
    warnings: list[str] = []
    valid_count = 0
    seen_ids: set[str] = set()

    type_counter: Counter = Counter()
    diff_counter: Counter = Counter()
    class_counter: Counter = Counter()

    for i, q in enumerate(questions):
        q_errors: list[str] = []

        # ── Required fields ───────────────────────────────────────────────
        for field in REQUIRED_FIELDS:
            if not q.get(field):
                q_errors.append(f"missing '{field}'")

        # ── Duplicate check ───────────────────────────────────────────────
        qid = q.get("question_id", "")
        if qid in seen_ids:
            q_errors.append(f"duplicate question_id '{qid}'")
        seen_ids.add(qid)

        # ── Type validation ───────────────────────────────────────────────
        qtype = q.get("question_type", "")
        if qtype not in VALID_TYPES:
            q_errors.append(f"invalid question_type '{qtype}'")
        else:
            type_counter[qtype] += 1

        # ── Difficulty validation ─────────────────────────────────────────
        diff = q.get("difficulty", "")
        if diff not in VALID_DIFFICULTIES:
            q_errors.append(f"invalid difficulty '{diff}'")
        else:
            diff_counter[diff] += 1

        # ── MCQ option check ──────────────────────────────────────────────
        if qtype == "MCQ":
            options = q.get("options")
            if not options:
                q_errors.append("MCQ missing options")
            elif isinstance(options, dict) and len(options) != 4:
                q_errors.append(f"MCQ has {len(options)} options (need 4)")

        # ── Metadata check ────────────────────────────────────────────────
        meta = q.get("metadata", {})
        if isinstance(meta, dict):
            class_counter[meta.get("class", "unknown")] += 1
            if not meta.get("subject"):
                warnings.append(f"Q{i}: metadata missing 'subject'")

        # ── Track results ─────────────────────────────────────────────────
        if q_errors:
            errors.append(f"Q{i} ({qid}): {'; '.join(q_errors)}")
        else:
            valid_count += 1

    # ── Global checks ─────────────────────────────────────────────────────
    if len(questions) < min_questions:
        errors.insert(
            0,
            f"Only {len(questions)} questions (minimum required: {min_questions})",
        )

    report = {
        "total": len(questions),
        "valid": valid_count,
        "invalid": len(questions) - valid_count,
        "errors": errors[:50],  # cap at 50 to avoid noise
        "warnings": warnings[:20],
        "by_type": dict(type_counter),
        "by_difficulty": dict(diff_counter),
        "by_class": dict(class_counter),
        "passed": len(errors) == 0,
    }

    if report["passed"]:
        logger.info(
            "Validation PASSED: %d/%d questions valid", valid_count, len(questions),
        )
    else:
        logger.warning(
            "Validation FAILED: %d errors, %d/%d valid",
            len(errors), valid_count, len(questions),
        )

    return report


# ── CLI entry point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    import sys

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    parser = argparse.ArgumentParser(description="Validate extracted question dataset")
    parser.add_argument("--input", required=True, help="JSON file to validate")
    parser.add_argument("--min-questions", type=int, default=100, help="Minimum count")

    args = parser.parse_args()

    path = Path(args.input)
    if not path.exists():
        print(f"File not found: {args.input}")
        sys.exit(1)

    with open(path, "r", encoding="utf-8") as f:
        questions = json.load(f)

    report = validate_dataset(questions, min_questions=args.min_questions)

    print(f"\n{'='*60}")
    print(f"Validation Report")
    print(f"{'='*60}")
    print(f"Total:   {report['total']}")
    print(f"Valid:   {report['valid']}")
    print(f"Invalid: {report['invalid']}")
    print(f"Status:  {'PASSED' if report['passed'] else 'FAILED'}")
    print(f"\nBy type:       {report['by_type']}")
    print(f"By difficulty: {report['by_difficulty']}")
    print(f"By class:      {report['by_class']}")

    if report["errors"]:
        print(f"\nFirst {min(10, len(report['errors']))} errors:")
        for err in report["errors"][:10]:
            print(f"  - {err}")

    sys.exit(0 if report["passed"] else 1)
