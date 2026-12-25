"""Create the fixed local demo logins once; passwords are required from the environment."""
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import select

from app.core.security import hash_password
from app.database.session import get_session_factory
from app.models import User, UserAddress, UserProfile


class DemoSeedSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    demo_veg_password: SecretStr = Field(min_length=8, max_length=128)
    demo_jain_password: SecretStr = Field(min_length=8, max_length=128)
    demo_nonveg_password: SecretStr = Field(min_length=8, max_length=128)


DEMOS = (
    ("veg", "demo.veg@example.test", "Veg Demo", "veg", ["peanuts"], "Pune", 500,
     "Flat 4A, Demo Residency", "Koregaon Park", "411001"),
    ("jain", "demo.jain@example.test", "Jain Demo", "jain", ["dairy"], "Mumbai", 700,
     "12 Demo Gardens", "Andheri West", "400053"),
    ("nonveg", "demo.nonveg@example.test", "Nonveg Demo", "nonveg", ["shellfish"], "Delhi", 900,
     "8 Demo Enclave", "Hauz Khas", "110016"),
)


def main() -> None:
    settings = DemoSeedSettings()
    passwords = {
        "veg": settings.demo_veg_password,
        "jain": settings.demo_jain_password,
        "nonveg": settings.demo_nonveg_password,
    }
    created = 0
    existing = 0
    with get_session_factory()() as session, session.begin():
        for key, email, name, diet, allergens, city, budget, line1, area, postal in DEMOS:
            if session.scalar(select(User.id).where(User.email == email)) is not None:
                existing += 1
                continue
            user = User(email=email, password_hash=hash_password(
                passwords[key].get_secret_value()), display_name=name,
                account_type="regular", is_active=True)
            user.profile = UserProfile(diet=diet, allergens=allergens, city=city,
                                       default_budget=budget, currency="INR")
            user.addresses.append(UserAddress(
                label="Home", recipient_name=name, phone_number="9000000000",
                address_line_1=line1, area=area, city=city,
                state={"Pune": "Maharashtra", "Mumbai": "Maharashtra", "Delhi": "Delhi"}[city],
                postal_code=postal, country="IN", is_default=True))
            session.add(user)
            created += 1
    print(f"Demo accounts created: {created}; already present: {existing}.")


if __name__ == "__main__":
    main()
