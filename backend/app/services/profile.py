"""Every query here is scoped to the authenticated user."""
import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import User, UserAddress, UserProfile
from app.schemas.profile import AddressCreate, AddressUpdate, ProfileUpdate


class AddressNotFound(Exception):
    pass


def get_profile(session: Session, user: User) -> UserProfile:
    profile = session.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    if profile is None:
        profile = UserProfile(user_id=user.id, allergens=[])
        session.add(profile)
        session.commit()
    return profile


def update_profile(session: Session, user: User, data: ProfileUpdate) -> UserProfile:
    profile = get_profile(session, user)
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(profile, name, value)
    session.commit()
    return profile


def list_addresses(session: Session, user: User) -> list[UserAddress]:
    query = select(UserAddress).where(UserAddress.user_id == user.id)
    return list(session.scalars(query.order_by(UserAddress.created_at, UserAddress.id)))


def _owned(session: Session, user: User, address_id: uuid.UUID) -> UserAddress:
    address = session.scalar(select(UserAddress).where(
        UserAddress.id == address_id, UserAddress.user_id == user.id))
    if address is None:  # Same answer for missing and foreign addresses.
        raise AddressNotFound
    return address


def _clear_default(session: Session, user: User) -> None:
    # Lock the user row so concurrent default changes are serialised.
    session.execute(select(User.id).where(User.id == user.id).with_for_update())
    session.execute(update(UserAddress).where(
        UserAddress.user_id == user.id, UserAddress.is_default).values(is_default=False))


def create_address(session: Session, user: User, data: AddressCreate) -> UserAddress:
    if data.is_default:
        _clear_default(session, user)
    address = UserAddress(user_id=user.id, **data.model_dump())
    session.add(address)
    session.commit()
    return address


def update_address(session: Session, user: User, address_id: uuid.UUID,
                   data: AddressUpdate) -> UserAddress:
    address = _owned(session, user, address_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("is_default"):
        _clear_default(session, user)
        session.refresh(address)
    for name, value in changes.items():
        setattr(address, name, value)
    session.commit()
    return address


def delete_address(session: Session, user: User, address_id: uuid.UUID) -> None:
    session.delete(_owned(session, user, address_id))
    session.commit()
