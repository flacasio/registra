"""Monitor do Serializd."""

import json
import os
from pathlib import Path

from config import SERIALIZD_USER

from core.console import header, info, success, warning
from core.serializd import activity as download_activity
from core.telegram import send

from parsers.serializd import parse
from templates.serializd import make_card


MODULE = "serializd"
MAX_ACTIVITIES = 5
MAX_REMEMBERED = 500


def _save_state(path, seen):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(seen[:MAX_REMEMBERED]), encoding="utf-8")
    pending.replace(path)


def _notify_activities(activities, path):
    if not activities:
        warning("Nenhuma atividade encontrada; estado anterior preservado.")
        return 0

    if not path.exists():
        # O estado antigo pode estar desatualizado e nao confirma quais avisos
        # chegaram. Use a primeira leitura como referencia, sem reenvia-la.
        baseline = list(dict.fromkeys(str(item["id"]) for item in activities))
        _save_state(path, baseline)
        info("Base inicial do Serializd salva sem enviar o historico.")
        return 0

    seen = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(seen, list) or not all(isinstance(item, str) for item in seen):
        raise ValueError("Estado do Serializd invalido.")

    sent = 0
    for activity in reversed(activities):
        activity_id = str(activity["id"])
        if activity_id in seen:
            continue

        info("Montando card...")
        card = make_card(activity)
        info("Enviando Telegram...")
        response = send(card)
        if not isinstance(response, dict) or response.get("ok") is not True:
            raise RuntimeError("Telegram nao confirmou o envio do Serializd.")

        seen = [activity_id, *seen[:MAX_REMEMBERED - 1]]
        _save_state(path, seen)
        sent += 1

    if sent:
        success(f"{sent} card(s) enviado(s).")
    else:
        info("Nenhuma novidade.")
    return sent


def run():
    header("Serializd")

    if not SERIALIZD_USER:
        warning("SERIALIZD_USER não configurado.")
        return

    info("Baixando atividades...")
    payload = download_activity()

    info("Interpretando atividades...")
    activities = parse(payload)[:MAX_ACTIVITIES]
    state = os.environ.get("REZISTRO_SERIALIZD_STATE")
    if not state:
        state = Path(os.environ.get("REZISTRO_CACHE_DIR", "cache")) / "serializd_seen.json"
    _notify_activities(activities, Path(state))
