"""
Downloads do Album of the Year.
"""

from urllib.parse import urljoin
import json
import math
import time

import requests

from config import AOTY_INCOMING_LIST_PATH, AOTY_REQUEST_DELAY_SECONDS, AOTY_USER
from core.cache import CACHE_DIR
from core.source_health import SourceDegraded, retry_after_seconds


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


class AotyRateLimitedError(SourceDegraded):
    def __init__(self, message):
        super().__init__(message, group="aoty")


COOLDOWN_FILE = CACHE_DIR / "aoty_source_cooldown.json"
MIN_COOLDOWN = 6 * 60 * 60


def _check_cooldown():
    if not COOLDOWN_FILE.exists():
        return
    state = json.loads(COOLDOWN_FILE.read_text(encoding="utf-8"))
    until = state["until"]
    status = state["status"]
    if (
        type(until) not in (int, float)
        or not math.isfinite(until)
        or status not in {403, 429, 500, 502, 503, 504}
    ):
        raise ValueError("Estado do intervalo do AOTY invalido.")
    remaining = until - time.time()
    if remaining > 0:
        raise AotyRateLimitedError(
            f"AOTY em pausa apos HTTP {status}; "
            f"aguardando mais {math.ceil(remaining / 60)} minuto(s)."
        )


def _pause(status, seconds):
    # Estado de saude separado dos IDs de atividades.
    until = time.time() + seconds
    if not math.isfinite(until):
        raise ValueError("Intervalo do AOTY invalido.")
    temp = COOLDOWN_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps({"until": until, "status": status}), encoding="utf-8")
    temp.replace(COOLDOWN_FILE)


def _get(url):
    _check_cooldown()
    time.sleep(max(0, AOTY_REQUEST_DELAY_SECONDS))

    last_status = None

    for attempt in range(1, 4):
        response = SESSION.get(url, timeout=30)
        last_status = response.status_code

        if response.status_code in {403, 429}:
            # Nao insistir em uma recusa explicita de acesso ou limite.
            wait = max(
                MIN_COOLDOWN, retry_after_seconds(response.headers.get("Retry-After"), 0)
            )
            _pause(response.status_code, wait)
            raise AotyRateLimitedError(
                f"AOTY recusou a consulta (HTTP {response.status_code}); "
                f"pausa de {math.ceil(wait / 60)} minuto(s)."
            )

        if response.status_code not in {500, 502, 503, 504}:
            response.raise_for_status()
            return response.text

        wait = retry_after_seconds(response.headers.get("Retry-After"), attempt * 10)
        if attempt < 3 and wait <= 60:
            time.sleep(wait)
        else:
            _pause(last_status, max(wait, 30 * 60))
            break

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
