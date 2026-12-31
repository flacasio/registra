"""
Monitor de musicas favoritadas no Last.fm.
"""

from core.confirmed_notifications import notify_confirmed_items
from core.console import header, info, warning
from core.lastfm import loved_tracks

from parsers.lastfm_loved import parse
from templates.lastfm_loved import make_card


MODULE = "lastfm_loved"


def run():
    header("Last.fm • Loved Tracks")

    info("Baixando musicas favoritadas...")

    tracks = loved_tracks()

    if not tracks:
        warning("Nenhuma musica favoritada.")
        return

    info("Interpretando atividades...")

    activities = [parse(track) for track in tracks]
    notify_confirmed_items(MODULE, activities, make_card, "Nenhuma musica favoritada.")
