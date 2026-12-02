import httpx

from app.config import settings


class HHClient:
    BASE_URL = "https://hh.ru"

    def __init__(self):
        self.headers = {
            "User-Agent": settings.hh_user_agent,
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,*/*;q=0.8"
            ),
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
        }
        self._client = httpx.AsyncClient(
            headers=self.headers, timeout=30, follow_redirects=True
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def search_vacancies_html(
        self, text: str, area: int = 113, page: int = 0
    ) -> str:
        params = {
            "text": text,
            "area": area,
            "page": page,
            "items_on_page": 100,
        }
        resp = await self._client.get(
            "{}/search/vacancy".format(self.BASE_URL), params=params
        )
        resp.raise_for_status()
        return resp.text

    async def get_vacancy_html(self, vacancy_id: str) -> str | None:
        resp = await self._client.get("{}/vacancy/{}".format(self.BASE_URL,
            vacancy_id))
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.text
