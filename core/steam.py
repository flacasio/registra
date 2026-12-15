"""
============================================================
Rezistro
Arquivo: core/steam.py
Versão: 2.0
============================================================

Responsabilidade:
Centralizar toda a comunicação com a Steam.

Este módulo deve conhecer apenas
como conversar com a plataforma.

Os parsers, templates e sources
não devem conhecer URLs da Steam.
"""

import random
import time

import requests

from config import (
    STEAM_API_KEY,
    STEAM_USER,
)


# ==========================================================
# RESOLVE STEAM ID
# ==========================================================

def resolve_steamid():
    """
    Resolve um SteamID64.

    STEAM_USER pode ser:
    - Vanity URL
    - SteamID64
    """

    if STEAM_USER.isdigit():
        return STEAM_USER

    response = requests.get(

        "https://api.steampowered.com/"
        "ISteamUser/"
        "ResolveVanityURL/v0001/",

        params={

            "key": STEAM_API_KEY,

            "vanityurl": STEAM_USER

        },

        timeout=30

    )

    response.raise_for_status()

    data = response.json()["response"]

    if data.get("success") != 1:

        raise RuntimeError(
            "Não foi possível resolver o SteamID."
        )

    return data["steamid"]


# ==========================================================
# RECENT GAMES
# ==========================================================

def recent_games():

    steamid = resolve_steamid()

    response = requests.get(

        "https://api.steampowered.com/"
        "IPlayerService/"
        "GetRecentlyPlayedGames/"
        "v0001/",

        params={

            "key": STEAM_API_KEY,

            "steamid": steamid,

            "format": "json"

        },

        timeout=30

    )

    response.raise_for_status()

    return response.json()


def owned_games():

    steamid = resolve_steamid()

    response = requests.get(

        "https://api.steampowered.com/"
        "IPlayerService/"
        "GetOwnedGames/"
        "v0001/",

        params={

            "key": STEAM_API_KEY,

            "steamid": steamid,

            "format": "json",

            "include_appinfo": 1,

            "include_played_free_games": 1,

        },

        timeout=30

    )

    response.raise_for_status()

    return response.json()


# ==========================================================
# ACHIEVEMENTS
# ==========================================================

def player_achievements(appid):

    steamid = resolve_steamid()

    response = requests.get(

        "https://api.steampowered.com/"
        "ISteamUserStats/"
        "GetPlayerAchievements/"
        "v0001/",

        params={

            "key": STEAM_API_KEY,

            "steamid": steamid,

            "appid": appid,

            "l": "brazilian",

            "format": "json"

        },

        timeout=30

    )

    response.raise_for_status()

    return response.json()


def achievement_schema(appid):

    response = requests.get(

        "https://api.steampowered.com/"
        "ISteamUserStats/"
        "GetSchemaForGame/"
        "v2/",

        params={

            "key": STEAM_API_KEY,

            "appid": appid,

            "l": "brazilian",

            "format": "json"

        },

        timeout=30

    )

    response.raise_for_status()

    return response.json()


def achievements_page(appid):

    return (
        f"https://steamcommunity.com/id/{STEAM_USER}/"
        f"stats/{appid}/achievements/"
    )


# ==========================================================
# GAME DETAILS
# ==========================================================

def game_details(appid):

    response = requests.get(

        "https://store.steampowered.com/api/appdetails",

        params={

            "appids": appid,

            "cc": "br",

            "l": "brazilian"

        },

        timeout=30

    )

    response.raise_for_status()

    payload = response.json()

    game = payload.get(str(appid))

    if not game:

        raise RuntimeError(
            "Jogo não encontrado."
        )

    if not game.get("success"):

        raise RuntimeError(
            "Steam não retornou dados."
        )

    data = game["data"]

    price = {

        "original": None,

        "current": None,

        "discount": 0

    }

    overview = data.get("price_overview")

    if overview:

        price = {

            "original":
                overview.get("initial", 0) / 100,

            "current":
                overview.get("final", 0) / 100,

            "discount":
                overview.get(
                    "discount_percent",
                    0
                )

        }

    return {

        "appid": appid,

        "name":
            data.get(
                "name",
                "Jogo desconhecido"
            ),

        "url":
            f"https://store.steampowered.com/app/{appid}/",

        "price":
            price

    }


# ==========================================================
# WISHLIST
# ==========================================================

STORE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 "
        "(Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/137.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;"
        "q=0.9,application/json;q=0.8,*/*;q=0.7"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}


def wishlist():

    response = requests.get(

        f"https://store.steampowered.com/wishlist/id/{STEAM_USER}",

        params={

            "sort": "dateadded"

        },

        timeout=30,

        headers=STORE_HEADERS

    )

    response.raise_for_status()

    return response.text


def wishlist_json():
    urls = [
        f"https://store.steampowered.com/wishlist/id/{STEAM_USER}/wishlistdata/",
    ]
    resolution_error = None

    try:
        steamid = resolve_steamid()
        urls.append(
            f"https://store.steampowered.com/wishlist/profiles/{steamid}/wishlistdata/"
        )
    except Exception as exc:
        resolution_error = exc

    errors = []
    valid_payloads = []

    for url in urls:
        try:
            response = requests.get(
                url,
                timeout=30,
                headers=STORE_HEADERS
            )
            response.raise_for_status()
            data = response.json()

            if not isinstance(data, dict):
                raise ValueError("Wishlist retornou JSON em formato inesperado.")

            valid_payloads.append(data)

            if data:
                return data

        except (requests.RequestException, ValueError) as exc:
            errors.append(exc)

    # Um {} isolado nao prova wishlist vazia quando a rota alternativa
    # nao pode ser consultada. So aceitamos vazio quando todas as rotas
    # disponiveis responderam JSON valido e a identidade foi resolvida.
    if (
        len(valid_payloads) == len(urls)
        and valid_payloads
        and not errors
        and resolution_error is None
    ):
        return {}

    details = []

    if resolution_error is not None:
        details.append(f"SteamID: {resolution_error}")

    details.extend(str(exc) for exc in errors)
    suffix = f" ({'; '.join(details)})" if details else ""

    raise RuntimeError(
        "Wishlist da Steam degradada: "
        "nao foi possivel confirmar um resultado vazio"
        + suffix
    )


# ==========================================================
# COMMUNITY PAGES
# ==========================================================

COMMUNITY_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 "
        "(Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/137.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}


def _community_base():
    if STEAM_USER.isdigit():
        return f"https://steamcommunity.com/profiles/{STEAM_USER}"
    return f"https://steamcommunity.com/id/{STEAM_USER}"


def _community_get(path):
    url = f"{_community_base()}/{path.lstrip('/')}"
    last_response = None

    for attempt in range(1, 4):
        response = requests.get(
            url,
            timeout=30,
            headers=COMMUNITY_HEADERS,
        )
        last_response = response

        if response.status_code != 429:
            response.raise_for_status()
            return response

        retry_after = response.headers.get("Retry-After", "").strip()
        try:
            wait = float(retry_after)
        except ValueError:
            wait = attempt * 10
        time.sleep(min(60, wait) + random.uniform(1, 3))

    last_response.raise_for_status()


def community_page(path):
    return _community_get(path).text


def games_all():

    return community_page("games/?tab=all")


def games_perfect():

    return community_page("games/?tab=perfect")


def awards():

    return community_page("awards/")


def badges():

    return community_page("badges/")


def screenshots():

    return community_page("screenshots/")


def friends():

    return community_page("friends/")

# ==========================================================
# REVIEWS
# ==========================================================

def reviews():
    return _community_get("recommended/").text


# ==========================================================
# COMMENTS
# ==========================================================

def comments(count=10):

    steamid = resolve_steamid()

    response = requests.get(

        f"https://steamcommunity.com/comment/Profile/render/{steamid}/-1/",

        params={

            "start": 0,

            "count": count,

            "sessionid": "",

            "feature2": -1

        },

        timeout=30,

        headers={

            "User-Agent": (
                "Mozilla/5.0 "
                "(Windows NT 10.0; Win64; x64)"
            )

        }

    )

    response.raise_for_status()

    return response.json()
