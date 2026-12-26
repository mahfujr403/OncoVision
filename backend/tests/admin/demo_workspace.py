"""Shared builders for tests about the shared demo administrator."""

from app.history.enums import PredictionHistoryStatus
from app.history.metadata import PredictionHistoryMetadata
from app.history.prediction_history import PredictionHistory
from app.history.summary import PredictionHistorySummary
from app.models.enums import UserRole
from app.models.user import User
from tests.admin.doubles import make_user
from tests.history.conftest_helpers import make_context


def make_accounts() -> dict[str, User]:
    """Two published sign-ins, a sample account, a private administrator and a real user."""
    return {
        "demo_admin": make_user(role=UserRole.ADMIN, email="recruiter@gmail.com", is_demo=True),
        "demo_user": make_user(email="user@gmail.com", is_demo=True),
        "sample": make_user(email="sample.user1@example.com", is_demo=True),
        "private_admin": make_user(role=UserRole.ADMIN, email="owner@example.org"),
        "real_user": make_user(email="real.person@example.org"),
    }


def make_history(user_id: str, history_id: str) -> PredictionHistory:
    """One finished prediction owned by `user_id`."""
    context = make_context(user_id=user_id)
    return PredictionHistory(
        history_id=history_id,
        request_id=context.request_id,
        user_id=user_id,
        status=PredictionHistoryStatus.SUCCESS,
        created_at="2026-07-27T10:00:00+00:00",
        metadata=PredictionHistoryMetadata(
            request_id=context.request_id,
            requested_at=context.requested_at,
            user_id=user_id,
            user_email=context.user_email,
            image_filename=context.image_filename,
            image_content_type=context.image_content_type,
            image_size_bytes=context.image_size_bytes,
            image_width=context.image_width,
            image_height=context.image_height,
        ),
        summary=PredictionHistorySummary(
            predicted_class="lung_aca",
            confidence=91.2,
            agreement_ratio=1.0,
            successful_models=["mobilenetv2"],
            failed_models=[],
            participating_models=1,
            individual_predictions=[],
        ),
    )
