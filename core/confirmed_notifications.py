"""Estado duravel de monitores que confirmam cada envio antes de grava-lo."""

import json
import os
from pathlib import Path

from core.console import info, success, warning
from core.telegram import send


def _path(module):
    default = Path(os.environ.get("REZISTRO_CACHE_DIR", "cache")) / "confirmed"
    root = os.environ.get("REZISTRO_CONFIRMED_NOTIFICATIONS_DIR")
    return (Path(root) if root else default) / f"{module}.json"


def _save(path, seen):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(sorted(seen), ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


def notify_confirmed_items(module, activities, make_card, empty_message):
    if not activities:
        warning(empty_message)
        return 0

    path = _path(module)
    if not path.exists():
        # O cache legado pode estar atrasado ou conter itens ainda nao enviados.
        # Nao o use para reenviar historico durante a migracao.
        _save(path, {str(item["id"]) for item in activities})
        info(f"{module}: base inicial salva sem enviar historico.")
        return 0

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not all(isinstance(item, str) for item in data):
        raise ValueError(f"Estado de notificacoes invalido: {module}.")
    seen = set(data)
    sent = 0

    for activity in reversed(activities):
        item_id = str(activity["id"])
        if item_id in seen:
            continue

        info("Montando card...")
        card = make_card(activity)
        info("Enviando Telegram...")
        response = send(card)
        if not isinstance(response, dict) or response.get("ok") is not True:
            raise RuntimeError(f"Telegram nao confirmou o envio de {module}.")

        seen.add(item_id)
        _save(path, seen)
        sent += 1

    if sent:
        success(f"{sent} card(s) confirmado(s) pelo Telegram.")
    else:
        info("Nenhuma novidade.")
    return sent
