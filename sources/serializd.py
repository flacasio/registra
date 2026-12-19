"""
Monitor do Serializd.
"""

from config import SERIALIZD_USER

from core.confirmed_notifications import notify_confirmed_items
from core.console import header, info, warning
from core.serializd import activity as download_activity

from parsers.serializd import parse
from templates.serializd import make_card


MODULE = "serializd"
MAX_ACTIVITIES = 5


def run():
    header("Serializd")

    if not SERIALIZD_USER:
        warning("SERIALIZD_USER não configurado.")
        return

    info("Baixando atividades...")

    payload = download_activity()

    info("Interpretando atividades...")

    activities = parse(payload)[:MAX_ACTIVITIES]

    notify_confirmed_items(MODULE, activities, make_card, "Nenhuma atividade encontrada.")
