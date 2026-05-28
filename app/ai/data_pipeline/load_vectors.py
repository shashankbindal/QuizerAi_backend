"""
Vector Loader — Ingest structured questions with embeddings into pgvector.

Takes the JSON output from ``extract_questions.py`` and:
  1. Computes embeddings in batches of 100 (OpenAI limit per request)
  2. Inserts into ``ai_questions`` table via SQLAlchemy
  3. Skips duplicates using ON CONFLICT DO NOTHING on question_id

Usage (CLI):
    python -m app.ai.data_pipeline.load_vectors --input ./questions_dataset.json

Usage (Python):
    from app.ai.data_pipeline.load_vectors import load_questions
    load_questions(questions_list)
"""

import json
import logging
from pathlib import Path

from app.ai.embeddings import embed_batch
from app.database.session import SessionLocal
from app.models.ai_question_bank import AIQuestion

logger = logging.getLogger(__name__)


def load_questions(questions: list[dict], batch_size: int = 100) -> int:
    """
    Ingest questions with embeddings into the ai_questions table.

    Processes in batches of ``batch_size`` (default 100, matching the
    OpenAI embedding API limit).

    Args:
        questions: List of structured question dicts from the extractor.
        batch_size: Number of questions to embed + insert per batch.

    Returns:
        Total number of questions successfully inserted.
    """
    total_loaded = 0

    for i in range(0, len(questions), batch_size):
        batch = questions[i : i + batch_size]

        # ── Compute embeddings ────────────────────────────────────────────
        texts = [q["question_text"] for q in batch]
        try:
            vectors = embed_batch(texts)
        except Exception as exc:
            logger.error("Embedding batch %d failed: %s", i // batch_size, exc)
            continue

        # ── Insert into database ──────────────────────────────────────────
        db = SessionLocal()
        batch_count = 0
        try:
            for q, vector in zip(batch, vectors):
                # Check if question_id already exists (skip duplicates)
                existing = (
                    db.query(AIQuestion)
                    .filter(AIQuestion.question_id == q["question_id"])
                    .first()
                )
                if existing:
                    continue

                row = AIQuestion(
                    question_id=q["question_id"],
                    question_text=q["question_text"],
                    question_type=q["question_type"],
                    difficulty=q.get("difficulty", "Moderate"),
                    topic=q.get("topic"),
                    subtopic=q.get("subtopic"),
                    marks=q.get("marks", 1),
                    options=q.get("options"),
                    correct_answer=q.get("correct_answer"),
                    explanation=q.get("explanation"),
                    question_meta=q.get("metadata", {}),
                    embedding=vector,
                )
                db.add(row)
                batch_count += 1

            db.commit()
            total_loaded += batch_count

            logger.info(
                "Loaded batch %d: %d/%d questions (total: %d/%d)",
                i // batch_size + 1,
                batch_count, len(batch),
                total_loaded, len(questions),
            )

        except Exception as exc:
            db.rollback()
            logger.error("Batch insert failed: %s", exc, exc_info=True)

        finally:
            db.close()

    logger.info("Load complete: %d/%d questions inserted", total_loaded, len(questions))
    return total_loaded


# ── CLI entry point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    import sys

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    parser = argparse.ArgumentParser(description="Load questions into pgvector")
    parser.add_argument("--input", required=True, help="JSON file from extract_questions")

    args = parser.parse_args()

    path = Path(args.input)
    if not path.exists():
        print(f"File not found: {args.input}")
        sys.exit(1)

    with open(path, "r", encoding="utf-8") as f:
        questions = json.load(f)

    print(f"Loading {len(questions)} questions...")
    loaded = load_questions(questions)
    print(f"Done. {loaded} questions loaded into ai_questions table.")
    sys.exit(0)
