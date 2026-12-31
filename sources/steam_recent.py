"""
============================================================
Rezistro
Arquivo: sources/steam_recent.py
Versão: 2.0
============================================================

Responsabilidade:
Monitorar os jogos recentemente
jogados na Steam.
"""

from core.confirmed_notifications import notify_confirmed_items
from core.console import (
    header,
    info,
)
from core.steam import recent_games

from parsers.steam_recent import parse_all
from templates.steam_recent import make_card


MODULE = "steam_recent"


def run():

    header(
        "Steam • Jogos Recentes"
    )

    info(
        "Baixando jogos recentes..."
    )

    dados = recent_games()

    info(
        "Interpretando atividade..."
    )

    activities = parse_all(dados)

    notify_confirmed_items(MODULE, activities, make_card, "Nenhum jogo recente encontrado.")
