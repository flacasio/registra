"""
Monitor de comentarios no perfil da Steam.
"""

from core.confirmed_notifications import notify_confirmed_items
from core.console import header, info
from core.steam import comments

from parsers.steam_comments import parse_all
from templates.steam_comments import make_card


MODULE = "steam_comments"


def run():
    header("Steam • Comments")

    info("Baixando comentarios...")

    data = comments()

    info("Interpretando comentarios...")

    activities = parse_all(data)

    notify_confirmed_items(MODULE, activities, make_card, "Nenhum comentario encontrado.")
