from datetime import datetime, timezone
from typing import Any, Dict, List
from uuid import UUID

from datasets import Dataset
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.workflows.agentic_rag import build_agentic_rag_graph
from app.core.config import get_settings
from app.core.logging import get_logger
from app.database.session import AsyncSessionLocal
from app.ingestion.embeddings.embedding_service import get_embedding_service
from app.models.entities import EvaluationDataset, EvaluationRun
from app.rag.context.context_builder import build_context_string
from app.rag.generation.llm_provider import get_llm
from app.rag.prompts.templates import RAG_ANSWER_PROMPT
from app.retrieval.hybrid.hybrid_retriever import hybrid_retrieve

logger = get_logger(__name__)


class _SentenceTransformerLangchainAdapter:
    """Minimal LangChain-compatible Embeddings adapter for RAGAS."""

    def __init__(self):
        self.svc = get_embedding_service()

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self.svc.embed_texts(texts)

    def embed_query(self, text: str) -> List[float]:
        return self.svc.embed_query(text)


async def _run_single_question(
    db: AsyncSession,
    user_id: UUID,
    kb_id: UUID,
    question: str,
    mode: str,
) -> Dict[str, Any]:
    """Execute retrieval + generation for a single evaluation question in the given mode."""
    if mode == "agentic_rag":
        graph = build_agentic_rag_graph(db)
        out = await graph.ainvoke(
            {
                "user_id": user_id,
                "knowledge_base_id": kb_id,
                "original_query": question,
                "conversation_history": [],
                "max_retries": get_settings().MAX_RETRIEVAL_RETRIES,
            }
        )
        chunks = out.get("relevant_chunks") or out.get("retrieved_chunks") or []
        return {
            "answer": out.get("final_answer", ""),
            "contexts": [c.content for c in chunks],
        }

    retrieval = await hybrid_retrieve(
        db=db,
        query=question,
        knowledge_base_id=kb_id,
        user_id=user_id,
        mode=mode,
    )
    ctx_str = build_context_string(retrieval.chunks)
    if not ctx_str:
        return {
            "answer": "The selected knowledge base does not contain sufficient information to answer this question.",
            "contexts": [],
        }

    llm = get_llm(temperature=0.0)
    prompt = RAG_ANSWER_PROMPT.format_messages(history="None", context=ctx_str, question=question)
    resp = await llm.ainvoke(prompt)
    return {
        "answer": str(resp.content).strip(),
        "contexts": [c.content for c in retrieval.chunks],
    }


async def execute_evaluation_run(run_id: UUID) -> None:
    """Run RAGAS evaluation in the background and persist real computed metrics."""
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        run = (await db.execute(select(EvaluationRun).where(EvaluationRun.id == run_id))).scalar_one_or_none()
        if not run:
            return
        dataset_row = (
            await db.execute(select(EvaluationDataset).where(EvaluationDataset.id == run.dataset_id))
        ).scalar_one_or_none()
        if not dataset_row:
            run.status = "failed"
            run.error_message = "Evaluation dataset not found."
            await db.commit()
            return

        if settings.LLM_PROVIDER == "gemini" and not settings.GEMINI_API_KEY:
            run.status = "failed"
            run.error_message = "GEMINI_API_KEY is not configured. RAGAS evaluation requires a valid LLM API key."
            await db.commit()
            return

        try:
            run.status = "running"
            await db.commit()

            questions: List[str] = []
            answers: List[str] = []
            contexts: List[List[str]] = []
            ground_truths: List[str] = []
            per_item_results: List[Dict[str, Any]] = []

            for item in dataset_row.items:
                q = item["question"]
                gt = item["ground_truth"]
                res = await _run_single_question(
                    db=db,
                    user_id=run.user_id,
                    kb_id=dataset_row.knowledge_base_id,
                    question=q,
                    mode=run.mode,
                )
                questions.append(q)
                answers.append(res["answer"])
                contexts.append(res["contexts"] if res["contexts"] else [""])
                ground_truths.append(gt)
                per_item_results.append(
                    {
                        "question": q,
                        "ground_truth": gt,
                        "answer": res["answer"],
                        "contexts_count": len(res["contexts"]),
                    }
                )

            hf_dataset = Dataset.from_dict(
                {
                    "question": questions,
                    "answer": answers,
                    "contexts": contexts,
                    "ground_truth": ground_truths,
                }
            )

            from ragas import evaluate
            from ragas.embeddings import LangchainEmbeddingsWrapper
            from ragas.llms import LangchainLLMWrapper
            from ragas.metrics import answer_relevancy, context_precision, context_recall, faithfulness

            eval_llm = LangchainLLMWrapper(get_llm(temperature=0.0))
            eval_embeddings = LangchainEmbeddingsWrapper(_SentenceTransformerLangchainAdapter())

            ragas_result = evaluate(
                dataset=hf_dataset,
                metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
                llm=eval_llm,
                embeddings=eval_embeddings,
            )

            scores_dict = ragas_result.to_pandas().mean(numeric_only=True).to_dict()
            cleaned_metrics = {
                k: round(float(v), 4)
                for k, v in scores_dict.items()
                if v == v  # filter NaN
            }

            run.status = "completed"
            run.metrics = cleaned_metrics
            run.results = per_item_results
            run.completed_at = datetime.now(timezone.utc)
            await db.commit()

        except Exception as exc:
            logger.error("RAGAS evaluation failed", extra={"extra_data": {"run_id": str(run_id), "error": str(exc)}})
            run.status = "failed"
            run.error_message = str(exc)
            run.completed_at = datetime.now(timezone.utc)
            await db.commit()
