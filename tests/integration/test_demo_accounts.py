import runpy
from pathlib import Path

from sqlalchemy import select

from app.core.security import verify_password
from app.database.session import get_session_factory
from app.models import User, UserAddress


def test_demo_seed_is_idempotent_and_keeps_existing_profiles(monkeypatch):
    main = runpy.run_path(str(Path(__file__).resolve().parents[2]
                              / "scripts/seed_demo_accounts.py"))["main"]

    passwords = {"DEMO_VEG_PASSWORD": "Veg-demo-test-pass-1",
                 "DEMO_JAIN_PASSWORD": "Jain-demo-test-pass-2",
                 "DEMO_NONVEG_PASSWORD": "Nonveg-demo-test-pass-3"}
    for name, value in passwords.items():
        monkeypatch.setenv(name, value)

    main()
    with get_session_factory()() as session:
        users = list(session.scalars(select(User).where(
            User.email.in_(["demo.veg@example.test", "demo.jain@example.test",
                            "demo.nonveg@example.test"]))))
        assert len(users) == 3
        for user in users:
            assert user.profile.default_budget is not None
            assert user.addresses and user.addresses[0].is_default
            assert verify_password(passwords[
                {"demo.veg@example.test": "DEMO_VEG_PASSWORD",
                 "demo.jain@example.test": "DEMO_JAIN_PASSWORD",
                 "demo.nonveg@example.test": "DEMO_NONVEG_PASSWORD"}[user.email]],
                user.password_hash)
        veg = next(user for user in users if user.email == "demo.veg@example.test")
        veg.profile.default_budget = 123
        session.commit()

    main()
    with get_session_factory()() as session:
        veg = session.scalar(select(User).where(User.email == "demo.veg@example.test"))
        assert veg.profile.default_budget == 123
        assert session.scalar(select(UserAddress.id).where(
            UserAddress.user_id == veg.id, UserAddress.is_default)) is not None
