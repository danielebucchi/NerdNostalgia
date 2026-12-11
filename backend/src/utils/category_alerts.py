"""
Notifiche "nuovo arrivo" agli iscritti di category_alerts.

Best-effort: mai sollevare verso il chiamante — la pubblicazione di un
articolo non deve fallire perche' l'SMTP e' giu'. Il token di disiscrizione
e' HMAC(JWT_SECRET_KEY, email) e vale per TUTTE le iscrizioni dell'email
(un solo click e non ricevi piu' nulla, niente gestione granulare).
"""
import hashlib
import hmac
import secrets
import logging
import os
from typing import Iterable, List

from sqlalchemy.orm import Session

from models.db import Article, CategoryAlert
from utils.email import _h, send_email

from utils.azienda import firma

LOGGER = logging.getLogger("category_alerts")


def _secret() -> bytes:
    return os.getenv("JWT_SECRET_KEY", "dev-secret-change-me").encode()


def unsubscribe_token(email: str) -> str:
    digest = hmac.new(
        _secret(), f"alerts:{email.lower().strip()}".encode(), hashlib.sha256,
    ).hexdigest()
    return digest[:32]


def verify_unsubscribe_token(email: str, token: str) -> bool:
    return hmac.compare_digest(unsubscribe_token(email), token)


def _site_url() -> str:
    return (
        os.getenv("SITE_PUBLIC_URL")
        or os.getenv("NEXT_PUBLIC_SITE_URL")
        or "https://nerdnostalgia.store"
    ).rstrip("/")


def _api_url() -> str:
    return (os.getenv("BASE_URL") or "http://localhost:7373").rstrip("/")


def _recipients_for(db: Session, article: Article) -> List[str]:
    """Email iscritte alla categoria dell'articolo, al suo parent, o a tutte
    (category_id NULL). Dedup case-insensitive."""
    category_ids: List[int] = []
    if article.category_id is not None:
        category_ids.append(article.category_id)
        if article.category is not None and article.category.parent_id is not None:
            category_ids.append(article.category.parent_id)

    query = db.query(CategoryAlert).filter(
        CategoryAlert.category_id.is_(None)
        if not category_ids
        else (
            CategoryAlert.category_id.is_(None)
            | CategoryAlert.category_id.in_(category_ids)
        )
    )
    seen: set = set()
    out: List[str] = []
    for sub in query.all():
        key = sub.email.lower().strip()
        if key not in seen:
            seen.add(key)
            out.append(sub.email)
    return out


def _codice(db: Session, email: str) -> str:
    """Il codice casuale del link di disiscrizione di quell'email: niente
    indirizzo nell'URL, che finirebbe nei log e nella cronologia."""
    riga = (db.query(CategoryAlert)
            .filter(CategoryAlert.email == email, CategoryAlert.unsubscribe_token.isnot(None)).first())
    if riga is not None:
        return riga.unsubscribe_token
    codice = secrets.token_hex(16)
    db.query(CategoryAlert).filter(CategoryAlert.email == email).update(
        {CategoryAlert.unsubscribe_token: codice}, synchronize_session=False)
    db.commit()
    return codice


def _blueprint(db: Session, article: Article):
    """La carta (blueprint CardTrader) dell'articolo: sull'articolo o sulla
    carta della collezione collegata."""
    if article.cardtrader_blueprint_id:
        return article.cardtrader_blueprint_id
    from models.db import PersonalCard
    riga = (db.query(PersonalCard.cardtrader_blueprint_id)
            .filter(PersonalCard.article_id == article.id).first())
    return riga[0] if riga else None


def avvisa_carta(db: Session, article: Article) -> int:
    """"Avvisami quando arriva questa carta": e' arrivata. Un'email a chi
    aspettava proprio lei, una volta sola (notified_at). Ritorna le inviate."""
    from datetime import datetime, timezone
    from models.db import CardAlert
    bp = _blueprint(db, article)
    if not bp:
        return 0
    in_attesa = (db.query(CardAlert)
                 .filter(CardAlert.blueprint_id == bp, CardAlert.notified_at.is_(None)).all())
    url = f"{_site_url()}/articles/{article.id}"
    prezzo = f"{article.price} {article.currency or 'EUR'}"
    inviate = 0
    for avviso in in_attesa:
        unsub = f"{_api_url()}/api/alerts/unsubscribe?t={avviso.unsubscribe_token}"
        nome = avviso.nome or article.title
        testo = "\n".join([
            f"La carta che aspettava e' arrivata: {nome}.", "", article.title, f"Prezzo: {prezzo}", "",
            f"La trova qui: {url}", "",
            "Le scriviamo una volta sola per questa carta.", "--",
            f"Per non ricevere piu' avvisi: {unsub}", "", firma()])
        html = f"""
        <div style="font-family:sans-serif;max-width:560px">
          <h2 style="color:#3d2a5c">La carta che aspettava è arrivata</h2>
          <p style="font-size:16px"><strong>{_h(article.title)}</strong></p>
          <p style="font-size:15px">Prezzo: <strong>{_h(prezzo)}</strong></p>
          <p><a href="{_h(url)}" style="display:inline-block;background:#e879a8;color:#fff;padding:10px 22px;
                border-radius:999px;text-decoration:none;font-weight:bold">Vedi la carta</a></p>
          <p style="font-size:12px;color:#888">Le scriviamo una volta sola per questa carta.<br>
            <a href="{_h(unsub)}" style="color:#888">Revoca il consenso</a></p>
          <p style="font-size:11px;color:#888">{_h(firma())}</p>
        </div>"""
        try:
            if send_email(to=avviso.email, subject=f"E' arrivata: {nome}", text_body=testo,
                          html_body=html, disiscrizione=unsub):
                inviate += 1
                avviso.notified_at = datetime.now(timezone.utc).replace(tzinfo=None)
        except Exception:  # noqa: BLE001
            LOGGER.exception("Avviso carta a %s fallito", avviso.email)
    db.commit()
    if in_attesa:
        LOGGER.info("Avvisi carta: articolo=%s blueprint=%s inviate=%d/%d", article.id, bp, inviate, len(in_attesa))
    return inviate


def notify_new_article(db: Session, article: Article) -> int:
    """Manda l'avviso "nuovo arrivo" agli iscritti pertinenti.
    Ritorna il numero di email inviate. Non solleva mai."""
    # Qui passano tutte le pubblicazioni: anche il canale Telegram.
    try:
        from utils import telegram_channel
        telegram_channel.annuncia(db, article)
    except Exception:  # noqa: BLE001
        db.rollback()
        LOGGER.exception("Annuncio Telegram fallito per articolo %s", article.id)
    try:
        avvisa_carta(db, article)
    except Exception:  # noqa: BLE001
        db.rollback()
        LOGGER.exception("Avvisi carta falliti per articolo %s", article.id)
    try:
        recipients = _recipients_for(db, article)
    except Exception:  # noqa: BLE001
        LOGGER.exception("Lookup iscritti fallito per articolo %s", article.id)
        return 0
    if not recipients:
        return 0

    article_url = f"{_site_url()}/articles/{article.id}"
    price = f"{article.price} {article.currency or 'EUR'}"
    category_name = article.category.name if article.category else None

    sent = 0
    for email_addr in recipients:
        unsub_url = f"{_api_url()}/api/alerts/unsubscribe?t={_codice(db, email_addr)}"
        subject = f"Nuovo arrivo in catalogo: {article.title}"
        text_lines = [
            f"Le segnaliamo un nuovo articolo disponibile in catalogo"
            f"{f' nella categoria {category_name}' if category_name else ''}.",
            "",
            article.title,
            f"Prezzo: {price}",
            "",
            f"Puo' consultarlo qui: {article_url}",
            "",
            "--",
            f"Per non ricevere piu' queste comunicazioni: {unsub_url}",
            "",
            firma(),
        ]
        html = f"""
        <div style="font-family:sans-serif;max-width:560px">
          <h2 style="color:#3d2a5c">Nuovo arrivo in catalogo{f" — {_h(category_name)}" if category_name else ""}</h2>
          <p style="font-size:16px"><strong>{_h(article.title)}</strong></p>
          <p style="font-size:15px">Prezzo: <strong>{_h(price)}</strong></p>
          <p><a href="{_h(article_url)}"
                style="display:inline-block;background:#e879a8;color:#fff;
                       padding:10px 22px;border-radius:999px;text-decoration:none;
                       font-weight:bold">Vedi l&apos;articolo</a></p>
          <hr style="border:none;border-top:1px solid #eee;margin:24px 0">
          <p style="font-size:12px;color:#888">
            Riceve questa comunicazione in quanto iscritto agli avvisi di
            Nerd Nostalgia.<br>
            <a href="{_h(unsub_url)}" style="color:#888">Revoca il consenso</a>
          </p>
          <p style="font-size:11px;color:#888">{_h(firma())}</p>
        </div>
        """
        try:
            if send_email(
                to=email_addr,
                subject=subject,
                text_body="\n".join(text_lines),
                html_body=html,
                disiscrizione=unsub_url,
            ):
                sent += 1
        except Exception:  # noqa: BLE001
            LOGGER.exception("Invio avviso a %s fallito", email_addr)
    LOGGER.info(
        "Avvisi nuovo arrivo: articolo=%s inviate=%d/%d",
        article.id, sent, len(recipients),
    )
    return sent


def notify_many(db: Session, articles: Iterable[Article]) -> int:
    total = 0
    for a in articles:
        total += notify_new_article(db, a)
    return total
