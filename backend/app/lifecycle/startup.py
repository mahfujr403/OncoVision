"""Application startup lifecycle logic."""

import asyncio

from app.core.config import ensure_storage_directories, settings
from app.core.logging import configure_logging, get_logger
from app.database.database import check_database_connection
from app.dependencies.services import get_ai_runtime_manager, get_model_registry

logger = get_logger(__name__)

_STARTUP_BANNER = """
==================================================
  {app_name}
  Version: {app_version}
  Environment: {app_env}
  Host: {host}:{port}
  Docs: /docs
==================================================
"""


# Kept here, because Python may otherwise drop a running task
knowledge_task: asyncio.Task | None = None


async def _sync_knowledge() -> None:
    """Load the texts of the assistant while the server already answers."""
    try:
        from app.database.session import AsyncSessionLocal
        from app.llm.client import get_gemini_client
        from app.rag import ingestion
        from app.rag.embeddings import EmbeddingService

        llm_client = get_gemini_client(settings.GOOGLE_API_KEY, settings.LLM_MODEL)
        async with AsyncSessionLocal() as db_session:
            await ingestion.sync_knowledge(db_session, EmbeddingService(llm_client))
    except Exception:
        logger.error("The knowledge files could not be loaded.", exc_info=True)


async def run_startup() -> None:
    """Execute all application startup tasks.

    Initializes logging, validates and creates required storage
    directories, validates the AI model manifest, and prints a startup
    banner. No TensorFlow model loading occurs in this phase.

    Raises:
        Exception: In production, if the database cannot be reached or
            updated. The server then does not start.
    """
    configure_logging()
    logger.info("Starting application startup sequence...")

    ensure_storage_directories()
    logger.info("Storage directories validated and ready.")

    try:
        model_registry = get_model_registry()
        logger.info(
            "Model manifest validated successfully (%d models registered).",
            len(model_registry.get_all_models()),
        )
    except Exception:
        logger.error(
            "Model manifest validation failed. AI model infrastructure "
            "endpoints will be unavailable until this is resolved.",
            exc_info=True,
        )

    try:
        await check_database_connection()
        logger.info("Database connection verified successfully.")
        
        # Apply any pending database migrations automatically on startup
        try:
            import os
            from alembic import command
            from alembic.config import Config
            import anyio

            ini_path = "alembic.ini" if os.path.exists("alembic.ini") else "backend/alembic.ini"

            def _run_migrations():
                cfg = Config(ini_path)
                command.upgrade(cfg, "head")

            await anyio.to_thread.run_sync(_run_migrations)
            logger.info("Database migrations applied successfully on startup.")
        except Exception as mig_err:
            if settings.is_production:
                raise
            logger.warning("Auto-migration skipped or failed: %s", mig_err)

        # Auto-ingestion on startup is disabled by default to prevent blocking startup (Phase 2)
        if settings.AUTO_INGEST_ON_STARTUP and settings.GOOGLE_API_KEY:
            global knowledge_task
            knowledge_task = asyncio.create_task(_sync_knowledge())
        else:
            logger.info("Knowledge base startup auto-ingestion is disabled (AUTO_INGEST_ON_STARTUP=False).")
    except Exception:
        logger.error(
            "The database cannot be reached or updated. Authentication and "
            "other database-backed endpoints will be unavailable until this "
            "is resolved.",
            exc_info=True,
        )
        # New code must not run on old tables
        if settings.is_production:
            raise

    try:
        runtime_manager = get_ai_runtime_manager()
        await runtime_manager.initialize()
        loaded_models = await runtime_manager.health_service.loaded_models()
        logger.info(
            "AI Runtime Manager initialized (%d model(s) loaded and ready).",
            len(loaded_models),
        )
    except Exception:
        logger.error(
            "AI Runtime Manager initialization failed. Prediction-dependent "
            "endpoints will be unavailable until this is resolved.",
            exc_info=True,
        )

    banner = _STARTUP_BANNER.format(
        app_name=settings.APP_NAME,
        app_version=settings.APP_VERSION,
        app_env=settings.APP_ENV,
        host=settings.HOST,
        port=settings.PORT,
    )
    print(banner)
    logger.info("Application startup completed successfully.")
