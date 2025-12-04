from sqlalchemy.orm import Session
from . import models


def create_account(db: Session, name: str, industry: str, website: str):
    obj = models.Account(name=name, industry=industry, website=website)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def list_accounts(db: Session):
    return db.query(models.Account).all()
