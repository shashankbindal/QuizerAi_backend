"""
Node 4: Question Generator — Use Claude Sonnet (via Bedrock) to create original questions.

Why Claude Sonnet (not Haiku):
  Questions must be factually correct, difficulty-calibrated, and original.
  Haiku generates questions that copy references too closely or hallucinate
  incorrect answer choices.  Sonnet's higher reasoning ability is worth the
  extra cost for generation tasks.

Why "inspiration, not copy":
  If we just returned retrieved questions, this would be retrieval, not
  generation.  Claude creates new questions on the same topics and difficulty
  — meaning students always get fresh content even when the topic corpus
  is the same.
"""

import json
import logging
import time

from app.ai.clients import get_anthropic_client
from app.ai.quiz_generator.prompts import (
    build_generation_system_prompt,
    build_generation_user_prompt,
)
from app.ai.quiz_generator.state import QuizState
from app.core.config import settings

logger = logging.getLogger(__name__)


def _build_context_block(retrieved: list[dict]) -> str:
    """Format retrieved questions into a text block for the prompt."""
    if not retrieved:
        return "(No reference questions available — generate from your knowledge.)"

    parts = []
    for i, q in enumerate(retrieved[:5]):  # top 5 for prompt length
        part = f"Reference {i + 1}: {q.get('question_text', '')}"
        if q.get("options"):
            opts = q["options"]
            if isinstance(opts, str):
                opts = json.loads(opts)
            part += f"\nOptions: {json.dumps(opts)}"
        part += f"\nAnswer: {q.get('correct_answer', 'N/A')}"
        parts.append(part)

    return "\n\n".join(parts)


def _parse_llm_response(response_text: str) -> list[dict]:
    """
    Parse the LLM's JSON response, stripping markdown fences if present.

    Returns an empty list if parsing fails (the quality checker will
    score it as 0 and trigger a retry).
    """
    text = response_text.strip()

    # Strip markdown code fences: ```json ... ```
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()

    try:
        questions = json.loads(text)
        if isinstance(questions, list):
            return questions
        logger.warning("LLM returned JSON but not a list: %s", type(questions))
        return []
    except json.JSONDecodeError as exc:
        logger.error("Failed to parse LLM response as JSON: %s", exc)
        logger.debug("Raw response: %s", response_text[:500])
        return []


def generate_questions(state: QuizState) -> dict:
    """
    Call Claude Sonnet to generate original questions.

    If no reference context is available (empty question bank), the generator
    still works — it just generates from Claude's training knowledge without
    the RAG grounding.

    Returns ``generated_questions`` — a list of question dicts, or empty
    list on failure.
    """
    retrieved = state.get("retrieved_context", [])
    context_block = _build_context_block(retrieved)

    system_prompt = build_generation_system_prompt(
        class_level=state["class_level"],
        subject=state["subject"],
        question_type=state["question_type"],
        difficulty=state["difficulty"],
        num_questions=state["num_questions"],
    )

    user_prompt = build_generation_user_prompt(
        context_block=context_block,
        num_questions=state["num_questions"],
    )

    client = get_anthropic_client()
    start_time = time.time()

    try:
        message = client.messages.create(
            model=settings.AI_QUIZ_MODEL,
            max_tokens=4096,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )

        elapsed_ms = int((time.time() - start_time) * 1000)
        response_text = message.content[0].text
        questions = _parse_llm_response(response_text)

        logger.info(
            "Generated %d questions in %dms (model=%s, input_tokens=%d, output_tokens=%d)",
            len(questions),
            elapsed_ms,
            settings.AI_QUIZ_MODEL,
            message.usage.input_tokens,
            message.usage.output_tokens,
        )

        return {"generated_questions": questions}

    except Exception as exc:
        logger.error("Question generation failed: %s", exc, exc_info=True)
        return {"generated_questions": []}
