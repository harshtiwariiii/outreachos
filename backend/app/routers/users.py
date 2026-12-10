"""Team members (admins only). Reps sign in with their own email and password;
the shared APP_PASSWORD still works and signs in as an admin."""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models
from ..core.auth import CurrentUser, hash_password, require_admin
from ..db import get_db
from ..schemas.user import UserCreate, UserRead, UserUpdate

router = APIRouter(dependencies=[Depends(require_admin)])


def _to_read(db: Session, user: models.User) -> UserRead:
    count = db.scalar(
        select(func.count()).select_from(models.Account).where(models.Account.owner_id == user.id)
    )
    data = UserRead.model_validate(user).model_dump(exclude={"account_count"})
    return UserRead(**data, account_count=count or 0)


def _get(db: Session, user_id: int) -> models.User:
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.get("", response_model=list[UserRead])
def list_users(db: Session = Depends(get_db)):
    users = db.scalars(select(models.User).order_by(models.User.name)).all()
    return [_to_read(db, u) for u in users]


@router.post("", response_model=UserRead, status_code=201)
def create_user(payload: UserCreate, db: Session = Depends(get_db)):
    if db.scalar(select(models.User).where(models.User.email == payload.email)):
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    user = models.User(
        name=payload.name.strip(), email=payload.email, role=payload.role,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _to_read(db, user)


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: int, payload: UserUpdate, db: Session = Depends(get_db),
    me: CurrentUser = Depends(require_admin),
):
    user = _get(db, user_id)
    changes = payload.model_dump(exclude_unset=True)
    demoting = changes.get("role") == "rep" or changes.get("active") is False
    if demoting and user.role == "admin" and me.id == user.id:
        raise HTTPException(status_code=409, detail="You can't remove your own admin access")
    if "password" in changes:
        user.password_hash = hash_password(changes.pop("password"))
    for key, value in changes.items():
        if value is not None:
            setattr(user, key, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(user)
    return _to_read(db, user)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, db: Session = Depends(get_db), me: CurrentUser = Depends(require_admin)):
    user = _get(db, user_id)
    if me.id == user.id:
        raise HTTPException(status_code=409, detail="You can't delete yourself")
    # their accounts stay, unassigned
    db.execute(
        models.Account.__table__.update().where(models.Account.owner_id == user.id).values(owner_id=None)
    )
    db.delete(user)
    db.commit()
    return Response(status_code=204)
