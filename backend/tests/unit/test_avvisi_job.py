"""Un job che fallisce manda un'email, una sola per lo stesso errore."""
import logging
import time

from utils import avvisi_job


def test_failed_job_sends_one_email_per_error(monkeypatch):
    mandate = []
    monkeypatch.setattr(avvisi_job, "_manda", lambda lg, msg, det: mandate.append((lg, msg, det)))
    # Niente thread nel test: l'email "parte" subito.
    monkeypatch.setattr(avvisi_job.threading, "Thread",
                        lambda target, args, daemon: type("T", (), {"start": lambda self: target(*args)})())
    gestore = avvisi_job.AvvisoJob(pausa=3600)
    log = logging.getLogger("scheduler-prova")
    log.addHandler(gestore)
    try:
        log.info("tutto bene")
        try:
            raise RuntimeError("eBay non risponde")
        except RuntimeError as exc:
            log.exception("Controllo vendite fallito: %s", exc)
        log.warning("Controllo vendite fallito: %s", "di nuovo")       # stesso errore: niente seconda email
        log.warning("Pulizia dati non riuscita: %s", "disco pieno")     # errore diverso: si'
    finally:
        log.removeHandler(gestore)
    assert [m[1] for m in mandate] == ["Controllo vendite fallito: eBay non risponde",
                                       "Pulizia dati non riuscita: disco pieno"]
    assert "RuntimeError" in mandate[0][2]


def test_attach_once():
    a = avvisi_job.attiva()
    b = avvisi_job.attiva()
    assert a is b
    avvisi_job.disattiva()
    assert not any(isinstance(h, avvisi_job.AvvisoJob) for h in logging.getLogger("scheduler").handlers)
