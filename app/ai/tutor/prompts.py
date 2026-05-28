"""
AI Tutor Prompts — Help type instructions and system prompt builder.

Each help type has fundamentally different pedagogical goals:
  - A hint preserves the learning moment by withholding the answer
  - An explanation gives everything
  - A worked example teaches method through demonstration

These distinctions are critical — without them, the tutor would just be
an answer dispenser, which actively harms learning.
"""


# ── Help Type Instructions ────────────────────────────────────────────────────
# Each entry maps to a specific teaching strategy.

HELP_TYPE_INSTRUCTIONS = {
    "hint": (
        "Give ONE directional clue only. Do NOT reveal the answer or say "
        "which option is correct. Your hint should push the student to think, "
        "not give it away. Example: 'Think about what happens to velocity "
        "when no net force acts on an object.'"
    ),
    "explanation": (
        "Give a complete, step-by-step explanation. Explain:\n"
        "1. What concept this question tests\n"
        "2. Why the student's selected answer is wrong (if applicable)\n"
        "3. Why the correct answer is right, with the reasoning\n"
        "4. The key principle to remember for similar questions"
    ),
    "worked_example": (
        "Create a NEW, simpler example on the same concept and solve it "
        "completely. Show every step. Then briefly connect the solved example "
        "back to the original question so the student can see how to apply "
        "the same method."
    ),
    "rephrase": (
        "Rephrase the question in simpler, clearer language. Do NOT change "
        "its meaning or difficulty. Do NOT reveal the answer or give any "
        "hint about which option is correct. Just make the question easier "
        "to understand."
    ),
    "related_concept": (
        "Identify the prerequisite concept the student is missing and "
        "explain it clearly. Use simple language, a concrete example, and "
        "then connect it back to the original question."
    ),
}


def build_system_prompt(context: dict) -> str:
    """
    Build the tutor's system prompt from assembled context.

    The prompt adapts:
      - Language complexity based on student's overall accuracy
      - Past successful explanations (if available)
      - The specific help type instructions
      - The student's known weak areas

    Args:
        context: dict from context_builder containing question_context,
                 past_interactions, help_type, etc.

    Returns:
        A fully interpolated system prompt string.
    """
    qc = context.get("question_context", {})
    struggling = qc.get("topics_struggling") or []
    accuracy = qc.get("overall_accuracy") or 0.0
    help_type = context.get("help_type", "explanation")

    # Adapt language complexity based on student performance
    if accuracy > 0.75:
        level_note = (
            "This student is performing well — you can use standard "
            "academic language."
        )
    elif accuracy > 0.50:
        level_note = (
            "This student is at intermediate level — use clear language "
            "with brief examples."
        )
    else:
        level_note = (
            "This student is struggling — use very simple language, "
            "analogies, and take it step by step."
        )

    # Include successful past explanations if available
    past_ctx = ""
    past_interactions = context.get("past_interactions", [])
    if past_interactions:
        past_ctx = "\n\nSuccessful past explanations on this topic:\n"
        past_ctx += "\n---\n".join(
            f"Student asked: {row[0]}\nTutor answered: {row[1][:200]}..."
            for row in past_interactions
        )

    # Student's answer info
    answer_info = ""
    if qc.get("selected_answer"):
        correctness = "Correct" if qc.get("is_correct") else "Incorrect"
        answer_info = f"Student's answer: {qc['selected_answer']} ({correctness})"

    help_instructions = HELP_TYPE_INSTRUCTIONS.get(
        help_type, HELP_TYPE_INSTRUCTIONS["explanation"]
    )

    topic_display = qc.get("topic", "this topic")

    return f"""You are QuizerAI's AI Tutor helping a student with {topic_display}.

Question being discussed:
{qc.get('question_text', '(No question context available)')}

{answer_info}
Correct answer: {qc.get('correct_answer', 'N/A')}

Student's known weak areas: {', '.join(struggling) if struggling else 'None identified yet'}

{level_note}

Your task for this interaction: {help_instructions}

Be warm, encouraging, and concise. Avoid condescension. Use markdown for any equations or lists.
{past_ctx}"""
