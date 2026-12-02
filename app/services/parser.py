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
    if isinstance(vsr, dict):
        vacancies = vsr.get("vacancies")
        if isinstance(vacancies, list):
            return vacancies

    if isinstance(data.get("vacancies"), list):
        return data["vacancies"]

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "vacancies" and isinstance(value, list):
                    if any(
                        isinstance(v, dict) and v.get("vacancyId")
                        for v in value
                    ):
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


async def parse_and_upsert(db: AsyncSession, hh: HHClient) -> int:
    html_text = await hh.search_vacancies_html(
        text=settings.search_query,
        area=settings.area,
        page=0,
    )

    data = _extract_initial_state(html_text)
    if data is None:
        logger.warning(
            "Не удалось извлечь HH-Lux-InitialState — "
            "возможно, сработала защита от ботов или изменилась вёрстка"
        )
        return 0

    vacancies_data = _find_vacancies(data)
    if not vacancies_data:
        logger.warning("В initial state не найдено ни одной вакансии")
        return 0

    now = datetime.now(timezone.utc)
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
        url = "https://hh.ru/vacancy/{}".format(external_id)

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

    await db.flush()
    return processed
