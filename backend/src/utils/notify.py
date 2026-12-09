"""
Notifiche sul telefono via ntfy (ntfy.<dominio>, l'app ntfy iscritta al
topic). Best effort: senza configurazione o con ntfy giu' non succede
niente, l'operazione che notifica va avanti lo stesso.

Env: NTFY_URL, NTFY_TOPIC, NTFY_USER, NTFY_PASSWORD (garganacl).
"""
import logging
import os
from typing import Optional

import requests

LOGGER = logging.getLogger("notify")
TIMEOUT = 5


def invia(titolo: str, testo: str, click: Optional[str] = None, tags: str = "",
          priorita: str = "default") -> bool:
    url = (os.getenv("NTFY_URL") or "").rstrip("/")
    topic = os.getenv("NTFY_TOPIC") or ""
    if not url or not topic:
        return False
    headers = {"Title": titolo.encode("utf-8"), "Priority": priorita}
    if click:
        headers["Click"] = click
    if tags:
        headers["Tags"] = tags
    utente, password = os.getenv("NTFY_USER") or "", os.getenv("NTFY_PASSWORD") or ""
    try:
        r = requests.post(f"{url}/{topic}", data=testo.encode("utf-8"), headers=headers,
                          auth=(utente, password) if utente and password else None, timeout=TIMEOUT)
        if r.status_code >= 400:
            LOGGER.warning("Notifica ntfy rifiutata (%s): %s", r.status_code, r.text[:200])
            return False
        return True
    except requests.RequestException as exc:
        LOGGER.warning("Notifica ntfy non inviata: %s", exc)
        return False
