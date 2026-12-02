from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import Depends, FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.base import Base
from app.db.models import Vacancy
from app.db.session import engine, get_db
from app.schemas.vacancy import VacancyList
from app.tasks import refresh_vacancies_job

scheduler = AsyncIOScheduler(timezone="Europe/Moscow")


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    scheduler.add_job(
        refresh_vacancies_job,
        trigger="interval",
        minutes=settings.refresh_interval_minutes,
        id="refresh_vacancies",
        max_instances=1,
        coalesce=True,
        next_run_time=__import__("datetime").datetime.now(),
    )
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


app = FastAPI(lifespan=lifespan, title="Vacancy Parser Service")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/vacancies", response_model=VacancyList)
async def list_vacancies(
    limit: int = 50, db: AsyncSession = Depends(get_db)
):
    total = (await db.execute(select(func.count(Vacancy.id)))).scalar_one()
    items = (
        await db.execute(select(Vacancy).limit(limit))
    ).scalars().all()
    return {"total": total, "items": items}
