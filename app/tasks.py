import asyncio
import logging

from sqlalchemy import select

from app.config import settings
from app.db.models import Vacancy
from app.db.session import async_session_factory
from app.services.hh_client import HHClient
from app.services.liveness import check_vacancy_liveness
from app.services.parser import parse_and_upsert

logger = logging.getLogger(__name__)


async def refresh_vacancies_job() -> None:
    hh = HHClient()
    try:
        async with async_session_factory() as db:
            try:
                count = await parse_and_upsert(db, hh)
                logger.info("Parsed/updated %s vacancies", count)
                await db.commit()
            except Exception:
                logger.exception("Parsing failed")
                await db.rollback()
                return

            saved = (
                await db.execute(
                    select(Vacancy)
                    .order_by(Vacancy.last_seen_at.asc())
                    .limit(settings.liveness_batch_size)
                )
            ).scalars().all()

            deleted = 0
            for idx, vac in enumerate(saved):
                if idx > 0:
                    await asyncio.sleep(0.5)
                status = await check_vacancy_liveness(hh, vac.external_id)
                if status in ("deleted", "archived"):
                    await db.delete(vac)
                    deleted += 1
                    logger.info(
                        "Removed %s vacancy %s", status, vac.external_id
                    )

            await db.commit()
            logger.info("Liveness check done, removed=%s", deleted)
    finally:
        await hh.close()
