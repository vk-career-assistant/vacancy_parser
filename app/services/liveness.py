import html as html_lib
import json
import logging
from typing import Literal

from bs4 import BeautifulSoup

from app.services.hh_client import HHClient

logger = logging.getLogger(__name__)

LivenessStatus = Literal["alive", "archived", "deleted", "unknown"]

ARCHIVE_MARKERS = (
    "Вакансия в архиве",
    "vacancy-archived",
    "vacancy_is_archived",
)
NOT_FOUND_MARKERS = (
    "Вакансия не найдена",
    "vacancy-not-found",
)


def _is_archived_in_state(html_text: str) -> bool | None:
    soup = BeautifulSoup(html_text, "html.parser")
    template = soup.find("template", attrs={"id": "HH-Lux-InitialState"})
    if not template:
        return None

    raw = template.text.strip()
    data = None
    for candidate in (raw, html_lib.unescape(raw)):
        try:
            data = json.loads(candidate)
            break
        except json.JSONDecodeError:
            continue
    if data is None:
        return None

    view = data.get("vacancyView") or {}
    vacancy = view.get("vacancy") or {}

    if vacancy.get("archived") is True or vacancy.get("hidden") is True:
        return True
    if vacancy.get("archived") is False:
        return False
    return None


async def check_vacancy_liveness(
    hh: HHClient, external_id: str
) -> LivenessStatus:
    try:
        html_text = await hh.get_vacancy_html(external_id)
    except Exception:
        logger.exception("liveness request failed for %s", external_id)
        return "unknown"

    if html_text is None:
        return "deleted"

    archived = _is_archived_in_state(html_text)
    if archived is True:
        return "archived"
    if archived is False:
        return "alive"

    # Fallback на текстовые маркеры
    for marker in NOT_FOUND_MARKERS:
        if marker in html_text:
            return "deleted"
    for marker in ARCHIVE_MARKERS:
        if marker in html_text:
            return "archived"

    return "alive"
