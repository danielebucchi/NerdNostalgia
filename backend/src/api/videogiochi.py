"""
Carico videogiochi: lo scanner delle carte, per i giochi (utils/videogiochi).

Il giro:
1. un pezzo nuovo si carica con le sue foto (nasce come bozza), oppure si
   parte da un articolo gia' a catalogo (quelli arrivati dal sync Vinted);
2. dal codice stampato letto nelle foto (Tesseract) e dal titolo si propone
   la scheda: nome, piattaforma, regione, confezione, codice;
3. una persona conferma o corregge → titolo e descrizione del sito si
   rigenerano dalla scheda, la categoria segue il tipo di pezzo;
4. il prezzo si cerca fra i venduti eBay (o si incollano a mano), e si
   pubblica.

Admin-only. NB: NIENTE `from __future__ import annotations` (vedi api/orders.py).
"""
import io
import logging
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from helpers.auth import require_admin
from helpers.category import CategoryHelper
from models.db import Article, ArticleCondition, ArticleStatus, Category, User
from utils import card_pricing as cp
from utils import ebay_client as eb
from utils import storage
from utils import videogiochi as vg
from utils.session import get_db

LOGGER = logging.getLogger("videogiochi_api")

router = APIRouter(prefix="/api/videogiochi", tags=["videogiochi"])

MAX_FOTO = 8
CHIAVE_PREZZI = "videogioco_prezzi"
TITOLO_BOZZA = "Videogioco da catalogare"

Tipo = Literal["gioco", "console", "accessorio"]


# ── Modelli ───────────────────────────────────────────────────────

class Scheda(BaseModel):
    nome: Optional[str] = None
    piattaforma: Optional[str] = None
    regione: Optional[str] = None
    completezza: Optional[str] = None
    codice: Optional[str] = None


class Venduti(BaseModel):
    fonte: str
    media: float
    mediana: float
    quante: int
    vendite: List[Dict[str, Any]]
    query: Optional[str] = None
    aggiornato: Optional[str] = None


class Pezzo(BaseModel):
    id: int
    title: str
    description: Optional[str]
    price: float
    status: str
    images: List[str]
    tipo: Tipo
    scheda: Scheda
    # La scheda c'e' (nome e piattaforma confermati).
    completa: bool
    # Cosa dicono titolo e descrizione: per riempire il form la prima volta.
    proposta: Scheda
    venduti: Optional[Venduti] = None
    ebay_url: Optional[str] = None
    vinted_url: Optional[str] = None
    vinted_title: Optional[str] = None


class Opzioni(BaseModel):
    piattaforme: List[str]
    regioni: List[str]
    completezze: List[str]
    tipi: List[str]


class Letture(BaseModel):
    codici: List[Dict[str, Optional[str]]]
    testo: str = ""
    avviso: Optional[str] = None


class PezzoConLetture(BaseModel):
    pezzo: Pezzo
    letture: Letture


class SchedaRequest(BaseModel):
    tipo: Tipo = "gioco"
    nome: str = Field(..., min_length=1, max_length=200)
    piattaforma: Optional[str] = Field(None, max_length=40)
    regione: Optional[Literal["PAL", "USA", "JPN"]] = None
    completezza: Optional[Literal["sciolto", "completo", "senza-manuale", "sigillato"]] = None
    codice: Optional[str] = Field(None, max_length=40)
    aggiorna_titolo: bool = True
    # None = si rigenera solo se e' vuota o e' una bozza di qui: la
    # descrizione degli annunci Vinted e' scritta a mano e si tiene.
    aggiorna_descrizione: Optional[bool] = None
    prezzo: Optional[Decimal] = Field(None, gt=0, le=100000)
    pubblica: bool = False


class PrezziRequest(BaseModel):
    # Prezzi incollati dalla ricerca dei venduti nel browser ("12,50 9 15").
    manuale: Optional[str] = None


# ── Utilita' ──────────────────────────────────────────────────────

def _radice(db: Session) -> Category:
    cat = db.query(Category).filter(Category.slug == "videogiochi").first()
    if not cat:
        raise HTTPException(500, "Manca la categoria Videogiochi")
    return cat


def _id_categorie(db: Session) -> List[int]:
    return CategoryHelper(db).get_descendant_ids(_radice(db).id)


def _categoria_per_tipo(db: Session, tipo: str) -> Optional[int]:
    for slug in (vg.TIPI[tipo], "videogiochi"):
        cat = db.query(Category).filter(Category.slug == slug).first()
        if cat:
            return cat.id
    return None


def _scheda(article: Article) -> Scheda:
    return Scheda(nome=article.game_title, piattaforma=article.game_platform, regione=article.game_region,
                  completezza=article.game_completeness, codice=article.game_code)


def _venduti(article: Article) -> Optional[Venduti]:
    dati = (article.article_metadata or {}).get(CHIAVE_PREZZI)
    if not dati:
        return None
    return Venduti(**dati)


def _to_pezzo(article: Article) -> Pezzo:
    scheda = _scheda(article)
    completa = bool(article.game_title and article.game_platform)
    nome = article.game_title or vg.nome_dal_titolo(article.title)
    query = vg.ebay_query(nome, article.game_platform, article.game_region) if nome else None
    titolo_vinted = None
    if completa:
        titolo_vinted = vg.vinted_title(article.game_title, article.game_platform, article.game_region,
                                        article.game_completeness, vg.tipo_articolo(article))
    proposta = Scheda() if article.title == TITOLO_BOZZA else Scheda(
        **vg.proposta_dal_testo(article.title, article.description))
    return Pezzo(
        id=article.id, title=article.title, description=article.description,
        price=float(article.price or 0), status=article.status.value, images=list(article.images or []),
        tipo=vg.tipo_articolo(article), scheda=scheda, completa=completa, proposta=proposta,
        venduti=_venduti(article), ebay_url=vg.ebay_sold_url(query) if query else None,
        vinted_url=article.vinted_url, vinted_title=titolo_vinted,
    )


def _pezzo_or_404(db: Session, article_id: int) -> Article:
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(404, f"Articolo {article_id} non trovato")
    return article


def _leggi_foto(article: Article) -> List[bytes]:
    dati = []
    for url in (article.images or [])[:MAX_FOTO]:
        path = storage.path_from_internal_url(url)
        if path and path.exists():
            dati.append(path.read_bytes())
    return dati


def _proposta_con_codici(pezzo: Pezzo, letture: Dict[str, Any]) -> None:
    """Il codice letto nelle foto completa la proposta dove il titolo tace."""
    codici = letture.get("codici") or []
    if not codici:
        return
    primo = codici[0]
    p = pezzo.proposta
    p.codice = p.codice or primo["codice"]
    p.piattaforma = p.piattaforma or primo["piattaforma"]
    p.regione = p.regione or primo["regione"]


# ── Endpoint ──────────────────────────────────────────────────────

@router.get("/opzioni", response_model=Opzioni)
def opzioni(_admin: User = Depends(require_admin)):
    return Opzioni(piattaforme=vg.NOMI_PIATTAFORMA, regioni=list(vg.REGIONI),
                   completezze=list(vg.COMPLETEZZE), tipi=list(vg.TIPI))


@router.get("/articoli", response_model=List[Pezzo])
def articoli(
    da_completare: bool = Query(False, description="Solo i pezzi senza scheda"),
    includi_venduti: bool = Query(False),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """I pezzi della categoria Videogiochi (e sottocategorie), i piu'
    recenti prima. Le bozze nate qui ci sono sempre."""
    q = db.query(Article).filter(Article.category_id.in_(_id_categorie(db)))
    if not includi_venduti:
        q = q.filter(Article.status.notin_([ArticleStatus.SOLD, ArticleStatus.ARCHIVED]))
    if da_completare:
        q = q.filter((Article.game_title.is_(None)) | (Article.game_platform.is_(None)))
    return [_to_pezzo(a) for a in q.order_by(Article.id.desc()).all()]


@router.get("/articoli/{article_id}", response_model=Pezzo)
def pezzo(article_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    return _to_pezzo(_pezzo_or_404(db, article_id))


@router.post("/articoli/{article_id}/leggi-codice", response_model=PezzoConLetture)
def leggi_codice(article_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """OCR delle foto dell'articolo: il codice stampato e quello che ne
    viene (piattaforma, regione). Qualche secondo a foto."""
    article = _pezzo_or_404(db, article_id)
    letture = vg.leggi_codici(_leggi_foto(article))
    risposta = _to_pezzo(article)
    _proposta_con_codici(risposta, letture)
    return PezzoConLetture(pezzo=risposta, letture=Letture(**letture))


@router.post("/nuovo", response_model=PezzoConLetture, status_code=201)
def nuovo(
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Un pezzo nuovo dalle sue foto: nasce come bozza (fuori dal sito) nella
    categoria Giochi, e le foto passano dall'OCR per il codice."""
    if not files:
        raise HTTPException(400, "Serve almeno una foto")
    if len(files) > MAX_FOTO:
        raise HTTPException(400, f"Al massimo {MAX_FOTO} foto")
    article = Article(user_id=_admin.id, title=TITOLO_BOZZA, price=Decimal("0"),
                      status=ArticleStatus.DRAFT, condition=ArticleCondition.USED, quantity=1,
                      category_id=_categoria_per_tipo(db, "gioco"), images=[])
    db.add(article)
    db.flush()  # serve l'id per la cartella delle foto
    grezze, urls = [], []
    try:
        for f in files:
            raw = f.file.read()
            url, _path = storage.save_article_image(article.id, io.BytesIO(raw), f.content_type or "")
            grezze.append(raw)
            urls.append(url)
    except storage.UploadValidationError as exc:
        db.rollback()
        storage.delete_article_dir(article.id)
        raise HTTPException(400, str(exc)) from exc
    article.images = urls
    db.commit()
    db.refresh(article)
    letture = vg.leggi_codici(grezze)
    risposta = _to_pezzo(article)
    _proposta_con_codici(risposta, letture)
    return PezzoConLetture(pezzo=risposta, letture=Letture(**letture))


@router.put("/articoli/{article_id}/scheda", response_model=Pezzo)
def salva_scheda(
    article_id: int,
    payload: SchedaRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Salva la scheda e ne rigenera titolo e descrizione del sito; la
    categoria segue il tipo di pezzo. Con `pubblica` va anche in vetrina."""
    article = _pezzo_or_404(db, article_id)
    if article.status == ArticleStatus.SOLD and payload.pubblica:
        raise HTTPException(409, "L'articolo risulta gia' venduto")
    nome = payload.nome.strip()
    codice = (payload.codice or "").strip().upper() or None
    piattaforma = (payload.piattaforma or "").strip() or None
    article.game_title = nome
    article.game_platform = piattaforma
    article.game_region = payload.regione
    article.game_completeness = payload.completezza
    article.game_code = codice
    article.category_id = _categoria_per_tipo(db, payload.tipo)

    bozza = article.title == TITOLO_BOZZA
    if payload.aggiorna_titolo or bozza:
        article.title = vg.site_title(nome, piattaforma, payload.regione, payload.completezza, payload.tipo)
        article.titolo_a_mano = False
    aggiorna_descrizione = payload.aggiorna_descrizione
    if aggiorna_descrizione is None:
        aggiorna_descrizione = bozza or not article.description
    if aggiorna_descrizione:
        article.description = vg.site_description(nome, piattaforma, payload.regione, payload.completezza,
                                                  codice, payload.tipo)
    if payload.prezzo is not None:
        article.price = payload.prezzo

    appena_pubblicato = False
    if payload.pubblica and article.status != ArticleStatus.PUBLISHED:
        if not article.price or article.price <= 0:
            raise HTTPException(400, "Manca il prezzo per pubblicare")
        if not article.images:
            raise HTTPException(400, "Mancano le foto per pubblicare")
        article.mark_as_published()
        appena_pubblicato = True
    db.commit()
    db.refresh(article)

    if appena_pubblicato:
        # Come una pubblicazione normale: avvisi a chi segue la categoria.
        try:
            from utils.category_alerts import notify_new_article
            notify_new_article(db, article)
        except Exception as exc:  # noqa: BLE001
            LOGGER.info("Avvisi categoria non inviati per articolo %s: %s", article.id, exc)
    return _to_pezzo(article)


@router.post("/articoli/{article_id}/prezzi", response_model=Pezzo)
def prezzi(
    article_id: int,
    payload: PrezziRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """I venduti eBay del gioco (stessa piattaforma, regione e confezione):
    via API, o incollati a mano se l'API non c'e'. Restano sull'articolo
    fino alla prossima ricerca."""
    article = _pezzo_or_404(db, article_id)
    nome = article.game_title
    if not nome:
        raise HTTPException(400, "Prima la scheda: serve almeno il nome del gioco")
    query = vg.ebay_query(nome, article.game_platform, article.game_region)
    if payload.manuale and payload.manuale.strip():
        riepilogo = vg.riepilogo_manuale(cp.parse_manual_prices(payload.manuale))
        fonte = "manuale"
        if not riepilogo:
            raise HTTPException(400, "Nessun prezzo riconosciuto nel testo")
    else:
        if not eb.has_app_credentials():
            raise HTTPException(503, "eBay non configurato: incolla i venduti a mano")
        try:
            riepilogo = vg.venduti_ebay(nome, article.game_platform, article.game_region,
                                        article.game_completeness)
        except eb.EbayError as exc:
            raise HTTPException(502, str(exc)) from exc
        fonte = "api"
    metadati = dict(article.article_metadata or {})
    if riepilogo:
        metadati[CHIAVE_PREZZI] = {
            "fonte": fonte, "media": riepilogo["avg"], "mediana": riepilogo["median"],
            "quante": riepilogo["count"], "vendite": riepilogo["sales"], "query": query,
            "aggiornato": vg.adesso_iso(),
        }
    else:
        metadati.pop(CHIAVE_PREZZI, None)
    article.article_metadata = metadati
    db.commit()
    db.refresh(article)
    return _to_pezzo(article)
