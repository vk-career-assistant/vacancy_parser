from datetime import datetime
from pydantic import BaseModel, ConfigDict


class VacancyBase(BaseModel):
    external_id: str
    title: str
    company: str | None = None
    description: str | None = None
    url: str
    area: str | None = None
    published_at: datetime | None = None


class VacancyCreate(VacancyBase):
    pass


class VacancyRead(VacancyBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_archived: bool
    last_seen_at: datetime
    created_at: datetime
    updated_at: datetime


class VacancyList(BaseModel):
    total: int
    items: list[VacancyRead]
