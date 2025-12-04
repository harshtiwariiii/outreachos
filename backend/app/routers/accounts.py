from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import SessionLocal
from .. import crud
from ..schemas.account import AccountBase, Account

router = APIRouter()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/", response_model=Account)
def create_account(payload: AccountBase, db: Session = Depends(get_db)):
    return crud.create_account(db, payload.name, payload.industry, payload.website)


@router.get("/", response_model=list[Account])
def list_accounts(db: Session = Depends(get_db)):
    return crud.list_accounts(db)
