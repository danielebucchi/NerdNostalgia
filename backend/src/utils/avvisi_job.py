"""
Avviso per email quando un job automatico fallisce.

I job dello scheduler catturano i loro errori e li scrivono nel log
(scheduler, backup) a livello warning o superiore: li' non li vede nessuno.
Questo gestore di log manda un'email al titolare per ogni errore, al massimo
una ogni PAUSA per lo stesso messaggio, cosi' un job che fallisce ogni ora
non riempie la casella. L'email parte in un thread: il job non aspetta Gmail.
"""
import logging
import threading
import time
from typing import Dict

PAUSA = 6 * 3600
LOGGER_SORVEGLIATI = ("scheduler", "backup")


class AvvisoJob(logging.Handler):
    def __init__(self, pausa: float = PAUSA):
        super().__init__(level=logging.WARNING)
        self.pausa = pausa
        self._ultimo: Dict[str, float] = {}
        self._lock = threading.Lock()

    def emit(self, record: logging.LogRecord) -> None:
        chiave = f"{record.name}:{record.msg}"  # lo stesso errore, anche con dettagli diversi
        adesso = time.monotonic()
        with self._lock:
            if adesso - self._ultimo.get(chiave, -self.pausa) < self.pausa:
                return
            self._ultimo[chiave] = adesso
        try:
            messaggio = record.getMessage()
        except Exception:  # noqa: BLE001
            messaggio = str(record.msg)
        dettaglio = self.formatter.formatException(record.exc_info) if (record.exc_info and self.formatter) else (
            logging.Formatter().formatException(record.exc_info) if record.exc_info else "")
        threading.Thread(target=_manda, args=(record.name, messaggio, dettaglio), daemon=True).start()


def _manda(logger: str, messaggio: str, dettaglio: str) -> None:
    from utils.email import _config, send_email
    corpo = (f"Un'attivita' automatica del sito non e' andata a buon fine ({logger}):\n\n{messaggio}\n\n"
             f"Non ti riscrivo per lo stesso errore nelle prossime {PAUSA // 3600} ore.\n")
    if dettaglio:
        corpo += f"\nDettaglio tecnico:\n{dettaglio[-3000:]}\n"
    send_email(to=_config()["to_admin"], subject=f"⚠ NerdNostalgia: {messaggio[:90]}", text_body=corpo)


def attiva() -> AvvisoJob:
    """Aggancia il gestore ai logger dei job (una volta sola)."""
    for nome in LOGGER_SORVEGLIATI:
        lg = logging.getLogger(nome)
        for h in lg.handlers:
            if isinstance(h, AvvisoJob):
                return h
    gestore = AvvisoJob()
    for nome in LOGGER_SORVEGLIATI:
        logging.getLogger(nome).addHandler(gestore)
    return gestore


def disattiva() -> None:
    for nome in LOGGER_SORVEGLIATI:
        lg = logging.getLogger(nome)
        for h in [h for h in lg.handlers if isinstance(h, AvvisoJob)]:
            lg.removeHandler(h)
