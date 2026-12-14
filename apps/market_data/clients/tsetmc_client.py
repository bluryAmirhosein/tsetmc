import logging
from typing import Any, Optional

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..exceptions import TsetmcRequestError, TsetmcParseError

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "fa,en;q=0.8",
    "Origin": "https://main.tsetmc.com",
    "Referer": "https://main.tsetmc.com/",
}


class TsetmcClient:
    """Thin HTTP adapter for the TSETMC endpoints."""

    def __init__(self, session: Optional[requests.Session] = None) -> None:
        self._session = session or self._build_session()

    @staticmethod
    def _build_session() -> requests.Session:
        session = requests.Session()
        session.headers.update(DEFAULT_HEADERS)
        retry = Retry(
            total=2,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"GET"}),
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    @staticmethod
    def _build_params(h_even: int, ref_id: int) -> dict:
        params: dict = {
            "market": 0,
            "industrialGroup": "",
            "showTraded": "false",
            "withBestLimits": "true" if settings.TSETMC_WITH_BEST_LIMITS else "false",
            "hEven": h_even,
            "RefID": ref_id,
        }
        for index, paper_type in enumerate(settings.TSETMC_PAPER_TYPES):
            params[f"paperTypes[{index}]"] = paper_type
        return params

    def _get_json(self, url: str, params: Optional[dict] = None) -> Any:
        timeout = (settings.TSETMC_CONNECT_TIMEOUT, settings.TSETMC_READ_TIMEOUT)
        try:
            response = self._session.get(url, params=params, timeout=timeout)
        except requests.RequestException as exc:
            raise TsetmcRequestError(f"Request to TSETMC failed: {exc}") from exc

        if response.status_code != 200:
            raise TsetmcRequestError(
                f"TSETMC returned unexpected status {response.status_code}"
            )

        try:
            return response.json()
        except ValueError as exc:
            raise TsetmcParseError("TSETMC response is not valid JSON") from exc

    def fetch_market_watch(self, *, h_even: int = 0, ref_id: int = 0) -> Any:
        """Return the decoded JSON body. hEven=0 and RefID=0 asks for a full snapshot."""
        return self._get_json(
            settings.TSETMC_MARKET_WATCH_URL,
            params=self._build_params(h_even, ref_id),
        )

    def fetch_static_data(self) -> Any:
        """Return the decoded JSON body of the static data endpoint."""
        return self._get_json(settings.TSETMC_STATIC_DATA_URL)