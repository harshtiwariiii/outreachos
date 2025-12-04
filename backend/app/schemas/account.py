from pydantic import BaseModel


class AccountBase(BaseModel):
    name: str
    industry: str
    website: str


class Account(AccountBase):
    id: int

    class Config:
        from_attributes = True
