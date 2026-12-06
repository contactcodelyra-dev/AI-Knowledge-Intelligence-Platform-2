from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import analytics, chat, documents, evaluations, knowledge_bases, settings as settings_router
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging

app_settings = get_settings()
setup_logging(debug=app_settings.DEBUG)
logger = get_logger(__name__)

app = FastAPI(
    title=app_settings.APP_NAME,
    description="Enterprise-Grade AI Knowledge Intelligence Platform with Hybrid Search, LangGraph Agentic RAG, and RAGAS Evaluation.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception", extra={"extra_data": {"path": str(request.url.path), "error": str(exc)}})
    return JSONResponse(status_code=500, content={"detail": f"Internal server error: {exc}"})


@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "service": app_settings.APP_NAME,
        "environment": app_settings.APP_ENV,
        "embedding_model": app_settings.EMBEDDING_MODEL,
        "llm_provider": app_settings.LLM_PROVIDER,
    }


prefix = app_settings.API_V1_PREFIX
app.include_router(knowledge_bases.router, prefix=prefix)
app.include_router(documents.router, prefix=prefix)
app.include_router(chat.router, prefix=prefix)
app.include_router(evaluations.router, prefix=prefix)
app.include_router(analytics.router, prefix=prefix)
app.include_router(settings_router.router, prefix=prefix)
