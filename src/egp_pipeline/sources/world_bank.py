"""World Bank Indicators API v2: yearly macro indicators for Egypt."""

import time
from collections.abc import Callable

import httpx

from egp_pipeline.contracts.world_bank import WorldBankObservation, parse_page
from egp_pipeline.sources.base import SourceResponse, get_json

BASE_URL = "https://api.worldbank.org/v2/country/EGY/indicator/{code}"
INDICATORS: dict[str, str] = {
    "NY.GDP.MKTP.CD": "GDP, current USD",
    "FP.CPI.TOTL.ZG": "CPI inflation, annual %",
    "FP.CPI.TOTL": "CPI index (2010=100)",
    "SL.UEM.TOTL.ZS": "Unemployment %, ILO estimate",
    "SP.POP.TOTL": "Population",
    "PA.NUS.FCRF": "Official exchange rate, EGP per USD, yearly average",
}
MAX_PAGES = 20


def fetch_indicator(
    client: httpx.Client,
    code: str,
    *,
    sleep: Callable[[float], None] = time.sleep,
) -> list[SourceResponse[WorldBankObservation]]:
    """Fetch every page of one indicator for Egypt: one ``SourceResponse`` per request."""
    if code not in INDICATORS:
        raise ValueError(f"unknown World Bank indicator: {code!r}")
    url = BASE_URL.format(code=code)
    responses: list[SourceResponse[WorldBankObservation]] = []
    page = 1
    while True:
        params = {"format": "json", "per_page": "200"}
        if page > 1:
            params["page"] = str(page)
        payload = get_json(client, url, params=params, sleep=sleep)
        meta, records = parse_page(payload)
        if meta.pages > MAX_PAGES:
            raise ValueError(f"{code}: {meta.pages} pages exceeds MAX_PAGES={MAX_PAGES}")
        responses.append(SourceResponse(str(httpx.URL(url, params=params)), payload, records))
        if meta.page >= meta.pages:
            return responses
        page = meta.page + 1
