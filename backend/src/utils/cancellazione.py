"""
Cancellazione dei dati di una persona (art. 17 GDPR), dal sito e senza
scrivere email.

- Chi ha un profilo lo elimina dal profilo, con la password (DELETE /api/auth/me).
- Chi non ha un profilo (ospite, iscritto alla newsletter o agli avvisi, chi
  ci ha scritto) chiede la cancellazione indicando l'email e la conferma dal
  link che riceve: il link prova che la casella e' sua.

In entrambi i casi passa da `cancella`. Restano solo i dati che la legge ci
obbliga a tenere (ordini: 10 anni, art. 2220 c.c.) e il registro dei consensi
(la prova di aver rispettato le scelte, che la pulizia toglie dopo 5 anni).

Fuori dal nostro database: i servizi esterni (Stripe, PayPal, corriere)
conservano i dati del pagamento e della consegna come titolari autonomi, per
i loro obblighi; le copie nei backup spariscono entro 30 giorni.
"""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from models.db import (CardAlert, CategoryAlert, ErasureRequest, Inquiry, NewsletterSubscriber, Order, Review,
                       User, UserRole)

LOGGER = logging.getLogger("cancellazione")

VALIDITA = timedelta(hours=24)


def _ora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hash(codice: str) -> str:
    return hashlib.sha256(codice.encode()).hexdigest()


def cancella(db: Session, email: str, utente: Optional[User] = None) -> Dict[str, int]:
    """Cancella tutto quello che riguarda `email` tranne gli ordini (che si
    staccano dal profilo) e il registro dei consensi. Fa il commit."""
    from utils import consensi
    email = email.strip().lower()
    esito: Dict[str, int] = {}
    if utente is None:
        utente = db.query(User).filter(User.email == email).first()
    if utente is not None and utente.role == UserRole.ADMIN:
        raise ValueError("Gli account amministratore non si cancellano da qui.")

    ordini = [o.id for o in db.query(Order.id).filter(Order.buyer_email == email)]
    recensioni = ([Review.user_id == utente.id] if utente is not None else []) + (
        [Review.order_id.in_(ordini)] if ordini else [])
    esito["recensioni"] = (db.query(Review).filter(or_(*recensioni)).delete(synchronize_session=False)
                           if recensioni else 0)
    esito["avvisi"] = db.query(CategoryAlert).filter(CategoryAlert.email == email).delete(synchronize_session=False)
    esito["avvisi"] += db.query(CardAlert).filter(CardAlert.email == email).delete(synchronize_session=False)
    esito["newsletter"] = (db.query(NewsletterSubscriber).filter(NewsletterSubscriber.email == email)
                           .delete(synchronize_session=False))
    esito["messaggi"] = db.query(Inquiry).filter(Inquiry.email == email).delete(synchronize_session=False)
    esito["profilo"] = 0
    if utente is not None:
        if utente.marketing_consent:
            consensi.registra(db, email=email, finalita=consensi.NEWSLETTER, concesso=False,
                              fonte="eliminazione_account", testo="Dati cancellati su richiesta")
        # Indirizzi: CASCADE. Ordini: restano, staccati dal profilo (SET NULL).
        db.delete(utente)
        esito["profilo"] = 1
    db.query(ErasureRequest).filter(ErasureRequest.email == email).delete(synchronize_session=False)
    db.commit()
    LOGGER.info("Dati cancellati su richiesta: %s", esito)
    _avvisa_titolare(email, esito)
    return esito


def _avvisa_titolare(email: str, esito: Dict[str, int]) -> None:
    """Il database e' pulito, la casella Gmail no: i messaggi di e a quella
    persona vanno cercati e cancellati a mano (non abbiamo un DPA con Gmail
    che ci permetta di farlo dal codice)."""
    try:
        from utils.email import _config, send_email
        send_email(
            to=_config()["to_admin"], critica=True,
            subject="Cancellazione dati eseguita: pulisci anche la casella email",
            text_body=(f"Su richiesta dell'interessato abbiamo cancellato dal sito i dati di {email}: {esito}.\n\n"
                       f"Da fare a mano entro 30 giorni:\n"
                       f"- in Gmail cerca \"{email}\" e cancella messaggi e conversazioni (tranne fatture e "
                       f"documenti fiscali degli ordini, che vanno tenuti 10 anni);\n"
                       f"- se l'hai salvato in Packlink, in rubrica o nel telefono, toglilo anche li'.\n"
                       f"Gli ordini restano nel sito per l'obbligo fiscale.\n"))
    except Exception:  # noqa: BLE001 — la cancellazione e' fatta comunque
        LOGGER.warning("Promemoria cancellazione non inviato")


def richiedi(db: Session, email: str) -> None:
    """Manda il link di conferma. Risponde sempre uguale al chiamante: non
    deve dire a nessuno se un'email e' nei nostri archivi."""
    from utils.email import _h, _site_url, send_email
    from utils.azienda import firma
    email = email.strip().lower()
    recente = (db.query(ErasureRequest)
               .filter(ErasureRequest.email == email, ErasureRequest.created_at > _ora() - timedelta(minutes=10))
               .first())
    if recente is not None:
        return
    codice = secrets.token_urlsafe(32)
    db.add(ErasureRequest(email=email, token_hash=_hash(codice), expires_at=_ora() + VALIDITA))
    db.commit()
    link = f"{_site_url()}/cancella-i-miei-dati?t={codice}"
    testo = (f"Ciao,\n\nqualcuno (speriamo tu) ha chiesto di cancellare i dati legati a questa email su "
             f"NerdNostalgia: profilo, iscrizioni alla newsletter e agli avvisi, messaggi e recensioni.\n\n"
             f"Per confermare apri questo link entro 24 ore:\n{link}\n\n"
             f"Gli ordini restano conservati 10 anni per gli obblighi fiscali.\n"
             f"Se non sei stato tu, ignora questa email: non cancelliamo niente.\n\n{firma()}\n")
    html = f"""<html><body style="font-family:sans-serif;max-width:560px;margin:auto;color:#3d2a5c">
  <h2>Confermi la cancellazione dei dati?</h2>
  <p>Qualcuno (speriamo tu) ha chiesto di cancellare i dati legati a questa email su NerdNostalgia:
  profilo, iscrizioni alla newsletter e agli avvisi, messaggi e recensioni.</p>
  <p style="text-align:center;margin:24px 0"><a href="{_h(link)}" style="background:#3d2a5c;color:#fff;padding:10px 18px;border-radius:20px;text-decoration:none">Sì, cancella i miei dati</a></p>
  <p>Il link vale 24 ore. Gli ordini restano conservati 10 anni per gli obblighi fiscali.</p>
  <p style="color:#666;font-size:0.85em">Se non sei stato tu, ignora questa email: non cancelliamo niente.<br>{_h(firma())}</p>
</body></html>"""
    send_email(to=email, subject="Conferma la cancellazione dei tuoi dati — NerdNostalgia",
               text_body=testo, html_body=html, critica=True)


def conferma(db: Session, codice: str) -> Optional[Dict[str, int]]:
    """Il clic sul link: cancella e ritorna cosa. None se il link non vale."""
    richiesta = (db.query(ErasureRequest)
                 .filter(ErasureRequest.token_hash == _hash(codice or "")).first())
    if richiesta is None or richiesta.expires_at < _ora():
        return None
    return cancella(db, richiesta.email)
