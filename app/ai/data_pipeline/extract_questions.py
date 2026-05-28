"""
PDF Question Extractor — Extract structured questions from board exam PDFs.

Uses pdfplumber for text extraction + Claude Sonnet for intelligent
structuring.  Board exam PDFs have complex layouts (tables, two-column
text, diagrams with labels) that raw text extraction misses.  Claude
reads the raw text and intelligently identifies question boundaries,
option labels, and marks allocations.

Usage (CLI):
    python -m app.ai.data_pipeline.extract_questions \\
        --pdf-dir ./pdfs \\
        --output ./questions_dataset.json

Usage (Python):
    from app.ai.data_pipeline.extract_questions import extract_from_pdf
    questions = extract_from_pdf("path/to/paper.pdf", metadata)
"""

import json
import logging
from pathlib import Path

import pdfplumber

from app.ai.clients import get_anthropic_client
from app.core.config import settings

logger = logging.getLogger(__name__)


def extract_from_pdf(pdf_path: str, metadata: dict) -> list[dict]:
    """
    Extract all questions from a single board exam PDF.

    Args:
        pdf_path: Path to the PDF file.
        metadata: Dict with keys: class, subject, board, year.
                  Example: {"class": "10", "subject": "Physics", "board": "CBSE", "year": "2023"}

    Returns:
        List of structured question dicts ready for ingestion.

    Raises:
        FileNotFoundError: If the PDF doesn't exist.
        json.JSONDecodeError: If Claude's response can't be parsed.
    """
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    # ── Step 1: Extract raw text ──────────────────────────────────────────
    logger.info("Extracting text from %s", path.name)
    with pdfplumber.open(str(path)) as pdf:
        full_text = "\n".join(
            page.extract_text() or "" for page in pdf.pages
        )

    if not full_text.strip():
        logger.warning("PDF appears empty or is image-only: %s", path.name)
        return []

    # ── Step 2: Claude structures the raw text ────────────────────────────
    prompt = f"""Extract ALL questions from this CBSE board exam paper.
Return ONLY a valid JSON array — no markdown, no explanation.

Paper details: Class {metadata['class']}, {metadata['subject']}, {metadata['board']}, {metadata['year']}

For each question include:
- question_id: "{metadata['class']}_{metadata['subject'][:3].upper()}_{metadata['year']}_<TYPE>_<NUM>"
  where TYPE is MCQ/SA/LA/NUM and NUM is sequential
- question_text: complete, clean question text
- question_type: "MCQ" | "Short Answer" | "Long Answer" | "Numerical"
- difficulty: infer from marks — 1 mark = Easy, 2-3 marks = Moderate, 4-5 marks = Hard
- topic: chapter or unit name
- subtopic: specific concept within the topic
- marks: integer
- options: dict for MCQs ({{"A": "...", "B": "...", "C": "...", "D": "..."}}) or null
- correct_answer: answer text or option letter (if available in the paper)
- explanation: worked solution if available, otherwise null
- metadata: {json.dumps(metadata)}

Exam content:
{full_text[:100000]}"""

    client = get_anthropic_client()

    logger.info(
        "Sending %d chars to Claude for structuring (%s)",
        len(full_text[:100000]), path.name,
    )

    message = client.messages.create(
        model=settings.AI_QUIZ_MODEL,
        max_tokens=16000,
        messages=[{"role": "user", "content": prompt}],
    )

    response_text = message.content[0].text.strip()

    # Strip markdown code fences if present
    if response_text.startswith("```"):
        response_text = response_text.split("```")[1]
        if response_text.startswith("json"):
            response_text = response_text[4:]
        response_text = response_text.strip()

    questions = json.loads(response_text)

    logger.info(
        "Extracted %d questions from %s (tokens: in=%d out=%d)",
        len(questions), path.name,
        message.usage.input_tokens, message.usage.output_tokens,
    )

    return questions


def extract_from_directory(pdf_dir: str, metadata_template: dict) -> list[dict]:
    """
    Extract questions from all PDFs in a directory.

    The metadata_template is used as a base; ``year`` is inferred from
    the filename if it contains a 4-digit number.

    Args:
        pdf_dir: Path to directory containing PDF files.
        metadata_template: Base metadata (class, subject, board).

    Returns:
        Combined list of all extracted questions.
    """
    import re

    pdf_path = Path(pdf_dir)
    all_questions: list[dict] = []

    for pdf_file in sorted(pdf_path.glob("*.pdf")):
        # Try to infer year from filename
        metadata = metadata_template.copy()
        year_match = re.search(r"(20\d{2})", pdf_file.stem)
        if year_match:
            metadata["year"] = year_match.group(1)

        try:
            questions = extract_from_pdf(str(pdf_file), metadata)
            all_questions.extend(questions)
            logger.info("  %s: %d questions", pdf_file.name, len(questions))
        except Exception as exc:
            logger.error("  %s: FAILED — %s", pdf_file.name, exc)

    logger.info(
        "Total extracted: %d questions from %d PDFs",
        len(all_questions), len(list(pdf_path.glob("*.pdf"))),
    )
    return all_questions


# ── CLI entry point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    import sys

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    parser = argparse.ArgumentParser(description="Extract questions from board exam PDFs")
    parser.add_argument("--pdf-dir", required=True, help="Directory containing PDF files")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--class-level", default="10", help="Class level: 10 or 12")
    parser.add_argument("--subject", required=True, help="Subject name")
    parser.add_argument("--board", default="CBSE", help="Board name")
    parser.add_argument("--year", default="2023", help="Default year if not in filename")

    args = parser.parse_args()

    metadata = {
        "class": args.class_level,
        "subject": args.subject,
        "board": args.board,
        "year": args.year,
    }

    questions = extract_from_directory(args.pdf_dir, metadata)

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(questions, f, indent=2, ensure_ascii=False)

    print(f"\nSaved {len(questions)} questions to {args.output}")
    sys.exit(0)
