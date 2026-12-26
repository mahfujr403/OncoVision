"""Service-level tests for the shared demo administrator.

The demo administrator's sign-in is published on the login page, so these
tests treat it as an untrusted visitor: it may use every administrative
feature, but only on accounts marked `is_demo`.
"""

import asyncio

import pytest

from app.admin.exceptions import (
    AdminUserNotFoundError,
    DemoSignInAccountProtectedError,
    LastAdministratorProtectionError,
)
from app.dependencies.auth import sees_demo_data_only
from app.history.pagination import PredictionHistoryPageRequest
from app.models.enums import UserRole
from app.services.admin_history_service import AdminHistoryService
from app.services.admin_user_service import AdminUserService
from app.services.prediction_history_service import PredictionHistoryService
from tests.admin.demo_workspace import make_accounts, make_history
from tests.admin.doubles import (
    AdminAwarePredictionHistoryRepository,
    FakeSession,
    FakeUserRepository,
    make_user,
)

PAGE = PredictionHistoryPageRequest(page=1, page_size=20)


@pytest.fixture
def accounts():
    return make_accounts()


@pytest.fixture
def service(accounts):
    return AdminUserService(
        session=FakeSession(), user_repository=FakeUserRepository(list(accounts.values()))
    )


class TestDemoAdminReadsUsers:
    def test_list_and_total_leave_out_real_accounts(self, service, accounts) -> None:
        users, metadata = asyncio.run(service.list_users(PAGE, demo_only=True))

        assert {user.id for user in users} == {
            accounts["demo_admin"].id,
            accounts["demo_user"].id,
            accounts["sample"].id,
        }
        # The total must not reveal how many real accounts exist either.
        assert metadata.total_records == 3

    def test_real_account_looks_like_it_does_not_exist(self, service, accounts) -> None:
        with pytest.raises(AdminUserNotFoundError):
            asyncio.run(service.get_user(str(accounts["real_user"].id), demo_only=True))

    def test_private_admin_still_sees_everything(self, service) -> None:
        users, metadata = asyncio.run(service.list_users(PAGE))

        assert len(users) == 5
        assert metadata.total_records == 5


class TestDemoAdminChangesUsers:
    def test_can_deactivate_and_reactivate_a_sample_account(self, service, accounts) -> None:
        sample_id = str(accounts["sample"].id)
        demo_admin = accounts["demo_admin"]

        assert asyncio.run(service.deactivate_user(sample_id, demo_admin)).is_active is False
        assert asyncio.run(service.activate_user(sample_id, demo_admin)).is_active is True

    @pytest.mark.parametrize("target", ["real_user", "private_admin"])
    def test_cannot_change_a_real_account(self, service, accounts, target) -> None:
        for change in (service.deactivate_user, service.activate_user):
            with pytest.raises(AdminUserNotFoundError):
                asyncio.run(change(str(accounts[target].id), accounts["demo_admin"]))

        assert accounts[target].is_active is True

    def test_cannot_change_a_published_sign_in_account(self, service, accounts) -> None:
        for change in (service.deactivate_user, service.activate_user):
            with pytest.raises(DemoSignInAccountProtectedError):
                asyncio.run(change(str(accounts["demo_user"].id), accounts["demo_admin"]))

        assert accounts["demo_user"].is_active is True


class TestMissingMark:
    """A published account that lost its mark must not become a full administrator."""

    @pytest.mark.parametrize("email", ["recruiter@gmail.com", "Recruiter@Gmail.com", "admin@oncovision.ai"])
    def test_published_admin_stays_limited(self, email) -> None:
        unmarked = make_user(role=UserRole.ADMIN, email=email, is_demo=False)

        assert sees_demo_data_only(unmarked) is True

    def test_published_admin_cannot_change_a_real_account(self, accounts) -> None:
        accounts["demo_admin"].is_demo = False
        service = AdminUserService(
            session=FakeSession(), user_repository=FakeUserRepository(list(accounts.values()))
        )

        with pytest.raises(AdminUserNotFoundError):
            asyncio.run(
                service.deactivate_user(str(accounts["real_user"].id), accounts["demo_admin"])
            )

    def test_private_admin_is_not_limited(self, accounts) -> None:
        assert sees_demo_data_only(accounts["private_admin"]) is False


class TestPrivateAdmin:
    def test_can_change_real_and_published_accounts(self, service, accounts) -> None:
        for target in ("real_user", "demo_user", "demo_admin"):
            result = asyncio.run(
                service.deactivate_user(str(accounts[target].id), accounts["private_admin"])
            )
            assert result.is_active is False

    def test_demo_admin_does_not_count_as_a_remaining_administrator(self, service, accounts) -> None:
        second_admin = make_user(
            role=UserRole.ADMIN, email="second@example.org", is_active=False
        )

        with pytest.raises(LastAdministratorProtectionError):
            asyncio.run(
                service.deactivate_user(str(accounts["private_admin"].id), second_admin)
            )


class TestDemoAdminReadsHistory:
    @pytest.fixture
    def history_service(self):
        repository = AdminAwarePredictionHistoryRepository(
            [
                make_history(user_id="demo-owner", history_id="demo-record"),
                make_history(user_id="real-owner", history_id="real-record"),
            ],
            demo_owner_ids={"demo-owner"},
        )
        return AdminHistoryService(PredictionHistoryService(repository))

    def test_list_and_total_leave_out_real_records(self, history_service) -> None:
        page = asyncio.run(history_service.list_history(PAGE, demo_only=True))

        assert [record.history_id for record in page.items] == ["demo-record"]
        assert page.metadata.total_records == 1

    def test_asking_for_a_real_owner_returns_nothing(self, history_service) -> None:
        page = asyncio.run(
            history_service.list_history(PAGE, user_id="real-owner", demo_only=True)
        )

        assert page.items == []
        assert page.metadata.total_records == 0

    def test_real_record_looks_like_it_does_not_exist(self, history_service) -> None:
        assert asyncio.run(history_service.get_history("real-record", demo_only=True)) is None
        assert asyncio.run(history_service.get_history("demo-record", demo_only=True)) is not None

    def test_private_admin_still_sees_every_record(self, history_service) -> None:
        page = asyncio.run(history_service.list_history(PAGE))

        assert page.metadata.total_records == 2
