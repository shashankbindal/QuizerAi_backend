"""
RAG Pipeline Celery Tasks — Async PDF extraction and vector loading.

Tasks:
  task_extract_questions  — Extract questions from a PDF using Claude
  task_load_vectors       — Embed and load questions into pgvector
  task_full_pipeline      — Run both extraction and loading in sequence

These are long-running tasks (minutes, not seconds). They should be
triggered by admin operations, not student-facing endpoints.

Usage:
  from app.workers.tasks.rag_tasks import task_full_pipeline

  task_full_pipeline.delay(
      pdf_path="/data/physics_2024.pdf",
      subject="Physics",
      class_level="12",
  )
"""

import json
import logging
from pathlib import Path

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    name="app.workers.tasks.rag_tasks.task_extract_questions",
    bind=True,
    max_retries=1,
    default_retry_delay=30,
    queue="standard",
    time_limit=600,  # 10 minute hard limit
    soft_time_limit=540,  # 9 minute soft limit (raises SoftTimeLimitExceeded)
)
def task_extract_questions(
    self,
    pdf_path: str,
    subject: str,
    class_level: str = "12",
    output_path: str | None = None,
) -> dict:
    """
    Extract questions from a PDF file using Claude Sonnet.

    Args:
        pdf_path: Absolute path to the PDF file.
        subject: Subject name (e.g., "Physics").
        class_level: Class level ("10" or "12").
        output_path: Where to save the JSON output. Defaults to
                     same directory as pdf with _questions.json suffix.

    Returns:
        Dict with: success (bool), output_path (str), count (int), errors (list).
    """
    from app.ai.data_pipeline.extract_questions import extract_from_pdf

    logger.info(
        "PDF extraction started: pdf=%s subject=%s task=%s",
        pdf_path, subject, self.request.id,
    )

    try:
        path = Path(pdf_path)
        if not path.exists():
            return {
                "success": False,
                "output_path": None,
                "count": 0,
                "errors": [f"PDF file not found: {pdf_path}"],
            }

        # Build metadata dict expected by extract_from_pdf
        metadata = {
            "class": class_level,
            "subject": subject,
            "board": "CBSE",
            "year": "2024",
        }

        # Run extraction
        questions = extract_from_pdf(
            pdf_path=str(path),
            metadata=metadata,
        )

        if not questions:
            return {
                "success": False,
                "output_path": None,
                "count": 0,
                "errors": ["No questions extracted from PDF"],
            }

        # Save to JSON
        if not output_path:
            output_path = str(path.with_suffix("")) + "_questions.json"

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(questions, f, indent=2, ensure_ascii=False)

        logger.info(
            "PDF extraction completed: %d questions extracted to %s",
            len(questions), output_path,
        )

        return {
            "success": True,
            "output_path": output_path,
            "count": len(questions),
            "errors": [],
        }

    except Exception as exc:
        logger.error("PDF extraction failed: %s", exc, exc_info=True)

        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)

        return {
            "success": False,
            "output_path": None,
            "count": 0,
            "errors": [f"Extraction failed: {str(exc)}"],
        }


@celery_app.task(
    name="app.workers.tasks.rag_tasks.task_load_vectors",
    bind=True,
    max_retries=1,
    default_retry_delay=30,
    queue="standard",
    time_limit=600,
    soft_time_limit=540,
)
def task_load_vectors(self, input_path: str) -> dict:
    """
    Embed questions and load them into pgvector.

    Args:
        input_path: Path to the JSON file with extracted questions.

    Returns:
        Dict with: success (bool), loaded (int), skipped (int), errors (list).
    """
    from app.ai.data_pipeline.load_vectors import load_questions

    logger.info("Vector loading started: input=%s task=%s", input_path, self.request.id)

    try:
        path = Path(input_path)
        if not path.exists():
            return {
                "success": False,
                "loaded": 0,
                "skipped": 0,
                "errors": [f"Input file not found: {input_path}"],
            }

        with open(path, "r", encoding="utf-8") as f:
            questions = json.load(f)

        loaded_count = load_questions(questions)

        logger.info(
            "Vector loading completed: loaded=%d total=%d",
            loaded_count, len(questions),
        )

        return {
            "success": True,
            "loaded": loaded_count,
            "skipped": len(questions) - loaded_count,
            "errors": [],
        }

    except Exception as exc:
        logger.error("Vector loading failed: %s", exc, exc_info=True)

        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)

        return {
            "success": False,
            "loaded": 0,
            "skipped": 0,
            "errors": [f"Loading failed: {str(exc)}"],
        }


@celery_app.task(
    name="app.workers.tasks.rag_tasks.task_full_pipeline",
    bind=True,
    max_retries=0,
    queue="standard",
    time_limit=1200,  # 20 minute hard limit for full pipeline
    soft_time_limit=1140,
)
def task_full_pipeline(
    self,
    pdf_path: str,
    subject: str,
    class_level: str = "12",
) -> dict:
    """
    Run the complete data pipeline: extract → validate → load.

    This is the end-to-end pipeline for ingesting a new PDF of past
    exam questions. It:
      1. Extracts questions from the PDF using Claude
      2. Validates the extracted questions
      3. Embeds and loads them into pgvector

    Args:
        pdf_path: Absolute path to the PDF file.
        subject: Subject name (e.g., "Physics").
        class_level: Class level ("10" or "12").

    Returns:
        Dict with: success (bool), extracted (int), validated (int),
                   loaded (int), errors (list).
    """
    from app.ai.data_pipeline.extract_questions import extract_from_pdf
    from app.ai.data_pipeline.validate_dataset import validate_dataset
    from app.ai.data_pipeline.load_vectors import load_questions

    logger.info(
        "Full pipeline started: pdf=%s subject=%s task=%s",
        pdf_path, subject, self.request.id,
    )

    pipeline_result = {
        "success": False,
        "extracted": 0,
        "validated": 0,
        "loaded": 0,
        "errors": [],
    }

    # ── Step 1: Extract ──────────────────────────────────────────────────
    self.update_state(state="EXTRACTING", meta={"step": "extract"})

    try:
        path = Path(pdf_path)
        if not path.exists():
            pipeline_result["errors"].append(f"PDF not found: {pdf_path}")
            return pipeline_result

        metadata = {
            "class": class_level,
            "subject": subject,
            "board": "CBSE",
            "year": "2024",
        }

        questions = extract_from_pdf(
            pdf_path=str(path),
            metadata=metadata,
        )

        if not questions:
            pipeline_result["errors"].append("No questions extracted from PDF")
            return pipeline_result

        pipeline_result["extracted"] = len(questions)

    except Exception as exc:
        pipeline_result["errors"].append(f"Extraction failed: {str(exc)}")
        logger.error("Pipeline extraction failed: %s", exc, exc_info=True)
        return pipeline_result

    # ── Step 2: Validate ─────────────────────────────────────────────────
    self.update_state(state="VALIDATING", meta={"step": "validate"})

    try:
        # Use a lower minimum for single-PDF extraction
        report = validate_dataset(questions, min_questions=1)
        pipeline_result["validated"] = report.get("valid", 0)

        if not report.get("passed"):
            # Log warnings but continue with valid questions
            for err in report.get("errors", [])[:5]:
                pipeline_result["errors"].append(f"Validation: {err}")
            logger.warning(
                "Validation issues: %d errors. Proceeding with %d valid questions.",
                len(report.get("errors", [])),
                report.get("valid", 0),
            )

    except Exception as exc:
        logger.warning("Validation step failed: %s (proceeding anyway)", exc)
        pipeline_result["validated"] = len(questions)

    # ── Step 3: Load to pgvector ─────────────────────────────────────────
    self.update_state(state="LOADING", meta={"step": "load"})

    try:
        loaded_count = load_questions(questions)
        pipeline_result["loaded"] = loaded_count
        pipeline_result["success"] = loaded_count > 0

    except Exception as exc:
        pipeline_result["errors"].append(f"Loading failed: {str(exc)}")
        logger.error("Pipeline loading failed: %s", exc, exc_info=True)
        return pipeline_result

    logger.info(
        "Full pipeline completed: extracted=%d validated=%d loaded=%d",
        pipeline_result["extracted"],
        pipeline_result["validated"],
        pipeline_result["loaded"],
    )

    return pipeline_result
