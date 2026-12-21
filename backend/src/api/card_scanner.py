"""
Scanner carte: dagli scan alla collezione, dalla collezione alla vendita.

Il giro:
1. si caricano gli scan (uno per richiesta: l'interfaccia li manda in
   fila e mostra l'avanzamento, l'OCR costa qualche secondo a carta);
2. per ogni scan si propongono i blueprint CardTrader candidati;
3. una persona conferma (o corregge) → la carta entra nella collezione
   (personal_cards) e viene valutata: CardTrader + venduti eBay;
4. dalla collezione si mette in vendita su CardTrader e/o eBay, e la si
   esporta in CSV.

Admin-only. NB: NIENTE `from __future__ import annotations` (vedi api/orders.py).
"""
import csv
import io
import logging
import zipfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from api.personal_cards import _to_response
from helpers.auth import require_admin
from models.db import CardScan, CardScanStatus, PersonalCard, PersonalCardStatus, User
from models.db.card_scan import CardBlueprint
from models.entities.personal_card import PersonalCardResponse
from utils import card_features as cf
from utils import card_index as ci
from utils import card_learning as learn
from utils import card_listing as cl
from utils import card_names_it as cn
from utils import card_ocr
from utils import card_pricing as cp
from utils import card_sfondo
from utils import scan_filename
from utils import cardtrader_client as ct
from utils import ebay_client as eb
from utils import ebay_variations
from utils import storage
from utils.cardtrader_sync import _default_game_id, _default_language, _norm_number
from utils.session import SessionLocal, get_db

LOGGER = logging.getLogger("card_scanner")

router = APIRouter(prefix="/api/card-scanner", tags=["card-scanner"])

# Le condizioni che si possono scegliere nella pagina (le stesse di CardTrader).
CONDIZIONI = {"Mint", "Near Mint", "Slightly Played", "Moderately Played", "Played", "Poor"}


def _guard_cardtrader():
    if not ct.is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CardTrader non configurato: manca CARDTRADER_JWT.",
        )


def _reverse_dal_nome(scan: CardScan) -> bool:
    return bool(((scan.ocr or {}).get("from_filename") or {}).get("reverse"))


def _prima_edizione_dal_nome(scan: CardScan) -> bool:
    return bool(((scan.ocr or {}).get("from_filename") or {}).get("prima_edizione"))


def _riallinea_quantita(db: Session, card: PersonalCard, admin_id: int, voci_prima=None) -> None:
    """Copia in piu' di una carta gia' in vendita: le inserzioni prendono la
    quantita' nuova su ogni canale, compresa la voce dell'inserzione eBay con
    varianti (prima restava alla quantita' vecchia). Ogni canale va per
    conto suo; un rifiuto resta scritto sulla carta (riallinea_canali)."""
    avvisi = cl.riallinea_canali(db, card, {"quantity"}, admin_id, voci_prima)
    for nome, errore in avvisi.items():
        LOGGER.warning("Quantita' della carta %s non aggiornata su %s: %s", card.id, nome, errore)


def _nomi_italiani(db: Session, card: PersonalCard) -> None:
    """Best-effort: una fonte giu' non deve fermare conferma o valutazione."""
    try:
        if cl.riempi_nomi_italiani(db, card):
            db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        LOGGER.warning("Nomi italiani per la carta %s non trovati: %s", card.id, exc)


def _card_or_404(db: Session, card_id: int) -> PersonalCard:
    card = db.query(PersonalCard).filter(PersonalCard.id == card_id).first()
    if not card:
        raise HTTPException(404, f"Carta {card_id} non trovata")
    return card


def _scan_or_404(db: Session, scan_id: int) -> CardScan:
    scan = db.query(CardScan).filter(CardScan.id == scan_id).first()
    if not scan:
        raise HTTPException(404, f"Scan {scan_id} non trovato")
    return scan


# ── Sessione di scansione ─────────────────────────────────────────
#
# Gioco ed espansione scelti nella pagina valgono anche per gli scan che
# arrivano dalla cartella osservata (scripts/scanner_watch.py): chi
# scansiona sceglie una volta, nella pagina, e lo script non deve sapere
# niente.

def _int_setting(db: Session, key: str) -> Optional[int]:
    from helpers.setting import SettingHelper
    v = (SettingHelper(db=db).get_value(key) or "").strip()
    return int(v) if v.isdigit() else None


def _sessione(db: Session) -> dict:
    return {
        "game_id": _int_setting(db, "card_scanner_game_id") or _default_game_id(db),
        "expansion_id": _int_setting(db, "card_scanner_expansion_id"),
    }


class SessionRequest(BaseModel):
    game_id: int = Field(..., ge=1)
    expansion_id: Optional[int] = Field(None, ge=1)


@router.put("/session")
def set_session(payload: SessionRequest, db: Session = Depends(get_db),
                _admin: User = Depends(require_admin)):
    from helpers.setting import SettingHelper
    h = SettingHelper(db=db)
    h.upsert("card_scanner_game_id", str(payload.game_id))
    h.upsert("card_scanner_expansion_id", str(payload.expansion_id or ""))
    return _sessione(db)


# ── Stato e indice ────────────────────────────────────────────────

@router.get("/status")
def scanner_status(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """Cosa c'e' e cosa manca: OCR, CardTrader, eBay, indice per gioco."""
    return {
        "ocr": card_ocr.is_available(),
        "cardtrader": ct.is_configured(),
        "ebay_sold": eb.has_app_credentials(),
        "ebay_publish": eb.is_configured(),
        "ebay_env": "sandbox" if eb.is_sandbox() else "production",
        "default_game_id": _default_game_id(db),
        "default_language": _default_language(db),
        "session": _sessione(db),
        "index": ci.build_status(db),
        "learning": learn.status(db),
        "pending_scans": db.query(CardScan).filter(CardScan.status == CardScanStatus.PENDING).count(),
    }


class IndexBuildRequest(BaseModel):
    game_id: int = Field(..., ge=1)
    # True = riscarica anche le espansioni gia' in indice (nuove carte
    # aggiunte a un set uscito da poco).
    full: bool = False


@router.post("/index/build")
def index_build(payload: IndexBuildRequest, _admin: User = Depends(require_admin)):
    """Costruisce l'indice del gioco in background (qualche minuto: un
    export CardTrader per espansione). Si segue da /status."""
    _guard_cardtrader()
    avviato = ci.start_build(payload.game_id, SessionLocal, full=payload.full)
    return {"started": avviato, "detail": None if avviato else "Indice gia' in costruzione"}


# ── Scan ──────────────────────────────────────────────────────────

class ScanResponse(BaseModel):
    id: int
    image_url: str
    original_filename: Optional[str] = None
    game_id: Optional[int] = None
    expansion_id: Optional[int] = None
    status: str
    ocr: dict = {}
    candidates: List[dict] = []
    confidence: Optional[str] = None
    note: Optional[str] = None
    back_image_url: Optional[str] = None
    # Analisi della carta scelta: {blueprint_id, reverse, first_edition,
    # condition, supports}
    features: dict = {}
    error: Optional[str] = None
    personal_card_id: Optional[int] = None
    # Per ogni carta candidata, le copie gia' in collezione (blueprint_id →
    # [{id, condition, language, reverse, first_edition, quantity}]): il
    # pannello avvisa se si sta per creare una carta identica a una che c'e'.
    in_collezione: Dict[str, List[dict]] = {}


def _gia_in_collezione(scan: CardScan) -> Dict[str, List[dict]]:
    from sqlalchemy.orm import object_session
    db = object_session(scan)
    bps = [c.get("blueprint_id") for c in (scan.candidates or []) if c.get("blueprint_id")]
    if db is None or not bps or scan.status != CardScanStatus.PENDING:
        return {}
    out: Dict[str, List[dict]] = {}
    for c in (db.query(PersonalCard)
              .filter(PersonalCard.cardtrader_blueprint_id.in_(bps),
                      PersonalCard.status == PersonalCardStatus.IN_STOCK)):
        out.setdefault(str(c.cardtrader_blueprint_id), []).append({
            "id": c.id, "condition": c.condition, "language": (c.language or "").lower(),
            "reverse": bool(c.reverse), "first_edition": bool(c.first_edition), "quantity": c.quantity or 1})
    return out


def _con_nomi_it(game_id: Optional[int], candidati: List[dict]) -> List[dict]:
    """Le espansioni Pokemon col nome italiano accanto a quello di CardTrader."""
    if game_id != cn.POKEMON or not candidati:
        return candidati
    mappa = cn.set_italiani()
    return [{**c, "expansion_name_it": cn.nome_set_it(c.get("expansion_name"), mappa)} for c in candidati]


def _scan_response(scan: CardScan) -> ScanResponse:
    return ScanResponse(
        in_collezione=_gia_in_collezione(scan),
        id=scan.id, image_url=scan.image_url, original_filename=scan.original_filename,
        game_id=scan.game_id, expansion_id=scan.expansion_id, status=scan.status,
        ocr=scan.ocr or {}, candidates=_con_nomi_it(scan.game_id, scan.candidates or []),
        confidence=scan.confidence,
        note=(scan.ocr or {}).get("variant_note"), back_image_url=scan.back_image_url,
        features=scan.features or {}, error=scan.error, personal_card_id=scan.personal_card_id,
    )


def _riconosci(db: Session, scan: CardScan, card_img, lettura) -> None:
    """Abbina e salva l'esito sullo scan. Un errore qui non perde lo scan:
    resta in coda con l'errore, e si riprova o si cerca a mano."""
    try:
        impronta = ci.dhash(card_img)
        scan.dhash = scan.dhash or impronta
        esito = ci.match(db, scan.game_id, lettura, impronta, scan.expansion_id,
                         appreso=learn.confusions(db, scan.game_id))
        scan.candidates = esito["candidates"]
        scan.confidence = esito["confidence"]
        scan.ocr = {**lettura.as_dict(), "variant_note": esito.get("note"),
                    "from_filename": (scan.ocr or {}).get("from_filename")}
        scan.error = None if esito["candidates"] else "Nessun candidato: cerca la carta a mano"
        if esito["candidates"]:
            _analizza(db, scan, esito["candidates"][0]["blueprint_id"], card_img)
    except ct.CardTraderError as exc:
        db.rollback()
        scan.error = f"CardTrader: {exc}"
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        LOGGER.exception("Riconoscimento scan %s fallito", scan.id)
        scan.error = str(exc)
    db.commit()


def _immagine_salvata(url: Optional[str]):
    path = storage.path_from_internal_url(url) if url else None
    if not path or not path.exists():
        return None
    # La carta nuda, senza tappetino: chi analizza vuole i bordi della carta.
    return card_sfondo.leggi_carta(path)


def _copertina(scan: CardScan) -> Optional[str]:
    """La copertina della carta (sul cavalletto) dal fronte. Best effort:
    senza, la carta ha comunque fronte e retro."""
    try:
        return card_sfondo.salva_copertina("scans", scan.id, scan.image_url)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Copertina dello scan %s non fatta: %s", scan.id, exc)
        return None


def _analizza(db: Session, scan: CardScan, blueprint_id: int, card_img=None) -> None:
    """Reverse, prima edizione e condizione per la carta scelta. Best
    effort: se fallisce lo scan resta confermabile a mano."""
    bp = db.query(CardBlueprint).filter(CardBlueprint.id == blueprint_id).first()
    if not bp:
        return
    try:
        fronte = card_img if card_img is not None else _immagine_salvata(scan.image_url)
        if fronte is None:
            return
        analisi = cf.analyze(
            fronte,
            ci.GAME_HINTS.get(bp.game_id),
            ci.editable_for(db, bp),
            bp.image_url,
            testo_ocr=(scan.ocr or {}).get("full_text", ""),
            retro=_immagine_salvata(scan.back_image_url),
            tarate=learn.load_thresholds(db),
        )
        scan.features = {"blueprint_id": bp.id, **analisi}
        # Prima edizione: la decide solo il nome del file ("66_1ed_SP.jpg"),
        # scritto guardando la carta. Il timbro cercato nello scan dava "si'"
        # a carte che non lo erano: la misura resta come indizio, non decide.
        misura = scan.features.get("first_edition") or {}
        scan.features["first_edition"] = {
            "value": _prima_edizione_dal_nome(scan), "source": "nome file",
            **({"score": misura["score"]} if "score" in misura else {}),
        }
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        LOGGER.warning("Analisi scan %s fallita: %s", scan.id, exc)
        scan.features = {"blueprint_id": bp.id, "error": str(exc)}
    db.commit()


@router.post("/scans", response_model=ScanResponse, status_code=status.HTTP_201_CREATED)
def upload_scan(
    file: UploadFile = File(...),
    game_id: Optional[int] = Form(None),
    expansion_id: Optional[int] = Form(None),
    language: Optional[str] = Form(None, max_length=5),
    condition: Optional[str] = Form(None, max_length=20),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Uno scan → ritaglio, OCR, candidati. Si salva la carta ritagliata e
    raddrizzata: e' quella che finisce in collezione e nelle inserzioni.

    Lingua e condizione scelte nella pagina valgono piu' di quelle lette e
    stimate, e restano nello scan: la conferma puo' arrivare dopo un
    ricaricamento della pagina."""
    _guard_cardtrader()
    if not card_ocr.is_available():
        raise HTTPException(503, "Tesseract non installato sul server")
    condition = (condition or "").strip() or None
    if condition and condition not in CONDIZIONI:
        raise HTTPException(400, f"Condizione sconosciuta: {condition}")
    if not game_id:
        # Dalla cartella osservata: valgono le scelte fatte nella pagina.
        sessione = _sessione(db)
        game_id = sessione["game_id"]
        expansion_id = expansion_id or sessione["expansion_id"]
    if not game_id:
        raise HTTPException(400, "Scegli il gioco")

    try:
        raw = storage._read_with_limit(file.file)
        card_img, lettura = card_ocr.read_card(raw, ci.GAME_HINTS.get(game_id),
                                               learn.confusions(db, game_id))
    except storage.UploadValidationError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"Immagine non leggibile: {exc}") from exc

    scelta = (language or "").strip().lower()
    # La lingua della pagina vale per la sessione; una carta giapponese,
    # coreana o cinese finita in mezzo la si riconosce dai caratteri, e
    # quello vince (un'italiana non ha kana ne' hangul).
    asiatica_letta = (lettura.language in card_ocr.LINGUE_ASIATICHE
                      and scelta not in card_ocr.LINGUE_ASIATICHE)
    if scelta and scelta != lettura.language and not asiatica_letta:
        lettura.language_read = lettura.language
        lettura.language = scelta
    # Il nome del file ("93_PL_002.jpg") lo scrive chi ha la carta in mano:
    # la sua condizione vale come quella scelta nella pagina, e il numero
    # aiuta quando l'OCR non lo legge.
    dal_nome = scan_filename.leggi(file.filename)
    condition = condition or dal_nome.condizione
    if dal_nome.numero and not lettura.number:
        lettura.number = dal_nome.numero
    lettura.condition_forced = condition
    scan = CardScan(
        image_url="", original_filename=(file.filename or "")[:255],
        game_id=game_id, expansion_id=expansion_id,
        status=CardScanStatus.PENDING, ocr={**lettura.as_dict(), "from_filename": dal_nome.as_dict()},
        candidates=[],
    )
    db.add(scan)
    db.commit()

    # Sul tappetino: e' la foto della vetrina e delle inserzioni. Le righe
    # holo non si tolgono piu' da sole: solo a mano, dal pulsante "righe".
    scan.image_url = card_sfondo.salva("scans", scan.id, card_img)
    db.commit()

    _riconosci(db, scan, card_img, lettura)
    _scarta_se_ricaricato(db, scan)
    return _scan_response(scan)


# Stesso file e stessa immagine di uno scan gia' in coda o confermato: e'
# lo stesso scan caricato di nuovo (cartella ricaricata), non un'altra
# copia. Le copie hanno un nome diverso ("_002"), quindi non c'entrano.
SOGLIA_RICARICATO = 0.95
# Ricaricare la cartella e' una cosa di oggi: un gemello confermato giorni fa
# con lo stesso nome e' un'altra carta (69.jpg il 22/11 un Weedle normale, il
# 7/12 un Weedle 1a edizione), e due copie della stessa carta in foto si
# somigliano quanto lo stesso file. Doppione solo se il gemello e' ancora in
# coda o e' stato caricato nelle ultime ore.
RICARICATO_ENTRO = timedelta(hours=12)


def _scarta_se_ricaricato(db: Session, scan: CardScan) -> None:
    if not scan.original_filename or not scan.dhash:
        return
    recente = datetime.now(timezone.utc).replace(tzinfo=None) - RICARICATO_ENTRO
    gemelli = (db.query(CardScan)
               .filter(CardScan.id != scan.id,
                       CardScan.original_filename == scan.original_filename,
                       or_(CardScan.status == CardScanStatus.PENDING,
                           (CardScan.status == CardScanStatus.CONFIRMED) & (CardScan.created_at >= recente)),
                       CardScan.dhash.isnot(None))
               .all())
    for g in gemelli:
        if learn._somiglianza(g.dhash, scan.dhash) >= SOGLIA_RICARICATO:
            scan.status = CardScanStatus.DISCARDED
            base, punto, est = (scan.original_filename or "").rpartition(".")
            altra = f"{base}_02.{est}" if punto else f"{scan.original_filename}_02"
            scan.error = (f"Gia' caricato: e' lo stesso file dello scan #{g.id}. Se e' un'altra copia "
                          f"della carta, ricaricala come {altra}")
            db.commit()
            return


@router.get("/scans", response_model=List[ScanResponse])
def list_scans(
    status_filter: str = Query(CardScanStatus.PENDING, alias="status"),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    scans = (
        db.query(CardScan).filter(CardScan.status == status_filter)
        .order_by(CardScan.id).limit(500).all()
    )
    return [_scan_response(s) for s in scans]


class RematchRequest(BaseModel):
    """Correzioni a mano quando l'OCR ha letto male."""
    expansion_id: Optional[int] = None
    number: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=200)


@router.post("/scans/{scan_id}/rematch", response_model=ScanResponse)
def rematch_scan(
    scan_id: int,
    payload: RematchRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    _guard_cardtrader()
    scan = _scan_or_404(db, scan_id)
    img = _immagine_salvata(scan.image_url)
    if img is None:
        raise HTTPException(410, "File dello scan non piu' disponibile")
    lettura = card_ocr.LetturaCarta(**{
        k: v for k, v in (scan.ocr or {}).items()
        if k in card_ocr.LetturaCarta.__dataclass_fields__
    })
    if payload.number is not None:
        lettura.number = payload.number.strip() or None
        lettura.total = None
    if payload.name is not None:
        lettura.name_text = payload.name
        lettura.full_text = payload.name
    if payload.expansion_id is not None:
        scan.expansion_id = payload.expansion_id or None
    scan.ocr = lettura.as_dict()
    _riconosci(db, scan, img, lettura)
    return _scan_response(scan)


class FeaturesRequest(BaseModel):
    blueprint_id: int = Field(..., ge=1)


@router.post("/scans/{scan_id}/features", response_model=ScanResponse)
def analyze_scan(
    scan_id: int,
    payload: FeaturesRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Rifa l'analisi per un altro candidato: reverse e prima edizione si
    misurano rispetto all'immagine della carta scelta."""
    scan = _scan_or_404(db, scan_id)
    _analizza(db, scan, payload.blueprint_id)
    return _scan_response(scan)


@router.post("/scans/back", response_model=ScanResponse)
def upload_back_by_name(
    fronte: str = Form(..., min_length=1, max_length=200),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Il retro di uno scan che non e' piu' in coda (gia' confermato),
    trovato dal nome del file del fronte ("carta12" per "carta12_retro"):
    per rifare i retro venuti male basta ritrascinarli nella pagina."""
    trovati = (db.query(CardScan)
               .filter(CardScan.status != CardScanStatus.DISCARDED,
                       CardScan.original_filename.like(f"{fronte}.%"))
               .order_by(CardScan.id.desc()).all())
    scan = next((x for x in trovati if Path(x.original_filename).stem == fronte), None)
    if scan is None:
        raise HTTPException(404, "nessun fronte con questo nome")
    return upload_back(scan.id, file, db, _admin)


@router.post("/scans/{scan_id}/back", response_model=ScanResponse)
def upload_back(
    scan_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Il retro della carta: l'usura dei bordi si vede soprattutto li'.
    Finisce anche fra le foto della carta (eBay lo apprezza)."""
    scan = _scan_or_404(db, scan_id)
    try:
        retro = card_ocr.prepare(storage._read_with_limit(file.file))
    except storage.UploadValidationError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"Immagine non leggibile: {exc}") from exc
    vecchio = scan.back_image_url
    scan.back_image_url = card_sfondo.salva("scans", scan.id, retro)
    da_cancellare = [vecchio] if vecchio else []
    # Retro arrivato dopo la conferma (lo script giornaliero, un giorno
    # dopo il fronte): va anche fra le foto della carta. Se un retro c'era
    # gia' (ricaricato perche' venuto male) lo si sostituisce al suo posto.
    if scan.personal_card_id:
        card = db.query(PersonalCard).filter(PersonalCard.id == scan.personal_card_id).first()
        if card is not None:
            immagini = [u for u in (card.images or []) if u]
            if vecchio and vecchio in immagini:
                card.images = [scan.back_image_url if u == vecchio else u for u in immagini]
            else:
                card.images = immagini + [scan.back_image_url]
            da_cancellare = cl.file_non_condivisi(db, da_cancellare, card.id)
    db.commit()
    for url in da_cancellare:
        storage.delete_file_for_url(url)
    bp_id = (scan.features or {}).get("blueprint_id") or (
        scan.candidates[0]["blueprint_id"] if scan.candidates else None)
    if bp_id:
        _analizza(db, scan, bp_id)
    return _scan_response(scan)


@router.post("/scans/{scan_id}/ruota", response_model=ScanResponse)
def ruota_scan(
    scan_id: int,
    lato: str = Query("fronte", pattern="^(fronte|retro)$"),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Gira di 90 gradi in senso orario il fronte o il retro (due volte:
    carta capovolta). La foto ruotata e' un file nuovo, cosi' il browser non
    mostra quella vecchia dalla cache; se lo scan e' gia' confermato si
    aggiorna anche fra le foto della carta (e la copertina, per il fronte)."""
    scan = _scan_or_404(db, scan_id)
    vecchio = scan.image_url if lato == "fronte" else scan.back_image_url
    path = storage.path_from_internal_url(vecchio) if vecchio else None
    if path is None or not path.exists():
        raise HTTPException(404, "Foto non trovata")
    carta = card_sfondo.leggi_carta(path).transpose(Image.Transpose.ROTATE_270)
    nuovo = card_sfondo.salva("scans", scan.id, carta)
    if lato == "fronte":
        scan.image_url = nuovo
    else:
        scan.back_image_url = nuovo
    da_cancellare = [vecchio]
    card = (db.query(PersonalCard).filter(PersonalCard.id == scan.personal_card_id).first()
            if scan.personal_card_id else None)
    if card is not None:
        immagini = [nuovo if u == vecchio else u for u in (card.images or [])]
        if lato == "fronte":
            for i, u in enumerate(immagini):
                p = storage.path_from_internal_url(u) if isinstance(u, str) else None
                if p is not None and p.exists() and card_sfondo.e_copertina(p):
                    copertina = _copertina(scan)
                    if copertina:
                        immagini[i] = copertina
                        da_cancellare.append(u)
                    break
        card.images = immagini
        da_cancellare = cl.file_non_condivisi(db, da_cancellare, card.id)
    db.commit()
    for url in da_cancellare:
        storage.delete_file_for_url(url)
    return _scan_response(scan)


class ConfirmRequest(BaseModel):
    """Condizione, reverse e prima edizione: se non li si dice, valgono
    quelli dell'analisi dello scan (quando e' sicura)."""
    blueprint_id: int = Field(..., ge=1)
    condition: Optional[str] = Field(None, max_length=20)
    language: Optional[str] = Field(None, max_length=5)
    quantity: int = Field(1, ge=1, le=999)
    reverse: Optional[bool] = None
    first_edition: Optional[bool] = None
    # Valutare subito costa due chiamate esterne: con tanti scan si puo'
    # rimandare e valutare in blocco dalla collezione.
    price_now: bool = True
    # "Aggiungi come copia": la carta identica gia' in collezione sale di
    # quantita' anche senza "_02" nel nome del file.
    come_copia: bool = False
    # Carta di Luca (impostazione della sessione nello scanner): le copie
    # confermate sono sue. Stessa carta e stesso articolo delle nostre, ma
    # contate a parte e vendute per prime.
    di_luca: bool = False
    # Quanto e' costata ogni copia (0 se non lo si dice): margini e Fiscozen.
    purchase_cost: Optional[Decimal] = Field(None, ge=0, le=100000)


@router.post("/scans/{scan_id}/confirm", response_model=PersonalCardResponse)
def confirm_scan(
    scan_id: int,
    payload: ConfirmRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Lo scan diventa una carta della collezione."""
    scan = _scan_or_404(db, scan_id)
    if scan.status != CardScanStatus.PENDING:
        raise HTTPException(409, "Scan gia' confermato o scartato")
    bp = db.query(CardBlueprint).filter(CardBlueprint.id == payload.blueprint_id).first()
    if not bp:
        raise HTTPException(400, "Blueprint non in indice: rifai la ricerca")

    letto = scan.ocr or {}
    # Il codice stampato vale solo se e' quello della carta scelta: se la
    # persona ha corretto il numero, quello letto e' sbagliato.
    stampato = letto.get("printed_code")
    if stampato and _norm_number(letto.get("number")) != bp.number_norm:
        # Il totale ("/191") di solito e' letto bene anche quando il numero
        # no: si ricompone col numero giusto, e' cio' che si cerca su eBay.
        stampato = f"{bp.collector_number}/{letto['total']}" if letto.get("total") else None

    # L'analisi vale solo se e' stata fatta su questa carta.
    analisi = scan.features or {}
    if analisi.get("blueprint_id") != bp.id:
        analisi = {}

    condizione = (payload.condition or letto.get("condition_forced")
                  or (analisi.get("condition") or {}).get("value") or "Near Mint")
    # Reverse solo se scelto a mano o scritto nel nome del file ("rev"): la
    # stima dall'immagine scambiava per reverse le holo (Jungle).
    reverse = payload.reverse if payload.reverse is not None else _reverse_dal_nome(scan)
    # Prima edizione solo se scelta a mano o scritta nel nome del file, mai
    # dalla stima sullo scan (vedi _riconosci).
    prima = payload.first_edition if payload.first_edition is not None else _prima_edizione_dal_nome(scan)

    lingua = (payload.language or letto.get("language") or _default_language(db) or "it").lower()
    # Un'altra copia di una carta gia' in magazzino (stessa carta, condizione,
    # lingua, reverse, prima edizione): sale la quantita', non nasce una
    # carta nuova. Solo se lo dice il nome del file ("93_PL_002.jpg" dopo
    # "93_PL_001.jpg") o il pannello ("Aggiungi come copia", dopo l'avviso
    # che la carta c'e' gia'): senza, la stessa carta scansionata due volte
    # per sbaglio farebbe salire la quantita' di una copia che non c'e'.
    copia_n = int(((letto.get("from_filename") or {}).get("copia")) or 0)
    copia_di = None if copia_n < 2 and not payload.come_copia else (db.query(PersonalCard)
                .filter(PersonalCard.cardtrader_blueprint_id == bp.id,
                        PersonalCard.condition == condizione,
                        PersonalCard.language == lingua,
                        PersonalCard.reverse == reverse,
                        PersonalCard.first_edition == prima,
                        PersonalCard.status == PersonalCardStatus.IN_STOCK)
                .order_by(PersonalCard.id).first())
    if copia_di is not None:
        voci_prima = ebay_variations.stato_voci(db, copia_di)
        # Il costo e' per copia: media pesata fra le copie che c'erano e queste.
        if payload.purchase_cost is not None:
            prima, nuove = int(copia_di.quantity or 1), payload.quantity
            copia_di.purchase_cost = ((Decimal(str(copia_di.purchase_cost or 0)) * prima
                                       + payload.purchase_cost * nuove) / (prima + nuove)).quantize(Decimal("0.01"))
        copia_di.quantity = int(copia_di.quantity or 1) + payload.quantity
        # Le copie di Luca stanno nella stessa carta, contate a parte.
        if payload.di_luca:
            copia_di.copie_luca = int(copia_di.copie_luca or 0) + payload.quantity
        scan.status = CardScanStatus.CONFIRMED
        scan.personal_card_id = copia_di.id
        db.commit()
        if not scan.dhash:
            img = _immagine_salvata(scan.image_url)
            scan.dhash = ci.dhash(img) if img is not None else None
        learn.learn_from_confirmation(db, scan, copia_di, bp.expansion_code or "")
        _riallinea_quantita(db, copia_di, _admin.id, voci_prima)
        db.refresh(copia_di)
        return _to_response(copia_di)

    card = PersonalCard(
        name=bp.name,
        collection=bp.expansion_name,
        card_number=bp.collector_number,
        printed_code=stampato or bp.collector_number,
        language=lingua,
        condition=condizione,
        quantity=payload.quantity,
        status=PersonalCardStatus.IN_STOCK,
        # Prima la copertina sul cavalletto, poi fronte e retro sul tappetino.
        images=[u for u in (_copertina(scan), scan.image_url, scan.back_image_url) if u],
        game_id=bp.game_id,
        cardtrader_blueprint_id=bp.id,
        cardtrader_expansion_id=bp.expansion_id,
        reverse=reverse,
        first_edition=prima,
        purchase_date=date.today(),
        purchase_source="scanner",
        copie_luca=payload.quantity if payload.di_luca else 0,
        purchase_cost=payload.purchase_cost if payload.purchase_cost is not None else Decimal("0"),
    )
    db.add(card)
    db.commit()
    _nomi_italiani(db, card)
    scan.status = CardScanStatus.CONFIRMED
    scan.personal_card_id = card.id
    db.commit()

    # Quello che la conferma insegna: lo scan diventa un riferimento della
    # carta, gli errori dell'OCR si contano, le soglie si ritarano.
    if not scan.dhash:
        img = _immagine_salvata(scan.image_url)
        scan.dhash = ci.dhash(img) if img is not None else None
    learn.learn_from_confirmation(db, scan, card, bp.expansion_code or "")

    if payload.price_now:
        try:
            cp.price_card(card)
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            LOGGER.warning("Valutazione carta %s fallita: %s", card.id, exc)
    db.refresh(card)
    return _to_response(card)


class AutoConfirmResponse(BaseModel):
    confirmed: bool
    reason: Optional[str] = None
    card: Optional[PersonalCardResponse] = None
    scan: ScanResponse


@router.post("/scans/{scan_id}/auto-confirm", response_model=AutoConfirmResponse)
def auto_confirm_scan(
    scan_id: int,
    price_now: bool = Query(True),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Conferma da sola, senza una persona, SOLO se il riconoscimento e'
    sicuro: confidenza alta e nessuna altra versione quasi identiche.
    Tutto il resto resta in coda per la pagina: una carta sbagliata in
    collezione costa piu' di una conferma a mano. Lo usa lo script che
    carica la cartella dello scanner una volta al giorno."""
    scan = _scan_or_404(db, scan_id)
    if scan.status != CardScanStatus.PENDING:
        return AutoConfirmResponse(confirmed=False, reason="gia' confermato o scartato",
                                   scan=_scan_response(scan))
    if not scan.candidates:
        motivo = "nessun candidato"
    elif scan.confidence != "alta":
        motivo = f"confidenza {scan.confidence or 'bassa'}"
    elif (scan.ocr or {}).get("variant_note"):
        motivo = "altre versioni quasi identiche"
    else:
        motivo = None
    if motivo:
        return AutoConfirmResponse(confirmed=False, reason=motivo, scan=_scan_response(scan))
    carta = confirm_scan(
        scan_id,
        ConfirmRequest(blueprint_id=scan.candidates[0]["blueprint_id"], price_now=price_now),
        db=db, _admin=_admin,
    )
    return AutoConfirmResponse(confirmed=True, card=carta, scan=_scan_response(scan))


@router.delete("/scans/{scan_id}", status_code=status.HTTP_204_NO_CONTENT)
def discard_scan(scan_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    scan = _scan_or_404(db, scan_id)
    if scan.status == CardScanStatus.PENDING:
        scan.status = CardScanStatus.DISCARDED
        db.commit()
        for url in (scan.image_url, scan.back_image_url):
            if url:
                storage.delete_file_for_url(url)
    return None


@router.post("/scans/{scan_id}/restore", response_model=ScanResponse)
def restore_scan(scan_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """Scartato come doppione ma non lo era (un'altra copia, o un'altra
    carta con lo stesso nome di file): torna in coda da confermare."""
    scan = _scan_or_404(db, scan_id)
    if scan.status != CardScanStatus.DISCARDED or not scan.image_url:
        raise HTTPException(409, "Si riprendono solo gli scan scartati come doppioni")
    if _immagine_salvata(scan.image_url) is None:
        raise HTTPException(409, "L'immagine dello scan non c'e' piu': ricaricalo")
    scan.status = CardScanStatus.PENDING
    scan.error = None
    db.commit()
    return _scan_response(scan)


@router.get("/blueprints/search")
def search_blueprints(
    game_id: int = Query(...),
    q: str = Query(..., min_length=2),
    expansion_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Ricerca a mano nell'indice, per nome o numero."""
    query = db.query(CardBlueprint).filter(CardBlueprint.game_id == game_id)
    if expansion_id:
        query = query.filter(CardBlueprint.expansion_id == expansion_id)
    query = query.filter(or_(
        CardBlueprint.name.ilike(f"%{q.strip()}%"),
        CardBlueprint.number_norm == _norm_number(q),
    ))
    return _con_nomi_it(game_id, [
        {"blueprint_id": b.id, "name": b.name, "version": b.version, "number": b.collector_number,
         "expansion_id": b.expansion_id, "expansion_name": b.expansion_name,
         "expansion_code": b.expansion_code, "image_url": b.image_url}
        for b in query.order_by(CardBlueprint.name).limit(40)
    ])


# ── Collezione ────────────────────────────────────────────────────

@router.get("/cards", response_model=List[PersonalCardResponse])
def list_cards(
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Le carte abbinate a CardTrader (quelle passate dallo scanner o
    abbinate a mano): il catalogo di cio' che si ha."""
    q = db.query(PersonalCard).filter(PersonalCard.cardtrader_blueprint_id.isnot(None))
    if status_filter:
        q = q.filter(PersonalCard.status == status_filter)
    if search and search.strip():
        t = f"%{search.strip()}%"
        q = q.filter(or_(PersonalCard.name.ilike(t), PersonalCard.collection.ilike(t),
                         PersonalCard.printed_code.ilike(t)))
    carte = [_to_response(c) for c in q.order_by(PersonalCard.id.desc()).limit(2000)]
    # Le copie vendute di ogni carta (vendite parziali), in una query sola.
    per_carta: Dict[int, List[dict]] = {}
    for v in (db.query(PersonalCard)
              .filter(PersonalCard.copia_di.in_([c.id for c in carte]),
                      PersonalCard.status == PersonalCardStatus.SOLD)
              .order_by(PersonalCard.sold_date)):
        per_carta.setdefault(v.copia_di, []).append({
            "quantita": v.quantity or 1, "data": v.sold_date.isoformat() if v.sold_date else None,
            "piattaforma": v.sold_platform, "prezzo": float(v.sale_price) if v.sale_price is not None else None})
    for c in carte:
        c.copie_vendute = per_carta.get(c.id, [])
    return carte


@router.delete("/cards/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_card(card_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """Toglie la carta dalla collezione, con i suoi scan.

    Se e' in vendita la si ritira prima da ogni canale. Se un marketplace
    non risponde ci si ferma senza cancellare: l'inserzione resterebbe viva
    senza piu' niente che la ricordi, e la carta si potrebbe vendere senza
    averla."""
    card = _card_or_404(db, card_id)
    sul_sito = card.article is not None and card.article.status.value == "PUBLISHED"
    for attiva, ritira in ((card.cardtrader_product_id, cl.unpublish_cardtrader),
                           (card.ebay_listing_id or card.ebay_group_key, cl.unpublish_ebay),
                           (sul_sito, cl.unpublish_site)):
        if attiva:
            _esegui(ritira, db, card)
    file = list(card.images or [])
    for scan in db.query(CardScan).filter(CardScan.personal_card_id == card.id):
        file += [scan.image_url, scan.back_image_url]
        db.delete(scan)
    file = cl.file_non_condivisi(db, file, card.id)
    db.delete(card)
    db.commit()
    for url in file:
        storage.delete_file_for_url(url)
    return None


class CorrectRequest(BaseModel):
    """Correzione di una carta confermata male. Solo i campi da cambiare."""
    blueprint_id: Optional[int] = Field(None, ge=1)
    condition: Optional[str] = Field(None, max_length=20)
    language: Optional[str] = Field(None, max_length=5)
    reverse: Optional[bool] = None
    first_edition: Optional[bool] = None
    quantity: Optional[int] = Field(None, ge=1, le=999)
    # Di quantity, quante sono di Luca.
    copie_luca: Optional[int] = Field(None, ge=0, le=999)
    # Costo d'acquisto per copia.
    purchase_cost: Optional[Decimal] = Field(None, ge=0, le=100000)


class CorrectResponse(BaseModel):
    card: PersonalCardResponse
    # Canali in cui la correzione non e' arrivata: canale → errore
    warnings: Dict[str, str] = {}


@router.patch("/cards/{card_id}", response_model=CorrectResponse)
def correct_card(card_id: int, payload: CorrectRequest, db: Session = Depends(get_db),
                 _admin: User = Depends(require_admin)):
    """Corregge la carta in collezione e la riallinea dove e' in vendita
    (sito, CardTrader, eBay singola o con varianti)."""
    card = _card_or_404(db, card_id)
    if card.status == PersonalCardStatus.SOLD:
        raise HTTPException(400, "La carta e' gia' venduta: non si corregge piu'")
    if payload.condition and payload.condition not in CONDIZIONI:
        raise HTTPException(400, f"Condizione sconosciuta: {payload.condition}")
    voci_prima = ebay_variations.stato_voci(db, card)
    try:
        cambiati = cl.correggi_carta(
            db, card, blueprint_id=payload.blueprint_id, condition=payload.condition,
            language=payload.language, reverse=payload.reverse,
            first_edition=payload.first_edition, quantity=payload.quantity,
            copie_luca=payload.copie_luca, purchase_cost=payload.purchase_cost)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    # Le copie di Luca non cambiano niente sui marketplace (il segno del sito
    # lo mette correggi_carta).
    avvisi = cl.riallinea_canali(db, card, cambiati - {"copie_luca", "purchase_cost"}, _admin.id, voci_prima)
    db.refresh(card)
    return CorrectResponse(card=_to_response(card), warnings=avvisi)


# ── Collezione: controllo delle condizioni ───────────────────────

class ControlloCondizione(BaseModel):
    id: int
    nome: str
    set: Optional[str]
    numero: Optional[str]
    condizione: Optional[str]
    stimata: str
    distanza: int
    motivo: str
    epoca: str
    angolo_peggiore: Optional[str]
    fronte: Optional[str]
    retro: Optional[str]
    # Dove sta la carta in ciascuna scansione: {x0, y0, x1, y1, w, h} in px.
    carta_fronte: Optional[dict] = None
    carta_retro: Optional[dict] = None
    article_id: Optional[int]
    prezzo: Optional[float]


@router.get("/controllo-condizioni", response_model=List[ControlloCondizione])
def controllo_condizioni(min_distanza: int = Query(2, ge=1, le=3), db: Session = Depends(get_db),
                         _admin: User = Depends(require_admin)):
    """Le carte non vendute la cui condizione e' lontana da quella misurata
    sulle scansioni (utils/condizione_misure): da ricontrollare. Prima le
    piu' lontane. Quelle confermate ("va bene cosi'") non tornano finche'
    non cambiano condizione o scansioni."""
    from utils import condizione_misure as cm
    righe = []
    for card in (db.query(PersonalCard)
                 .filter(PersonalCard.status != PersonalCardStatus.SOLD,
                         PersonalCard.misure_condizione.isnot(None)).all()):
        m = card.misure_condizione or {}
        st = m.get("stima") or {}
        d = cm.distanza(card.condition, st.get("condizione"))
        if d is None or d < min_distanza or m.get("ignorata_per") == card.condition:
            continue
        angoli = (m.get("retro") or {}).get("angoli") or {}
        immagini = m.get("immagini") or [None, None]
        righe.append(ControlloCondizione(
            id=card.id, nome=card.name_it or card.name, set=card.collection_it or card.collection,
            numero=card.printed_code or card.card_number, condizione=card.condition,
            stimata=st["condizione"], distanza=d, motivo=st.get("motivo") or "", epoca=m.get("epoca") or "",
            angolo_peggiore=max(angoli, key=angoli.get) if angoli else None,
            fronte=immagini[0], retro=immagini[1], article_id=card.article_id,
            carta_fronte=(m.get("riquadri") or {}).get("fronte"), carta_retro=(m.get("riquadri") or {}).get("retro"),
            prezzo=float(card.list_price) if card.list_price is not None else None))
    righe.sort(key=lambda r: (-r.distanza, r.id))
    return righe


@router.post("/cards/{card_id}/condizione-ok", status_code=204)
def condizione_ok(card_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """La condizione data resta quella, nonostante la misura: non si
    ripropone piu' (finche' non cambiano condizione o scansioni)."""
    card = _card_or_404(db, card_id)
    card.misure_condizione = {**(card.misure_condizione or {}), "ignorata_per": card.condition}
    db.commit()


@router.post("/controllo-condizioni/misura")
def misura_condizioni(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """Misura subito le carte senza misure (di notte lo fa lo scheduler)."""
    from utils import condizione_misure as cm
    return {"misurate": cm.aggiorna(db, limite=1000)}


# ── Collezione: prezzi ────────────────────────────────────────────

class PricedResponse(BaseModel):
    card: PersonalCardResponse
    warnings: dict = {}
    ebay_sold_url: str


@router.post("/cards/{card_id}/price", response_model=PricedResponse)
def price_card(card_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    card = _card_or_404(db, card_id)
    avvisi = cp.price_card(card)
    # Rivalutare riempie anche i nomi italiani mancanti: e' il modo di
    # sistemare le carte confermate prima che ci fossero.
    _nomi_italiani(db, card)
    db.commit()
    db.refresh(card)
    return PricedResponse(card=_to_response(card), warnings=avvisi, ebay_sold_url=cp.ebay_sold_url(card))


class ManualSoldRequest(BaseModel):
    """Prezzi dei venduti copiati dalla ricerca eBay, separati da spazi,
    a capo o punto e virgola. Vuoto = torna a leggerli dall'API."""
    prices: str = Field("", max_length=2000)


@router.post("/cards/{card_id}/ebay-sold", response_model=PricedResponse)
def manual_ebay_sold(
    card_id: int,
    payload: ManualSoldRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    card = _card_or_404(db, card_id)
    prezzi = cp.parse_manual_prices(payload.prices)
    if prezzi:
        # Nell'ordine incollato: i primi sono i piu' recenti, come li
        # mostra eBay ordinando per "conclusi di recente".
        vendite = [{"title": None, "price": p, "date": None, "url": None} for p in prezzi]
        riepilogo = {
            "avg": round(sum(prezzi[:cp.ULTIME_VENDITE]) / len(prezzi[:cp.ULTIME_VENDITE]), 2),
            "count": len(prezzi[:cp.ULTIME_VENDITE]),
            "sales": vendite[:cp.ULTIME_VENDITE],
        }
        cp.apply_ebay(card, riepilogo, "manuale")
    else:
        cp.apply_ebay(card, None, "api")
    cp.refresh_suggested(card)
    db.commit()
    db.refresh(card)
    return PricedResponse(card=_to_response(card), warnings={}, ebay_sold_url=cp.ebay_sold_url(card))


@router.get("/cards/{card_id}/ebay-sold-url")
def ebay_sold_url(card_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    return {"url": cp.ebay_sold_url(_card_or_404(db, card_id))}


# ── Collezione: vendita ───────────────────────────────────────────

def _esegui(fn, db: Session, card: PersonalCard, canale: Optional[str] = None):
    """`canale` (cardtrader / ebay): il rifiuto resta scritto sulla carta."""
    try:
        return fn(db, card)
    except ValueError as exc:
        db.rollback()
        if canale:
            cl.segna_errore(db, card, canale, str(exc))
        raise HTTPException(400, str(exc)) from exc
    except (ct.CardTraderError, eb.EbayError) as exc:
        db.rollback()
        detail = f"{exc} (body={exc.body})" if getattr(exc, "body", None) else str(exc)
        if canale:
            cl.segna_errore(db, card, canale, detail)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail) from exc


class PublishEverywhereRequest(BaseModel):
    """Canali su cui mettere in vendita la carta, insieme."""
    site: bool = False
    cardtrader: bool = False
    ebay: bool = False


class EsitoCanale(BaseModel):
    ok: bool
    detail: Optional[str] = None


@router.post("/cards/{card_id}/publish", response_model=Dict[str, EsitoCanale])
def publish_everywhere(
    card_id: int,
    payload: PublishEverywhereRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """La carta in vendita su piu' canali in un colpo. Ogni canale va per
    conto suo: eBay che rifiuta non deve lasciare la carta fuori dal sito e
    da CardTrader. Se e' gia' in vendita su un canale, l'inserzione si
    riallinea (prezzo, quantita') invece di duplicarsi."""
    card = _card_or_404(db, card_id)
    canali = [
        ("cardtrader", payload.cardtrader, cl.publish_cardtrader,
         None if ct.is_configured() else "CardTrader non configurato"),
        ("site", payload.site, lambda d, c: cl.publish_site(d, c, _admin.id), None),
        ("ebay", payload.ebay, cl.publish_ebay, None),
    ]
    esiti: Dict[str, EsitoCanale] = {}
    for nome, richiesto, fn, bloccato in canali:
        if not richiesto:
            continue
        if bloccato:
            esiti[nome] = EsitoCanale(ok=False, detail=bloccato)
            continue
        try:
            fn(db, card)
            esiti[nome] = EsitoCanale(ok=True)
        except (ValueError, ct.CardTraderError, eb.EbayError) as exc:
            db.rollback()
            esiti[nome] = EsitoCanale(ok=False, detail=str(exc))
            cl.segna_errore(db, card, nome, str(exc))
        except Exception as exc:  # noqa: BLE001 — un canale non ferma gli altri
            db.rollback()
            LOGGER.exception("Pubblicazione %s della carta %s fallita", nome, card_id)
            esiti[nome] = EsitoCanale(ok=False, detail=str(exc))
            cl.segna_errore(db, card, nome, str(exc))
        db.refresh(card)
    return esiti


@router.post("/cards/{card_id}/cardtrader")
def publish_cardtrader(card_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    _guard_cardtrader()
    return _esegui(cl.publish_cardtrader, db, _card_or_404(db, card_id), "cardtrader")


@router.delete("/cards/{card_id}/cardtrader")
def unpublish_cardtrader(card_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    _guard_cardtrader()
    _esegui(cl.unpublish_cardtrader, db, _card_or_404(db, card_id))
    return {"ok": True}


@router.post("/cards/{card_id}/site")
def publish_site(card_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """In vetrina sul sito, con le foto dello scan."""
    return _esegui(lambda d, c: cl.publish_site(d, c, _admin.id), db, _card_or_404(db, card_id))


@router.delete("/cards/{card_id}/site")
def unpublish_site(card_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    _esegui(cl.unpublish_site, db, _card_or_404(db, card_id))
    return {"ok": True}


# ── Collezione: carte identiche ───────────────────────────────────

class CartaDoppia(BaseModel):
    id: int
    quantity: int
    copie_luca: int = 0  # di quantity, quante di Luca
    canali: List[str]
    bloccata: str = ""


class GruppoDoppie(BaseModel):
    nome: str
    dettagli: str
    carte: List[CartaDoppia]


@router.get("/duplicates", response_model=List[GruppoDoppie])
def duplicates(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """Le carte identiche in collezione, a gruppi: la prima e' quella che
    si tiene accorpando."""
    from utils import accorpa_carte as acc
    out = []
    for gruppo in acc.gruppi(db):
        c = gruppo[0]
        dettagli = " · ".join(p for p in (
            cl.set_vetrina(c), c.printed_code or c.card_number, (c.language or "").upper(), c.condition,
            "Reverse" if c.reverse else "", "1ª ed." if c.first_edition else "") if p)
        out.append(GruppoDoppie(nome=cl.nome_vetrina(c), dettagli=dettagli, carte=[
            CartaDoppia(id=x.id, quantity=x.quantity or 1, copie_luca=int(x.copie_luca or 0),
                        canali=acc.canali_attivi(x), bloccata=acc.bloccata(x))
            for x in gruppo]))
    return out


class MergeRequest(BaseModel):
    card_ids: List[int] = Field(..., min_length=2, max_length=50)


class MergeResponse(BaseModel):
    card_id: int
    quantity: int
    accorpate: List[int]
    canali: List[str]
    # Canali in cui la quantita' nuova non e' arrivata: canale → errore
    avvisi: Dict[str, str] = {}


@router.post("/merge", response_model=MergeResponse)
def merge(payload: MergeRequest, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """Accorpa carte identiche in una, con la quantita' sommata: le altre si
    ritirano da ogni canale e si cancellano, quella tenuta si ripubblica con
    la quantita' nuova dove almeno una era in vendita."""
    from utils import accorpa_carte as acc
    try:
        return acc.accorpa(db, payload.card_ids, _admin.id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/sync-sales")
def sync_sales(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """Il controllo delle vendite su CardTrader/eBay subito, senza
    aspettare il giro dei 15 minuti."""
    from utils import sales_sync
    return sales_sync.run(db)


class EbayGroupRequest(BaseModel):
    card_ids: List[int]
    title: Optional[str] = None
    # Per aggiungere carte a un'inserzione con varianti gia' pubblicata.
    group_key: Optional[str] = None


@router.post("/ebay-group")
def publish_ebay_group(payload: EbayGroupRequest, db: Session = Depends(get_db),
                       _admin: User = Depends(require_admin)):
    """Le carte scelte in un'unica inserzione eBay con varianti."""
    carte = [_card_or_404(db, cid) for cid in dict.fromkeys(payload.card_ids)]
    try:
        return ebay_variations.publish_group(db, carte, payload.title, payload.group_key)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except eb.EbayError as exc:
        db.rollback()
        detail = f"{exc} (body={exc.body})" if getattr(exc, "body", None) else str(exc)
        for c in carte:
            cl.segna_errore(db, c, "ebay", f"inserzione con varianti: {detail}")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail) from exc


@router.post("/sfondo-nero")
def sfondo_nero_retroattivo(limite: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db),
                            _admin: User = Depends(require_admin)):
    """Mette sullo sfondo nero le foto gia' caricate: scan (fronte e retro)
    e le loro copie negli articoli, `limite` per volta: si richiama finche'
    `finito` e' vero. Rifarlo non cambia quelle gia' fatte."""
    return card_sfondo.applica_a_tutto(db, limite)


@router.post("/copertine")
def copertine_retroattive(limite: int = Query(100, ge=1, le=1000), db: Session = Depends(get_db),
                          _admin: User = Depends(require_admin)):
    """La copertina sul cavalletto per le carte caricate prima: prima fra
    le foto della carta e del suo articolo. Si richiama finche' `finito` e'
    vero; rifarlo non ne aggiunge una seconda."""
    return card_sfondo.copertine_retroattive(db, limite)


class LucaRequest(BaseModel):
    ids: List[int] = Field(..., min_length=1, max_length=500)
    di_luca: bool


@router.post("/cards/luca")
def segna_di_luca(payload: LucaRequest, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """Tutte le copie delle carte di Luca (o nessuna), e il segno sugli
    articoli del sito che ne vengono."""
    carte = db.query(PersonalCard).filter(PersonalCard.id.in_(payload.ids)).all()
    for card in carte:
        cl.segna_di_luca(card, payload.di_luca)
    db.commit()
    return {"aggiornate": len(carte)}


def _foto_della_carta(card: PersonalCard) -> List[Path]:
    """Le foto salvate della carta e del suo articolo sul sito (copie)."""
    urls = list(card.images or [])
    if card.article is not None:
        urls += list(card.article.images or [])
    percorsi = []
    for u in dict.fromkeys(urls):
        p = storage.path_from_internal_url(u) if isinstance(u, str) else None
        if p is not None and p.exists():
            percorsi.append(p)
    return percorsi


def _togli_righe_carta(card: PersonalCard) -> int:
    sistemate = 0
    for p in _foto_della_carta(card):
        try:
            sistemate += card_sfondo.togli_righe(p)
        except Exception as exc:  # noqa: BLE001 — una foto rotta non ferma le altre
            LOGGER.warning("Righe holo non tolte da %s: %s", p, exc)
    return sistemate


@router.post("/cards/{card_id}/righe")
def togli_righe_carta(card_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """Toglie le righe holo dalle foto gia' salvate di una carta (e del suo
    articolo). Le foto senza righe restano come sono."""
    card = _card_or_404(db, card_id)
    return {"card_id": card.id, "sistemate": _togli_righe_carta(card), "foto": len(_foto_della_carta(card))}


@router.post("/righe")
def togli_righe_tutte(da_id: int = Query(0, ge=0), limite: int = Query(40, ge=1, le=500),
                      db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """Come sopra per tutte le carte in collezione, `limite` carte per volta
    dall'id `da_id` (ogni foto va analizzata e ricompressa). Si richiama con
    `prossimo` finche' `finito` e' vero."""
    carte = (db.query(PersonalCard)
             .filter(PersonalCard.id >= da_id, PersonalCard.status != PersonalCardStatus.SOLD)
             .order_by(PersonalCard.id).limit(limite + 1).all())
    giro, resto = carte[:limite], carte[limite:]
    sistemate = sum(_togli_righe_carta(c) for c in giro)
    return {"carte": len(giro), "sistemate": sistemate, "finito": not resto,
            "prossimo": resto[0].id if resto else None}


@router.get("/ebay-groups")
def list_ebay_groups(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """Le inserzioni con varianti pubblicate, per aggiungerci carte. Per
    riconoscerle nel menu: titolo (da eBay), set e numero delle carte in
    vendita, ultimo aggiornamento e link."""
    carte = (db.query(PersonalCard)
             .filter(PersonalCard.ebay_group_key.isnot(None), PersonalCard.ebay_listing_id.isnot(None))
             .all())
    gruppi: Dict[str, dict] = {}
    for c in carte:
        g = gruppi.setdefault(c.ebay_group_key, {
            "group_key": c.ebay_group_key, "listing_id": c.ebay_listing_id,
            "url": cl.ebay_listing_url(c), "title": None, "count": 0, "sold": 0,
            "sets": [], "updated_at": None,
        })
        if c.status == PersonalCardStatus.SOLD:
            g["sold"] += 1
            continue
        g["count"] += 1
        nome_set = cl.set_vetrina(c)
        if nome_set and nome_set not in g["sets"]:
            g["sets"].append(nome_set)
        if c.ebay_synced_at and (g["updated_at"] is None or c.ebay_synced_at > g["updated_at"]):
            g["updated_at"] = c.ebay_synced_at
    for g in gruppi.values():
        # Il titolo sta su eBay: se non risponde, il menu usa set e numero.
        try:
            g["title"] = (eb.get_inventory_item_group(g["group_key"]) or {}).get("title")
        except eb.EbayError:
            pass
    return sorted(gruppi.values(), key=lambda g: g["updated_at"] or datetime.min, reverse=True)


@router.post("/cards/{card_id}/ebay")
def publish_ebay(card_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    return _esegui(cl.publish_ebay, db, _card_or_404(db, card_id), "ebay")


@router.delete("/cards/{card_id}/ebay")
def unpublish_ebay(card_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    _esegui(cl.unpublish_ebay, db, _card_or_404(db, card_id))
    return {"ok": True}


# ── Collezione: CSV ───────────────────────────────────────────────

COLONNE_CSV = [
    ("id", lambda c: c.id),
    ("nome", lambda c: c.name),
    ("espansione", lambda c: c.collection),
    ("numero", lambda c: c.printed_code or c.card_number),
    ("lingua", lambda c: c.language),
    ("condizione", lambda c: c.condition),
    ("quantita", lambda c: c.quantity),
    ("prima_edizione", lambda c: "si" if c.first_edition else ""),
    ("reverse", lambda c: "si" if c.reverse else ""),
    ("stato", lambda c: c.status),
    ("prezzo_cardtrader", lambda c: c.cardtrader_price),
    ("media_venduti_ebay", lambda c: c.ebay_sold_avg),
    ("n_venduti_ebay", lambda c: c.ebay_sold_count),
    ("prezzo_suggerito", lambda c: c.estimated_value),
    ("prezzo_vendita", lambda c: c.list_price),
    ("costo_acquisto", lambda c: c.purchase_cost),
    ("in_vendita_cardtrader", lambda c: "si" if c.cardtrader_product_id else ""),
    ("in_vendita_ebay", lambda c: "si" if c.ebay_listing_id else ""),
    ("cardtrader_blueprint_id", lambda c: c.cardtrader_blueprint_id),
    ("valutata_il", lambda c: c.prices_updated_at.date().isoformat() if c.prices_updated_at else ""),
    ("scan", lambda c: (c.images or [""])[0]),
    ("note", lambda c: c.notes),
]


def _cella(v) -> str:
    if v is None:
        return ""
    # Excel italiano: virgola decimale, cosi' i prezzi restano numeri.
    if hasattr(v, "quantize"):
        return f"{v:.2f}".replace(".", ",")
    return str(v)


@router.get("/cards/export.csv")
def export_csv(
    status_filter: Optional[str] = Query(None, alias="status"),
    only_scanned: bool = Query(False),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """La collezione in CSV (separatore ; per Excel italiano, con BOM per
    gli accenti)."""
    q = db.query(PersonalCard)
    if status_filter:
        q = q.filter(PersonalCard.status == status_filter)
    if only_scanned:
        q = q.filter(PersonalCard.cardtrader_blueprint_id.isnot(None))
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow([nome for nome, _ in COLONNE_CSV])
    for c in q.order_by(PersonalCard.collection, PersonalCard.card_number, PersonalCard.id):
        w.writerow([_cella(f(c)) for _, f in COLONNE_CSV])
    nome = f"collezione-carte-{date.today().isoformat()}.csv"
    return Response(
        content="﻿" + out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nome}"'},
    )


# ── Pacchetto per Windows ─────────────────────────────────────────

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
# (file nel repo, nome nello ZIP)
FILE_PACCHETTO = [
    ("scanner_sync.py", "scanner_sync.py"),
    ("installa-scanner-sync.ps1", "installa-scanner-sync.ps1"),
    ("windows/Installa.cmd", "Installa.cmd"),
    ("windows/Installa.ps1", "Installa.ps1"),
    ("windows/Disinstalla.cmd", "Disinstalla.cmd"),
    ("windows/Disinstalla.ps1", "Disinstalla.ps1"),
    ("windows/LEGGIMI.txt", "LEGGIMI.txt"),
]


def _a_capo_windows(testo: str) -> bytes:
    """I .cmd con gli a capo Unix su certi Windows saltano le righe; il
    Blocco note vecchio mostra tutto su una riga. Meglio CRLF ovunque."""
    return testo.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8")


@router.get("/windows-kit")
def windows_kit(_admin: User = Depends(require_admin)):
    """Lo ZIP da scaricare sul PC dello scanner: script, installazione
    guidata, e l'indirizzo di questo sito gia' scritto dentro. Nessuna
    password: il file si scarica e puo' girare."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for sorgente, nome in FILE_PACCHETTO:
            dati = (SCRIPTS / sorgente).read_text(encoding="utf-8")
            if not nome.endswith(".py"):
                dati = _a_capo_windows(dati)
            z.writestr(f"NerdNostalgia-Scanner/{nome}", dati)
        z.writestr(
            "NerdNostalgia-Scanner/predefiniti.ini",
            _a_capo_windows(
                "; Scritto dal sito quando hai scaricato il pacchetto.\n"
                "[scanner]\n"
                f"api = {storage.BASE_URL}\n"
                "auto_conferma = si\n"
                "valuta_subito = si\n"
            ),
        )
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="NerdNostalgia-Scanner-Windows.zip"'},
    )
