import uuid

from fastapi import APIRouter, HTTPException, Response

from app.api.dependencies import CurrentUser, DbSession
from app.models import User, UserProfile
from app.schemas.profile import (AddressCreate, AddressResponse, AddressUpdate,
                                 ProfileResponse, ProfileUpdate)
from app.services import profile as service

router = APIRouter(prefix="/api")


def _profile_response(session: DbSession, user: User, profile: UserProfile) -> ProfileResponse:
    response = ProfileResponse.model_validate(profile)
    response.addresses = [AddressResponse.model_validate(a)
                          for a in service.list_addresses(session, user)]
    return response


@router.get("/profile", response_model=ProfileResponse)
def get_profile(user: CurrentUser, session: DbSession):
    return _profile_response(session, user, service.get_profile(session, user))


@router.patch("/profile", response_model=ProfileResponse)
def patch_profile(data: ProfileUpdate, user: CurrentUser, session: DbSession):
    return _profile_response(session, user, service.update_profile(session, user, data))


@router.get("/addresses", response_model=list[AddressResponse])
def get_addresses(user: CurrentUser, session: DbSession):
    return service.list_addresses(session, user)


@router.post("/addresses", response_model=AddressResponse, status_code=201)
def post_address(data: AddressCreate, user: CurrentUser, session: DbSession):
    return service.create_address(session, user, data)


@router.patch("/addresses/{address_id}", response_model=AddressResponse)
def patch_address(address_id: uuid.UUID, data: AddressUpdate, user: CurrentUser,
                  session: DbSession):
    try:
        return service.update_address(session, user, address_id, data)
    except service.AddressNotFound:
        raise HTTPException(404, "Address not found") from None


@router.delete("/addresses/{address_id}", status_code=204)
def delete_address(address_id: uuid.UUID, user: CurrentUser, session: DbSession):
    try:
        service.delete_address(session, user, address_id)
    except service.AddressNotFound:
        raise HTTPException(404, "Address not found") from None
    return Response(status_code=204)
