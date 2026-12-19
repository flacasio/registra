"""
Monitor de reviews da Steam.
"""

from core.confirmed_notifications import notify_confirmed_items
from core.console import header, info
from core.steam import game_details, reviews

from parsers.steam_reviews import parse_all
from templates.steam_reviews import make_card


MODULE = "steam_reviews"


def run():
    header("Steam • Reviews")

    info("Baixando reviews...")

    html = reviews()

    info("Interpretando reviews...")

    activities = parse_all(html)

    def make_enriched_card(activity):
        info("Obtendo detalhes do jogo...")
        game = game_details(activity["appid"])
        return make_card({**activity, "game": game["name"]})

    notify_confirmed_items(MODULE, activities, make_enriched_card, "Usuario ainda nao possui reviews.")
