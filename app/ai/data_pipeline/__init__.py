"""
Data Pipeline — PDF → JSON → pgvector.

Converts raw CBSE board exam PDFs into structured, embedded questions
that power the RAG retrieval in every quiz generation request.

Steps:
  1. extract_questions — PDF → structured JSON using Claude API
  2. validate_dataset  — Quality checks on extracted data
  3. load_vectors      — JSON → PostgreSQL with OpenAI embeddings

This is a one-time setup step (run before launch) and an annual step
(run when new board papers are released).
"""
