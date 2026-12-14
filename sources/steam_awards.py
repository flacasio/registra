"""
Monitor de premios recebidos na Steam.
"""

import json
import os
from pathlib import Path

from config import STEAM_USER

from core.console import header, info, success, warning
from core.telegram import send
from core.steam import awards

from parsers.steam_awards import parse
from templates.steam_awards import make_card


MODULE = "steam_awards"


def _save_state(path, seen):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(sorted(seen)), encoding="utf-8")
    pending.replace(path)


def _notify_awards(activities, path):
    if not activities:
        warning("Nenhum premio encontrado; estado anterior preservado.")
        return 0

    # A primeira leitura cria uma referencia sem repetir o historico antigo.
    if not path.exists():
        _save_state(path, {str(activity["id"]) for activity in activities})
        warning("Base inicial dos premios salva sem enviar o historico.")
        return 0

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not all(isinstance(item, str) for item in data):
        raise ValueError("Estado dos premios Steam invalido.")
    seen = set(data)
    sent = 0

    for activity in reversed(activities):
        award_id = str(activity["id"])
        if award_id in seen:
            continue

        response = send(make_card(activity))
        if not isinstance(response, dict) or response.get("ok") is not True:
            raise RuntimeError("Telegram nao confirmou o envio do premio Steam.")
        seen.add(award_id)
        _save_state(path, seen)
        sent += 1

    if sent:
        success(f"{sent} card(s) de premios enviado(s).")
    else:
        info("Nenhum premio novo.")
    return sent


def run():
    header("Steam • Awards")

    if not STEAM_USER:
        warning("STEAM_USER nao configurado.")
        return

    info("Baixando premios...")

    html = awards()

    info("Interpretando premios...")

    activities = parse(html)

    state = os.environ.get("REZISTRO_STEAM_AWARDS_STATE")
    if not state:
        state = Path(os.environ.get("REZISTRO_CACHE_DIR", "cache")) / f"{MODULE}.json"
    _notify_awards(activities, Path(state))
