"""
QuizerAI — AI Features Module
==============================

Three interconnected AI features that share a common data layer:

1. **Quiz Generator** (``app.ai.quiz_generator``)
   LangGraph 6-node workflow: input → validate → RAG retrieval → Claude generation
   → quality check → format & save.  Produces original board-exam-style questions.

2. **AI Tutor** (``app.ai.tutor``)
   Streaming real-time explanations via WebSocket.  Uses Claude Haiku for low
   latency.  5 help types: hint, explanation, worked_example, rephrase,
   related_concept.

3. **AI Analytics** (``app.ai.analytics``)
   LangGraph 4-node workflow: aggregate performance → classify gaps → generate
   insights → update learning profile.  Runs in background after every quiz.

Shared utilities:
  - ``app.ai.embeddings`` — OpenAI embedding service with Redis caching
"""
