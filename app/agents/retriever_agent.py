"""
app/agents/retriever_agent.py
-----------------------------
Retriever Agent — fetches teacher-reference chunks relevant to the question
from the selected document collection (see rag/vector_store.py).

The query is the question plus the model answer, not the student answer, so a
student cannot steer which reference material the grader sees. Chunks below
RAG_MIN_RELEVANCE are dropped so unrelated material never reaches the prompt.
"""

from app.agents.base import Agent, SkipAgent


class RetrieverAgent(Agent):
    name = "Retriever Agent"
    icon = "📚"
    description = "Retrieving relevant teacher-reference context from the document collection"

    def run(self, context: dict) -> dict:
        from config import get_settings
        from rag.vector_store import get_vector_store

        settings = get_settings()
        store = get_vector_store(context.get("collection"))
        context["collection"] = store.collection
        context["retrieved_context"] = []

        if store.count == 0:
            raise SkipAgent(f"No reference documents in collection '{store.collection}'.")

        query = f"{context.get('question', '')}\n{context.get('model_answer', '')}".strip()
        retrieved = store.search(
            query,
            limit=settings.rag_top_k,
            min_score=settings.rag_min_relevance,
        )
        context["retrieved_context"] = retrieved
        return {
            "collection": store.collection,
            "chunks_retrieved": len(retrieved),
            "min_relevance": settings.rag_min_relevance,
            "sources": sorted({r["source"] for r in retrieved}),
        }

    def _get_metadata(self, context: dict, output: dict) -> dict:
        return {
            "collection": output.get("collection"),
            "chunks_retrieved": output.get("chunks_retrieved", 0),
        }
