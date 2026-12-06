"""
Downloads do Album of the Year.
"""

from urllib.parse import urljoin
import time

import requests

from config import AOTY_INCOMING_LIST_PATH, AOTY_REQUEST_DELAY_SECONDS, AOTY_USER


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.albumoftheyear.org/",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,pt-BR;q=0.8",
    "Cache-Control": "no-cache",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


class AotyRateLimitedError(RuntimeError):
    pass


def _get(url):
    time.sleep(max(0, AOTY_REQUEST_DELAY_SECONDS))

    last_status = None

    for attempt in range(1, 4):
        response = SESSION.get(url, timeout=30)
        last_status = response.status_code

        if response.status_code not in {403, 429, 500, 502, 503, 504}:
            response.raise_for_status()
            return response.text

        retry_after = response.headers.get("Retry-After", "").strip()
        try:
            wait = float(retry_after)
        except ValueError:
            wait = attempt * 10

        if attempt < 3:
            time.sleep(min(60, wait))

    raise AotyRateLimitedError(
        f"AOTY bloqueou temporariamente a consulta (HTTP {last_status})."
    )


def profile():
    return _get(
        f"https://www.albumoftheyear.org/user/{AOTY_USER}/",
    )


def followers():
    return _get(
        f"https://www.albumoftheyear.org/user/{AOTY_USER}/followers/",
    )


def ratings_page(page=1):
    suffix = "ratings/" if int(page) <= 1 else f"ratings/{page}/"

    return _get(
        f"https://www.albumoftheyear.org/user/{AOTY_USER}/{suffix}",
    )


def incoming_list():
    url = urljoin(
        f"https://www.albumoftheyear.org/user/{AOTY_USER}/",
        AOTY_INCOMING_LIST_PATH,
    )

    return _get(
        url,
    )
