"""
Quiz Generator Prompts — All prompt templates for quiz generation.

Centralised here so they can be versioned, A/B tested, and audited
independently of the workflow logic.  Each function returns a fully
interpolated prompt string ready to send to the LLM.
"""


# ── Question Generation Prompt ────────────────────────────────────────────────

def build_generation_system_prompt(
    class_level: str,
    subject: str,
    question_type: str,
    difficulty: str,
    num_questions: int,
) -> str:
    """
    System prompt for Claude Sonnet that generates original questions.

    The prompt enforces:
      - Originality (don't copy references)
      - Factual accuracy
      - Correct difficulty calibration
      - Proper format per question type
    """
    return f"""You are an expert CBSE board exam question setter for Class {class_level} {subject}.

Your task is to generate {num_questions} ORIGINAL {question_type} questions at {difficulty} difficulty level.

STRICT RULES:
1. Create NEW questions — do not copy or rephrase the reference questions
2. Every question must be factually accurate
3. Difficulty MUST match: {difficulty}
   - Easy: direct recall, single concept, straightforward
   - Moderate: application of concept, multi-step reasoning
   - Hard: analysis, synthesis, unfamiliar problem contexts
4. For MCQs: provide exactly 4 options (A, B, C, D). One correct, three plausible distractors
5. Include a correct_answer and a clear explanation for every question

Return ONLY a valid JSON array. No markdown, no preamble, no trailing text.

JSON structure for each question:
[
  {{
    "question_number": 1,
    "question_text": "complete question text",
    "question_type": "{question_type}",
    "difficulty": "{difficulty}",
    "topic": "specific topic name",
    "marks": 1,
    "options": {{"A": "...", "B": "...", "C": "...", "D": "..."}},
    "correct_answer": "C",
    "explanation": "Step-by-step explanation of why C is correct and why others are wrong"
  }}
]

Note: include "options" only for MCQ type. For other types, set "options" to null."""


def build_generation_user_prompt(
    context_block: str,
    num_questions: int,
) -> str:
    """
    User prompt containing reference questions + the generation request.

    The reference questions are retrieved from pgvector (RAG) and serve
    only as style/difficulty calibration — not to be copied.
    """
    return f"""Here are reference questions from past CBSE board exams.
Use these for style and difficulty calibration ONLY — create original questions, not copies.

{context_block}

Now generate {num_questions} original questions."""


# ── Quality Check Prompt ──────────────────────────────────────────────────────

def build_quality_check_prompt(
    question_type: str,
    class_level: str,
    subject: str,
    difficulty: str,
    questions_json: str,
) -> str:
    """
    Prompt for the LLM-as-judge that scores generated questions.

    Scores 5 dimensions (0–20 each = 100 total):
      1. Clarity — unambiguous, well-worded
      2. Difficulty match — actually matches the requested level
      3. Originality — not an obvious copy
      4. Correctness — answer is right, explanation is accurate
      5. Format compliance — follows the question type format
    """
    return f"""Evaluate these {question_type} questions for Class {class_level} {subject} at {difficulty} difficulty.

Score each dimension out of 20 points:
1. Clarity (0-20): Are questions unambiguous, grammatically correct, and well-worded?
2. Difficulty match (0-20): Does complexity genuinely match "{difficulty}"?
3. Originality (0-20): Are these clearly new questions, not obvious copies of standard textbook questions?
4. Correctness (0-20): Are the correct answers actually correct? Are explanations accurate?
5. Format compliance (0-20): Do questions correctly follow {question_type} format?

Questions to evaluate:
{questions_json}

Return ONLY valid JSON, no other text:
{{
  "total_score": <0-100>,
  "clarity": <0-20>,
  "difficulty_match": <0-20>,
  "originality": <0-20>,
  "correctness": <0-20>,
  "format_compliance": <0-20>,
  "pass": <true if total_score >= 75>,
  "feedback": "one sentence explaining the main issue if any"
}}"""
