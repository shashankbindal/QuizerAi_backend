"""
AI Tutor — Real-time streaming explanations via WebSocket.

Uses Claude Haiku for low latency (target: first token < 800ms).

5 help types:
  - hint: one directional clue, doesn't reveal the answer
  - explanation: full concept breakdown with step-by-step reasoning
  - worked_example: new simpler example, solved completely, then connected back
  - rephrase: question reworded in clearer language, no hints given
  - related_concept: prerequisite concept the student is missing

Entry point:
  ``from app.ai.tutor.stream_handler import stream_tutor_response``
"""

from app.ai.tutor.stream_handler import stream_tutor_response  # noqa: F401
