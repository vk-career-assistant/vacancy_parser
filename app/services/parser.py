import asyncio
import html as html_lib
import json
import logging
from datetime import datetime, timezone

from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Vacancy
from app.services.hh_client import HHClient

logger = logging.getLogger(__name__)

EXPECTED_PAGE_SIZE = 50


def _extract_initial_state(html_text: str) -> dict | None:
    soup = BeautifulSoup(html_text, "html.parser")
    template = soup.find("template", attrs={"id": "HH-Lux-InitialState"})
    if not template:
        return None
    raw = template.text.strip()
    for candidate in (raw, html_lib.unescape(raw)):
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    return None


def _find_vacancies(data: dict) -> list[dict]:
    vsr = data.get("vacancySearchResult")
    if isinstance(vsr, dict) and isinstance(vsr.get("vacancies"), list):
        return vsr["vacancies"]
    if isinstance(data.get("vacancies"), list):
        return data["vacancies"]

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "vacancies" and isinstance(value, list):
                    if any(isinstance(v, dict) and v.get("vacancyId") for v in value):
                        return value
                found = walk(value)
                if found is not None:
                    return found
        elif isinstance(node, list):
            for item in node:
                found = walk(item)
                if found is not None:
                    return found
        return None

    return walk(data) or []


async def _upsert_batch(
    db: AsyncSession, vacancies_data: list[dict], now: datetime
) -> int:
    processed = 0
    for item in vacancies_data:
        external_id = item.get("vacancyId")
        if not external_id:
            continue
        external_id = str(external_id)

        existing = (
            await db.execute(
                select(Vacancy).where(Vacancy.external_id == external_id)
            )
        ).scalar_one_or_none()

        company = (item.get("company") or {}).get("name")
        area_name = (item.get("area") or {}).get("name")
        url = f"https://hh.ru/vacancy/{external_id}"

        if existing:
            existing.title = item.get("name", existing.title)
            existing.company = company or existing.company
            existing.url = url
            existing.area = area_name or existing.area
            existing.last_seen_at = now
        else:
            db.add(
                Vacancy(
                    external_id=external_id,
                    title=item.get("name", ""),
                    company=company,
                    description=None,
                    url=url,
                    area=area_name,
                    published_at=None,
                    last_seen_at=now,
                )
            )
        processed += 1
    return processed


async def parse_and_upsert(db: AsyncSession, hh: HHClient) -> int:
    now = datetime.now(timezone.utc)
    total_processed = 0
    seen_ids: set[str] = set()

    for page in range(settings.max_pages):
        try:
            html_text = await hh.search_vacancies_html(
                text=settings.search_query,
                area=settings.area,
                page=page,
            )
        except Exception:
            logger.exception("page %s: request failed", page)
            break

        data = _extract_initial_state(html_text)
        if data is None:
            logger.warning(
                "page %s: HH-Lux-InitialState not found "
                "(captcha or layout change)", page
            )
            break

        vacancies_data = _find_vacancies(data)
        if not vacancies_data:
            logger.info("page %s: no vacancies, stop pagination", page)
            break

        unique = [
            v for v in vacancies_data
            if str(v.get("vacancyId")) not in seen_ids
        ]
        seen_ids.update(str(v.get("vacancyId")) for v in vacancies_data)

        batch = await _upsert_batch(db, unique, now)
        total_processed += batch
        await db.flush()

        logger.info(
            "page %s: %s vacancies (unique new-in-page: %s)",
            page, len(vacancies_data), batch,
        )

        if len(vacancies_data) < EXPECTED_PAGE_SIZE:
            break

        if page < settings.max_pages - 1:
            await asyncio.sleep(settings.page_delay_seconds)

    return total_processed
