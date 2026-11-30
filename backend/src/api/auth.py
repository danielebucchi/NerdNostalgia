"""
Endpoint di autenticazione.

I clienti riusano la stessa tabella e lo stesso login dell'admin: cambia il
ruolo (USER contro ADMIN) e quindi cosa possono fare. Si registrano con
l'email, che diventa anche lo username: cosi' accedono con l'indirizzo e non
devono inventarsi un nome da ricordare.

NB: NIENTE `from __future__ import annotations` (vedi api/orders.py).
"""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from helpers.auth import get_current_user
from helpers.user import UserHelper, get_user_helper
from models.db import Order, User, UserRole
from models.entities.auth import TokenResponse
from models.entities.user import UserResponse
from utils.limiter import limiter
from utils.security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_access_token,
    hash_password,
    verify_password,
)
from utils.session import get_db

LOGGER = logging.getLogger("auth")

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    user_helper: UserHelper = Depends(get_user_helper),
):
    """Login via form-data (compatibile OAuth2 password flow)."""
    user = user_helper.get("username", form_data.username)
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username o password errati",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Utente disattivato",
        )

    token = create_access_token(subject=user.username, role=user.role.value)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Restituisce l'utente autenticato."""
    return UserResponse(
        id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role.value,
        is_active=current_user.is_active,
        is_verified=current_user.is_verified,
        created_at=current_user.created_at.isoformat(),
        updated_at=current_user.updated_at.isoformat(),
    )


class RegisterRequest(BaseModel):
    """Registrazione cliente.

    Il consenso promozionale e' un campo a parte e parte da False: il GDPR
    vuole che sia libero e distinto dalla creazione dell'account, quindi non
    si puo' dedurre dal fatto che uno si sia iscritto.
    """
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: Optional[str] = Field(None, max_length=255)
    marketing_consent: bool = False
    # Almeno 14 anni (art. 2-quinquies Codice Privacy): sotto, il profilo lo
    # crea un genitore.
    age_confirmed: bool = False
    # Testo e versione del consenso mostrati nel form (lib/legal.ts): la
    # prova di cosa e' stato accettato, salvata in consent_records.
    consent_text: Optional[str] = Field(None, max_length=2000)
    consent_version: Optional[str] = Field(None, max_length=40)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute;30/hour")
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Crea un account cliente e lo autentica subito.

    Chi si registra ha appena finito di scrivere email e password: chiedergli
    di rifarlo per accedere e' un passaggio inutile.
    """
    email = str(payload.email).strip().lower()

    if not payload.age_confirmed:
        raise HTTPException(
            status_code=400,
            detail="Per creare il profilo serve avere almeno 14 anni: sotto i 14 lo crea un genitore.",
        )
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=409,
            detail="Esiste già un account con questa email. Prova ad accedere.",
        )

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    user = User(
        username=email,            # si accede con l'email
        email=email,
        hashed_password=hash_password(payload.password),
        full_name=(payload.full_name or "").strip() or None,
        role=UserRole.USER,
        is_active=True,
        marketing_consent=bool(payload.marketing_consent),
        marketing_consent_at=now,
        unsubscribe_token=secrets.token_urlsafe(24),
    )
    db.add(user)
    db.flush()
    from utils import consensi
    consensi.registra(db, email=email, finalita=consensi.ETA, concesso=True, fonte="registrazione",
                      testo=consensi.TESTO_ETA_PROFILO, user_id=user.id)
    if user.marketing_consent:
        consensi.registra(db, email=email, finalita=consensi.NEWSLETTER, concesso=True, fonte="registrazione",
                          testo=payload.consent_text, versione=payload.consent_version, user_id=user.id)
    db.commit()
    db.refresh(user)

    # Ordini fatti da ospite con la stessa email: glieli attacchiamo al
    # profilo, cosi' li ritrova nello storico invece di non vederli piu'.
    recuperati = (
        db.query(Order)
        .filter(Order.buyer_email == email, Order.user_id.is_(None))
        .update({Order.user_id: user.id}, synchronize_session=False)
    )
    if recuperati:
        db.commit()
        LOGGER.info("Collegati %s ordini da ospite all'utente %s", recuperati, user.id)

    # In background: chi si registra non deve guardare uno spinner mentre
    # aspettiamo che Gmail risponda.
    from utils import mailer
    mailer.welcome(user.id)

    token = create_access_token(subject=user.username, role=user.role.value)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


# ---------------------------------------------------------------------------
# Consenso promozionale
#
# Due strade per la stessa cosa, perche' servono a due momenti diversi: il
# link in fondo alle email (token, niente login — chi vuole smettere di
# riceverle non deve prima ricordarsi la password) e l'interruttore nel
# profilo, per chi e' gia' dentro.
#
# `marketing_consent_at` registra QUANDO la spunta si e' mossa l'ultima
# volta, in un verso o nell'altro: la data da sola non dimostra niente, ma
# insieme al flag dice sia quando ha accettato sia quando ha revocato, che
# e' quello che serve se un domani qualcuno contesta un invio.
# ---------------------------------------------------------------------------


class ConsentRequest(BaseModel):
    """Il nuovo valore della spunta. False disiscrive, True riscrive."""
    marketing_consent: bool
    # Testo e versione del consenso mostrati nel form (lib/legal.ts): la
    # prova di cosa e' stato accettato, salvata in consent_records.
    consent_text: Optional[str] = Field(None, max_length=2000)
    consent_version: Optional[str] = Field(None, max_length=40)


class UnsubscribeRequest(ConsentRequest):
    # Il token e' la credenziale: chi ce l'ha ha ricevuto l'email, e tanto
    # basta. Non chiediamo anche l'indirizzo, che renderebbe il link
    # indovinabile da chi conosce l'email di qualcun altro.
    token: str = Field(..., min_length=8, max_length=64)


class ConsentResponse(BaseModel):
    email: str
    marketing_consent: bool


def _email_offuscata(email: str) -> str:
    """`mario.rossi@gmail.com` -> `ma***@gmail.com`.

    La pagina di disiscrizione deve far dire "si', e' il mio indirizzo"
    senza esporre l'email per intero: il link gira nella posta, e finisce
    nella cronologia del browser e nei log di chi sta in mezzo.
    """
    local, _, dominio = email.partition("@")
    if not dominio:
        return "***"
    visibile = local[:2] if len(local) > 2 else local[:1]
    return f"{visibile}***@{dominio}"


# Testo registrato per le scelte fatte dalla pagina del link nelle email.
_AZIONE_LINK = {False: "Disiscrizione dal link nell'email", True: "Nuova iscrizione dalla pagina del link nell'email"}


def _applica_consenso(user: User, consenso: bool) -> None:
    user.marketing_consent = consenso
    user.marketing_consent_at = datetime.now(timezone.utc).replace(tzinfo=None)
    # Account nati prima del consenso (o creati a mano) possono non avere
    # ancora un token: senza, il link in fondo alla prossima email non
    # porterebbe da nessuna parte.
    if consenso and not user.unsubscribe_token:
        user.unsubscribe_token = secrets.token_urlsafe(24)


@router.post("/unsubscribe", response_model=ConsentResponse)
@limiter.limit("30/hour")
def unsubscribe(
    payload: UnsubscribeRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Disiscrizione (o ripensamento) dal link nelle email, senza login."""
    user = (
        db.query(User)
        .filter(User.unsubscribe_token == payload.token)
        .first()
    )
    if user is None:
        # Non e' un cliente: puo' essere un iscritto alla newsletter dal
        # footer, che ha lo stesso link in fondo alle email.
        from models.db import NewsletterSubscriber
        iscritto = (
            db.query(NewsletterSubscriber)
            .filter(NewsletterSubscriber.unsubscribe_token == payload.token,
                    NewsletterSubscriber.confirmed_at.isnot(None))
            .first()
        )
        if iscritto is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Link non valido. Se vuoi smettere di ricevere le email, "
                       "scrivimi e ci penso io.",
            )
        iscritto.revoked_at = (None if payload.marketing_consent
                               else datetime.now(timezone.utc).replace(tzinfo=None))
        from utils import consensi
        consensi.registra(db, email=iscritto.email, finalita=consensi.NEWSLETTER,
                          concesso=payload.marketing_consent, fonte="link_email",
                          testo=payload.consent_text or _AZIONE_LINK[payload.marketing_consent],
                          versione=payload.consent_version)
        db.commit()
        LOGGER.info("Newsletter -> %s per iscritto %s (da link email)",
                    payload.marketing_consent, iscritto.id)
        return ConsentResponse(email=_email_offuscata(iscritto.email),
                               marketing_consent=iscritto.attivo)

    _applica_consenso(user, payload.marketing_consent)
    from utils import consensi
    consensi.registra(db, email=user.email, finalita=consensi.NEWSLETTER, concesso=payload.marketing_consent,
                      fonte="link_email", testo=payload.consent_text or _AZIONE_LINK[payload.marketing_consent],
                      versione=payload.consent_version, user_id=user.id)
    db.commit()
    LOGGER.info(
        "Consenso promozionale -> %s per utente %s (da link email)",
        payload.marketing_consent,
        user.id,
    )
    return ConsentResponse(
        email=_email_offuscata(user.email),
        marketing_consent=user.marketing_consent,
    )


@router.post("/unsubscribe/one-click", response_model=ConsentResponse)
@limiter.limit("30/hour")
def unsubscribe_one_click(t: str, request: Request, db: Session = Depends(get_db)):
    """"Annulla iscrizione" del client di posta sulla newsletter
    (List-Unsubscribe-Post, RFC 8058): un POST con il token nell'URL, senza
    pagina e senza login. Stesso effetto del link in fondo all'email."""
    if len(t) < 8 or len(t) > 64:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Link non valido.")
    return unsubscribe(UnsubscribeRequest(token=t, marketing_consent=False), request, db)


@router.get("/me/marketing-consent", response_model=ConsentResponse)
def get_marketing_consent(current_user: User = Depends(get_current_user)):
    return ConsentResponse(
        email=current_user.email,
        marketing_consent=bool(current_user.marketing_consent),
    )


@router.put("/me/marketing-consent", response_model=ConsentResponse)
def set_marketing_consent(
    payload: ConsentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """L'interruttore nel profilo. L'email di benvenuto promette che la
    spunta si trova li': questo e' quello che mantiene la promessa."""
    _applica_consenso(current_user, payload.marketing_consent)
    from utils import consensi
    consensi.registra(db, email=current_user.email, finalita=consensi.NEWSLETTER,
                      concesso=payload.marketing_consent, fonte="profilo",
                      testo=payload.consent_text or ("Spunta attivata nel profilo" if payload.marketing_consent
                                                     else "Spunta tolta nel profilo"),
                      versione=payload.consent_version, user_id=current_user.id)
    db.commit()
    return ConsentResponse(
        email=current_user.email,
        marketing_consent=current_user.marketing_consent,
    )


# ---------------------------------------------------------------------------
# Recupero password
#
# Il token viaggia solo dentro il link mandato per email: in tabella ne
# finisce l'hash, cosi' chi riuscisse a leggere il database non potrebbe
# entrare in tutti gli account.
#
# Vale un'ora e una volta sola. Un link che resta buono per sempre e' una
# seconda password permanente, dimenticata in fondo a una casella di posta
# che un domani puo' finire in mano a qualcun altro.
# ---------------------------------------------------------------------------

RESET_VALIDO_PER = timedelta(hours=1)


def _hash_token(token: str) -> str:
    """SHA-256 e non bcrypt di proposito: il token e' 32 byte casuali, non
    una password indovinabile, quindi non c'e' niente da rallentare — e il
    confronto avviene a ogni clic sul link."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=128)
    password: str = Field(..., min_length=8, max_length=128)


class MessageResponse(BaseModel):
    detail: str


@router.post("/forgot-password", response_model=MessageResponse)
@limiter.limit("5/minute;20/hour")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Manda il link per reimpostare la password.

    Risponde sempre allo stesso modo, che l'account esista o no: una
    risposta diversa trasformerebbe questo endpoint in un modo per
    sapere chi e' iscritto al sito.
    """
    email = str(payload.email).strip().lower()
    user = db.query(User).filter(User.email == email).first()

    if user is not None and user.is_active:
        token = secrets.token_urlsafe(32)
        user.reset_token_hash = _hash_token(token)
        user.reset_token_expires_at = (
            datetime.now(timezone.utc).replace(tzinfo=None) + RESET_VALIDO_PER
        )
        db.commit()

        from utils import mailer
        mailer.password_reset(user.id, token)
        LOGGER.info("Richiesto recupero password per utente %s", user.id)
    else:
        LOGGER.info("Recupero password per email sconosciuta o disattivata")

    return MessageResponse(
        detail="Se esiste un account con questa email, ti ho mandato il link "
               "per reimpostare la password. Controlla anche lo spam.",
    )


@router.post("/reset-password", response_model=MessageResponse)
@limiter.limit("10/minute;40/hour")
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Imposta la nuova password e brucia il token."""
    scaduto = HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Il link non è più valido: vale un'ora e una volta sola. "
               "Chiedine un altro e riprova.",
    )

    user = (
        db.query(User)
        .filter(User.reset_token_hash == _hash_token(payload.token))
        .first()
    )
    if user is None or not user.is_active:
        raise scaduto

    adesso = datetime.now(timezone.utc).replace(tzinfo=None)
    if user.reset_token_expires_at is None or user.reset_token_expires_at < adesso:
        raise scaduto

    user.hashed_password = hash_password(payload.password)
    # Bruciato subito: il link vale una volta sola, e se e' finito in mano
    # a qualcun altro ha appena smesso di funzionare.
    user.reset_token_hash = None
    user.reset_token_expires_at = None
    db.commit()
    LOGGER.info("Password reimpostata per utente %s", user.id)

    return MessageResponse(
        detail="Password aggiornata. Ora puoi accedere con quella nuova.",
    )


# ---------------------------------------------------------------------------
# Cancellazione dell'account
#
# Quello che se ne va: profilo, indirizzi salvati, iscrizione agli avvisi,
# recensioni scritte. Le recensioni vanno tolte a mano: il vincolo mette a
# NULL il collegamento all'utente ma il nome dell'autore resta scritto
# dentro, e quello e' pubblicato sul sito.
#
# Quello che resta: gli ORDINI. Non e' una scelta nostra — per le scritture
# contabili la legge impone dieci anni (art. 2220 c.c.), e in quel periodo
# conservarle e' un obbligo, non una facolta'. Si staccano dal profilo (il
# vincolo li mette a user_id NULL) ma i dati della vendita restano.
#
# Va detto in chiaro prima di cancellare, non scoperto dopo.
# ---------------------------------------------------------------------------


class DeleteAccountRequest(BaseModel):
    # La password e' l'unica prova che a chiedere la cancellazione sia il
    # titolare dell'account e non chi gli ha trovato il telefono sbloccato.
    password: str = Field(..., min_length=1, max_length=128)


@router.delete("/me", response_model=MessageResponse)
@limiter.limit("5/hour")
def delete_me(
    payload: DeleteAccountRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Cancella il profilo di chi lo chiede."""
    if not verify_password(payload.password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Password non corretta.",
        )

    # Un admin che si cancella da qui si chiude fuori dal suo stesso
    # negozio, e questa pagina non e' il posto per farlo.
    if current_user.role == UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Gli account amministratore non si cancellano da qui.",
        )

    from models.db import CategoryAlert, Review

    email = current_user.email
    uid = current_user.id

    recensioni = (
        db.query(Review)
        .filter(Review.user_id == uid)
        .delete(synchronize_session=False)
    )
    avvisi = (
        db.query(CategoryAlert)
        .filter(CategoryAlert.email == email)
        .delete(synchronize_session=False)
    )

    if current_user.marketing_consent:
        from utils import consensi
        consensi.registra(db, email=email, finalita=consensi.NEWSLETTER, concesso=False,
                          fonte="eliminazione_account", testo="Profilo eliminato dal cliente")
    # Gli indirizzi se ne vanno col vincolo CASCADE, gli ordini restano
    # staccandosi dal profilo (user_id -> NULL).
    db.delete(current_user)
    db.commit()

    LOGGER.info(
        "Account %s cancellato su richiesta: %s recensioni, %s avvisi",
        uid, recensioni, avvisi,
    )
    return MessageResponse(
        detail="Account cancellato. I dati degli ordini restano conservati "
               "per gli obblighi fiscali di legge.",
    )
