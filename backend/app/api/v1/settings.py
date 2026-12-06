from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.models.entities import Profile, UserSettings
from app.schemas.schemas import UserSettingsResponse, UserSettingsUpdate

router = APIRouter(prefix="/settings", tags=["Settings"])


async def _get_or_create_settings(db: AsyncSession, user: AuthenticatedUser) -> tuple[UserSettings, Profile | None]:
    uid = UUID(user.id)
    cfg = (await db.execute(select(UserSettings).where(UserSettings.user_id == uid))).scalar_one_or_none()
    if not cfg:
        settings = get_settings()
        cfg = UserSettings(
            user_id=uid,
            preferred_model=settings.GEMINI_MODEL,
            llm_provider=settings.LLM_PROVIDER,
            temperature=0.2,
            max_output_tokens=2048,
            retrieval_settings={
                "semantic_top_k": settings.SEMANTIC_TOP_K,
                "keyword_top_k": settings.KEYWORD_TOP_K,
                "rrf_k": settings.RRF_K,
                "rerank_top_k": settings.RERANK_TOP_K,
                "reranker_enabled": settings.RERANKER_ENABLED,
                "chunk_size": settings.DEFAULT_CHUNK_SIZE,
                "chunk_overlap": settings.DEFAULT_CHUNK_OVERLAP,
            },
        )
        db.add(cfg)
        await db.commit()
        await db.refresh(cfg)

    profile = (await db.execute(select(Profile).where(Profile.id == uid))).scalar_one_or_none()
    return cfg, profile


@router.get("", response_model=UserSettingsResponse)
async def get_user_settings(
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cfg, profile = await _get_or_create_settings(db, user)
    return UserSettingsResponse(
        user_id=cfg.user_id,
        email=profile.email if profile else user.email,
        full_name=profile.full_name if profile else None,
        preferred_model=cfg.preferred_model,
        llm_provider=cfg.llm_provider,
        temperature=cfg.temperature,
        max_output_tokens=cfg.max_output_tokens,
        retrieval_settings=cfg.retrieval_settings or {},
        updated_at=cfg.updated_at,
    )


@router.patch("", response_model=UserSettingsResponse)
async def update_user_settings(
    payload: UserSettingsUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cfg, profile = await _get_or_create_settings(db, user)
    if payload.preferred_model is not None:
        cfg.preferred_model = payload.preferred_model
    if payload.llm_provider is not None:
        cfg.llm_provider = payload.llm_provider
    if payload.temperature is not None:
        cfg.temperature = payload.temperature
    if payload.max_output_tokens is not None:
        cfg.max_output_tokens = payload.max_output_tokens
    if payload.retrieval_settings is not None:
        cfg.retrieval_settings = payload.retrieval_settings.model_dump()
    if payload.full_name is not None:
        if profile:
            profile.full_name = payload.full_name
        else:
            profile = Profile(id=UUID(user.id), full_name=payload.full_name, email=user.email)
            db.add(profile)

    await db.commit()
    await db.refresh(cfg)
    return UserSettingsResponse(
        user_id=cfg.user_id,
        email=profile.email if profile else user.email,
        full_name=profile.full_name if profile else None,
        preferred_model=cfg.preferred_model,
        llm_provider=cfg.llm_provider,
        temperature=cfg.temperature,
        max_output_tokens=cfg.max_output_tokens,
        retrieval_settings=cfg.retrieval_settings or {},
        updated_at=cfg.updated_at,
    )
