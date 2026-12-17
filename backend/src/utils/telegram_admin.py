"""
Messaggi privati del bot Telegram a chi gestisce il negozio.

Lo stesso bot del gruppo (TELEGRAM_BOT_TOKEN, telegram_channel.py) scrive in
privato alla chat salvata in Impostazioni (telegram_admin_chat_id): la chat
di chi ha premuto "Avvia" sul bot. Il gruppo pubblico non c'entra.

Serve per le approvazioni: un messaggio con dei tasti (per esempio la notizia
della domenica, instagram_domenica.py) e la lettura delle risposte, ogni
due minuti dallo scheduler (getUpdates: il bot non ha webhook). Si accettano
solo i tasti premuti dalla chat salvata.
"""
import json
import logging
import os
from typing import Callable, Dict, List, Optional

import requests
from sqlalchemy.orm import Session

LOGGER = logging.getLogger("telegram_admin")

TIMEOUT = 20
CHIAVE_CHAT = "telegram_admin_chat_id"
CHIAVE_OFFSET = "telegram_admin_offset"

# Chi gestisce i tasti: prefisso del callback_data → funzione(db, dato) che
# torna il testo da mostrare a chi ha premuto.
GESTORI: Dict[str, Callable[[Session, str], str]] = {}


def _token() -> str:
    return (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()


def chat(db: Session) -> Optional[str]:
    from helpers.setting import SettingHelper
    valore = (SettingHelper(db=db).get_value(CHIAVE_CHAT) or "").strip()
    return valore or None


def configurato(db: Session) -> bool:
    return bool(_token() and chat(db))


def _api(metodo: str, **dati) -> dict:
    r = requests.post(f"https://api.telegram.org/bot{_token()}/{metodo}", json=dati, timeout=TIMEOUT)
    corpo = r.json() if r.content else {}
    if not corpo.get("ok"):
        raise RuntimeError(f"Telegram {metodo}: {r.status_code} {str(corpo)[:200]}")
    return corpo.get("result") or {}


def tasti(righe: List[List[tuple]]) -> dict:
    """[[("✅ Pubblica", "dom:ok:20261220"), ...]] → inline keyboard."""
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in riga] for riga in righe]}


def manda(db: Session, testo: str, bottoni: Optional[dict] = None) -> bool:
    if not configurato(db):
        return False
    try:
        _api("sendMessage", chat_id=chat(db), text=testo, parse_mode="HTML",
             **({"reply_markup": bottoni} if bottoni else {}))
        return True
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Messaggio privato non mandato: %s", exc)
        return False


def manda_video(db: Session, url: str, testo: str, bottoni: Optional[dict] = None) -> bool:
    """Il video da un URL pubblico (Telegram lo scarica da li'), con i tasti."""
    if not configurato(db):
        return False
    try:
        _api("sendVideo", chat_id=chat(db), video=url, caption=testo[:1024], parse_mode="HTML",
             supports_streaming=True, **({"reply_markup": bottoni} if bottoni else {}))
        return True
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Video privato non mandato (%s), mando il testo col link", exc)
        return manda(db, f"{testo}\n\n🎬 {url}", bottoni)


def leggi_risposte(db: Session) -> int:
    """I tasti premuti dall'ultima lettura: ognuno al suo gestore. Torna
    quanti ne ha gestiti."""
    from helpers.setting import SettingHelper
    if not configurato(db):
        return 0
    impostazioni = SettingHelper(db=db)
    try:
        offset = int(impostazioni.get_value(CHIAVE_OFFSET) or 0)
    except ValueError:
        offset = 0
    try:
        aggiornamenti = requests.get(f"https://api.telegram.org/bot{_token()}/getUpdates", timeout=TIMEOUT,
                                     params={"offset": offset or None, "timeout": 0,
                                             "allowed_updates": json.dumps(["callback_query", "message"])}
                                     ).json().get("result") or []
    except (requests.RequestException, ValueError) as exc:
        LOGGER.warning("Risposte Telegram non lette: %s", exc)
        return 0
    gestiti = 0
    mia = chat(db)
    for agg in aggiornamenti:
        offset = max(offset, int(agg["update_id"]) + 1)
        tasto = agg.get("callback_query")
        if not tasto:
            continue
        da = str((tasto.get("message") or {}).get("chat", {}).get("id") or tasto.get("from", {}).get("id"))
        risposta = "Non sei autorizzato."
        if da == mia:
            prefisso, _, dato = (tasto.get("data") or "").partition(":")
            gestore = GESTORI.get(prefisso)
            try:
                risposta = gestore(db, dato) if gestore else "Tasto sconosciuto."
                gestiti += 1
            except Exception as exc:  # noqa: BLE001
                LOGGER.warning("Tasto %s non gestito: %s", tasto.get("data"), exc)
                risposta = "Qualcosa è andato storto, riprova."
            try:
                messaggio = tasto.get("message") or {}
                _api("editMessageReplyMarkup", chat_id=mia, message_id=messaggio.get("message_id"),
                     reply_markup={"inline_keyboard": []})
                _api("sendMessage", chat_id=mia, text=risposta)
            except Exception as exc:  # noqa: BLE001
                LOGGER.info("Conferma del tasto non mostrata: %s", exc)
        try:
            _api("answerCallbackQuery", callback_query_id=tasto["id"], text=risposta[:190])
        except Exception:  # noqa: BLE001
            pass
    impostazioni.upsert(CHIAVE_OFFSET, str(offset))
    return gestiti
