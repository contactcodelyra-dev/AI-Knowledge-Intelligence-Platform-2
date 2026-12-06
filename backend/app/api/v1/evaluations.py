from typing import List
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.evaluation.ragas_evaluator import execute_evaluation_run
from app.models.entities import EvaluationDataset, EvaluationRun, KnowledgeBase
from app.schemas.schemas import (
    EvaluationDatasetCreate,
    EvaluationDatasetResponse,
    EvaluationRunCreate,
    EvaluationRunResponse,
)

router = APIRouter(prefix="/evaluations", tags=["Evaluation (RAGAS)"])

ALLOWED_MODES = {"semantic", "keyword", "hybrid", "hybrid_rerank", "agentic_rag"}


@router.post("/datasets", response_model=EvaluationDatasetResponse, status_code=status.HTTP_201_CREATED)
async def create_dataset(
    payload: EvaluationDatasetCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_uuid = UUID(user.id)
    kb = (
        await db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == payload.knowledge_base_id, KnowledgeBase.user_id == user_uuid)
        )
    ).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found.")

    ds = EvaluationDataset(
        user_id=user_uuid,
        knowledge_base_id=payload.knowledge_base_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        items=[item.model_dump() for item in payload.items],
    )
    db.add(ds)
    await db.commit()
    await db.refresh(ds)
    return EvaluationDatasetResponse(
        id=ds.id,
        user_id=ds.user_id,
        knowledge_base_id=ds.knowledge_base_id,
        name=ds.name,
        description=ds.description,
        items=ds.items,
        created_at=ds.created_at,
    )


@router.get("/datasets", response_model=List[EvaluationDatasetResponse])
async def list_datasets(
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(EvaluationDataset)
            .where(EvaluationDataset.user_id == UUID(user.id))
            .order_by(EvaluationDataset.created_at.desc())
        )
    ).scalars().all()
    return [
        EvaluationDatasetResponse(
            id=d.id,
            user_id=d.user_id,
            knowledge_base_id=d.knowledge_base_id,
            name=d.name,
            description=d.description,
            items=d.items,
            created_at=d.created_at,
        )
        for d in rows
    ]


@router.post("", response_model=List[EvaluationRunResponse], status_code=status.HTTP_202_ACCEPTED)
async def start_evaluation(
    payload: EvaluationRunCreate,
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_uuid = UUID(user.id)
    ds = (
        await db.execute(
            select(EvaluationDataset).where(EvaluationDataset.id == payload.dataset_id, EvaluationDataset.user_id == user_uuid)
        )
    ).scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=404, detail="Evaluation dataset not found.")

    created_runs: List[EvaluationRunResponse] = []
    for mode in payload.modes:
        if mode not in ALLOWED_MODES:
            raise HTTPException(status_code=400, detail=f"Invalid evaluation mode '{mode}'. Allowed: {sorted(ALLOWED_MODES)}")
        run = EvaluationRun(
            user_id=user_uuid,
            dataset_id=ds.id,
            mode=mode,
            status="pending",
            configuration={"mode": mode},
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)
        background_tasks.add_task(execute_evaluation_run, run.id)
        created_runs.append(
            EvaluationRunResponse(
                id=run.id,
                user_id=run.user_id,
                dataset_id=run.dataset_id,
                mode=run.mode,
                status=run.status,
                metrics=run.metrics or {},
                results=run.results or [],
                configuration=run.configuration or {},
                error_message=run.error_message,
                created_at=run.created_at,
                completed_at=run.completed_at,
            )
        )
    return created_runs


@router.get("", response_model=List[EvaluationRunResponse])
async def list_evaluations(
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(EvaluationRun)
            .where(EvaluationRun.user_id == UUID(user.id))
            .order_by(EvaluationRun.created_at.desc())
        )
    ).scalars().all()
    return [
        EvaluationRunResponse(
            id=r.id,
            user_id=r.user_id,
            dataset_id=r.dataset_id,
            mode=r.mode,
            status=r.status,
            metrics=r.metrics or {},
            results=r.results or [],
            configuration=r.configuration or {},
            error_message=r.error_message,
            created_at=r.created_at,
            completed_at=r.completed_at,
        )
        for r in rows
    ]


@router.get("/{eval_id}", response_model=EvaluationRunResponse)
async def get_evaluation(
    eval_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    r = (
        await db.execute(select(EvaluationRun).where(EvaluationRun.id == eval_id, EvaluationRun.user_id == UUID(user.id)))
    ).scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Evaluation run not found.")
    return EvaluationRunResponse(
        id=r.id,
        user_id=r.user_id,
        dataset_id=r.dataset_id,
        mode=r.mode,
        status=r.status,
        metrics=r.metrics or {},
        results=r.results or [],
        configuration=r.configuration or {},
        error_message=r.error_message,
        created_at=r.created_at,
        completed_at=r.completed_at,
    )


@router.get("/{eval_id}/results")
async def get_evaluation_results(
    eval_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    r = (
        await db.execute(select(EvaluationRun).where(EvaluationRun.id == eval_id, EvaluationRun.user_id == UUID(user.id)))
    ).scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Evaluation run not found.")
    return {"id": r.id, "mode": r.mode, "status": r.status, "metrics": r.metrics, "results": r.results}
