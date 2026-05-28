"""
Node 3: RAG Retriever — Fetch semantically similar questions from pgvector.

Why needed:
  Claude doesn't have CBSE board exam papers in its training data in a
  reliable, structured form.  By retrieving actual past questions from our
  question bank, we ground Claude's generation in real board exam style,
  vocabulary, and difficulty calibration.

We retrieve 3x the target count so the generator has variety to choose from.

Technical notes:
  - Uses SQLAlchemy + pgvector's cosine_distance operator
  - Sets ivfflat.probes = 5 (scans 5 of 100 clusters per query)
  - Filters by class, subject, question_type, and difficulty in SQL WHERE
  - The embedding is computed from the search query text (not the filters)
"""

import logging

from sqlalchemy import text as sa_text

from app.ai.embeddings import embed_text
from app.ai.quiz_generator.state import QuizState
from app.database.session import SessionLocal

logger = logging.getLogger(__name__)


def retrieve_context(state: QuizState) -> dict:
    """
    Query pgvector for similar reference questions.

    Returns ``retrieved_context`` — a list of dicts, each containing
    question details + similarity score.  Empty list if validation failed
    or no matches found.
    """
    # Skip if validation already failed
    if state.get("validation_errors"):
        logger.info("Skipping RAG retrieval — validation errors present")
        return {"retrieved_context": []}

    # Build a rich search query for better embedding quality
    query_parts = [state["subject"], state["question_type"], "questions"]
    if state.get("topic"):
        query_parts.append(f"about {state['topic']}")
    query_text = " ".join(query_parts)

    # Embed the search query
    query_vector = embed_text(query_text)
    limit = state.get("num_questions", 5) * 3  # 3x for variety

    db = SessionLocal()
    try:
        # Set IVFFlat probes for recall/speed balance
        db.execute(sa_text("SET ivfflat.probes = 5"))

        # pgvector cosine distance: embedding <=> query_vector
        # Lower distance = more similar.  Similarity = 1 - distance.
        result = db.execute(
            sa_text("""
                SELECT
                    question_id,
                    question_text,
                    topic,
                    subtopic,
                    difficulty,
                    marks,
                    options,
                    correct_answer,
                    explanation,
                    1 - (embedding <=> :query_vec ::vector) AS similarity
                FROM ai_questions
                WHERE
                    (metadata->>'class')   = :class_level
                    AND (metadata->>'subject') = :subject
                    AND question_type          = :q_type
                    AND difficulty             = :difficulty
                    AND embedding IS NOT NULL
                ORDER BY embedding <=> :query_vec ::vector ASC
                LIMIT :lim
            """),
            {
                "query_vec": str(query_vector),
                "class_level": state["class_level"],
                "subject": state["subject"],
                "q_type": state["question_type"],
                "difficulty": state["difficulty"],
                "lim": limit,
            },
        )

        rows = result.fetchall()
        columns = result.keys()
        context = [dict(zip(columns, row)) for row in rows]

        logger.info(
            "RAG retrieval: found %d reference questions (query='%s')",
            len(context), query_text,
        )
        return {"retrieved_context": context}

    except Exception as exc:
        logger.error("RAG retrieval failed: %s", exc, exc_info=True)
        # Graceful fallback: generate without references
        return {"retrieved_context": []}

    finally:
        db.close()
