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

La lettura del codice si puo' lanciare anche su tutti i pezzi da completare
insieme (leggi-tutti): gira in sottofondo, e ogni lettura resta
sull'articolo e finisce nella proposta, da confermare uno per uno.

Admin-only. NB: NIENTE `from __future__ import annotations` (vedi api/orders.py).
"""
import io
import logging
import threading
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional, Union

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
from utils.session import SessionLocal, get_db

LOGGER = logging.getLogger("videogiochi_api")

router = APIRouter(prefix="/api/videogiochi", tags=["videogiochi"])

MAX_FOTO = 8
CHIAVE_PREZZI = "videogioco_prezzi"
# Le inserzioni eBay ancora in vendita dello stesso gioco (vg.attivi_ebay).
CHIAVE_ATTIVI = "videogioco_ebay_attivi"
# L'ultima lettura del codice dalle foto: {codici, avviso, letta_il}.
CHIAVE_LETTURA = "videogioco_lettura"
TITOLO_BOZZA = "Videogioco da catalogare"

Tipo = Literal["gioco", "console", "accessorio", "lotto"]


# ── Modelli ───────────────────────────────────────────────────────

class GiocoLotto(BaseModel):
    nome: str = Field("", max_length=200)
    # Il codice stampato sul disco o sulla cartuccia di questo gioco.
    codice: Optional[str] = Field(None, max_length=40)


class Scheda(BaseModel):
    nome: Optional[str] = None
    piattaforma: Optional[str] = None
    regione: Optional[str] = None
    completezza: Optional[str] = None
    codice: Optional[str] = None
    # Lotto: i giochi che contiene, ognuno col suo codice.
    giochi: Optional[List[GiocoLotto]] = None
    # Le note sul pezzo ("Manca la vite"): in fondo alle descrizioni.
    note: Optional[List[str]] = None


class Venduti(BaseModel):
    fonte: str
    media: float
    mediana: float
    quante: int
    vendite: List[Dict[str, Any]]
    query: Optional[str] = None
    aggiornato: Optional[str] = None
    # Lotto: la mediana di ogni gioco ({gioco, mediana, quante}); media e
    # mediana qui sopra sono la somma.
    per_gioco: Optional[List[Dict[str, Any]]] = None


class Lettura(BaseModel):
    codici: List[Dict[str, Optional[str]]] = []
    avviso: Optional[str] = None
    letta_il: Optional[str] = None


class VoceCatalogo(BaseModel):
    """Il gioco di un codice, dal catalogo (utils/videogiochi.cerca_nel_catalogo)."""
    nome: str
    titolo: str
    regione: Optional[str] = None
    lingue: Optional[str] = None
    piattaforma: Optional[str] = None


class Pezzo(BaseModel):
    id: int
    title: str
    description: Optional[str]
    price: float
    status: str
    images: List[str]
    tipo: Tipo
    # Il tipo che suggerisce il titolo ("Tre giochi ..." → lotto), finche'
    # la scheda non c'e'.
    tipo_proposto: Optional[Tipo] = None
    scheda: Scheda
    # La scheda c'e' (nome e piattaforma confermati).
    completa: bool
    # Cosa dicono titolo e descrizione: per riempire il form la prima volta.
    proposta: Scheda
    venduti: Optional[Venduti] = None
    # L'ultima lettura del codice dalle foto (anche quella in blocco).
    lettura: Optional[Lettura] = None
    ebay_url: Optional[str] = None
    # Venduti degli ultimi 90 giorni su Terapeak (Seller Hub), gia' cercati.
    terapeak_url: Optional[str] = None
    # Inserzioni eBay ancora in vendita: {count, min, mediana, max, url, aggiornato}.
    attivi: Optional[dict] = None
    # Il lotto d'acquisto da cui viene (codice, es. "L0002").
    lotto: Optional[str] = None
    # Il gioco del codice (della scheda, o letto/trovato), dal catalogo.
    catalogo: Optional[VoceCatalogo] = None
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
    # Lotto: i giochi che contiene (obbligatori col tipo lotto); anche solo
    # i nomi, come stringhe.
    giochi: Optional[List[Union[GiocoLotto, str]]] = Field(None, max_length=30)
    # Le note sul pezzo, una per riga (None = quelle di prima, o dalla
    # descrizione vecchia). Vanno in fondo alla descrizione del sito (e quindi
    # di eBay) e di Vinted.
    note: Optional[str] = Field(None, max_length=2000)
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
    """Videogiochi e sottocategorie, tranne Accessori: controller, cavi e
    caricatori non hanno una scheda da gioco, e qui non ci vanno."""
    helper = CategoryHelper(db)
    ids = helper.get_descendant_ids(_radice(db).id)
    accessori = db.query(Category).filter(Category.slug == "accessori").first()
    if accessori:
        fuori = set(helper.get_descendant_ids(accessori.id))
        ids = [i for i in ids if i not in fuori]
    return ids


def _categoria_per_tipo(db: Session, tipo: str) -> Optional[int]:
    for slug in (vg.TIPI[tipo], "videogiochi"):
        cat = db.query(Category).filter(Category.slug == slug).first()
        if cat:
            return cat.id
    return None


def _scheda(article: Article) -> Scheda:
    return Scheda(nome=article.game_title, piattaforma=article.game_platform, regione=article.game_region,
                  completezza=article.game_completeness, codice=article.game_code,
                  giochi=[GiocoLotto(**g) for g in vg.giochi_lotto(article)] or None,
                  note=vg.note_articolo(article) or None)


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
                                        article.game_completeness, vg.tipo_articolo(article),
                                        vg.giochi_lotto(article))
    dal_testo = {} if article.title == TITOLO_BOZZA else vg.proposta_dal_testo(article.title, article.description)
    tipo_proposto = dal_testo.pop("tipo", None)
    proposta = Scheda(**dal_testo)
    if article.title != TITOLO_BOZZA:
        proposta.note = vg.note_dalla_descrizione(article.description, article.title) or None
    lettura = (article.article_metadata or {}).get(CHIAVE_LETTURA)
    pezzo = Pezzo(
        id=article.id, title=article.title, description=article.description,
        price=float(article.price or 0), status=article.status.value, images=list(article.images or []),
        tipo=vg.tipo_articolo(article), tipo_proposto=None if completa else tipo_proposto,
        scheda=scheda, completa=completa, proposta=proposta,
        venduti=_venduti(article), lettura=Lettura(**lettura) if lettura else None,
        ebay_url=vg.ebay_sold_url(query) if query else None, lotto=article.lotto,
        terapeak_url=vg.terapeak_url(query) if query else None,
        attivi=(article.article_metadata or {}).get(CHIAVE_ATTIVI),
        vinted_url=article.vinted_url, vinted_title=titolo_vinted,
    )
    if lettura:
        _proposta_con_codici(pezzo, lettura)
    _proposta_dal_catalogo(pezzo, bozza=article.title == TITOLO_BOZZA)
    return pezzo


def _proposta_dal_catalogo(pezzo: Pezzo, bozza: bool) -> None:
    """Col codice (della scheda o della proposta) il catalogo dice il gioco:
    piattaforma e regione completano la proposta dove manca, e il nome la
    riempie se non ce n'e' uno (un pezzo nuovo da foto). Il nome di un
    annuncio Vinted resta: quello del catalogo e' in inglese, e lo si sceglie
    a mano (pezzo.catalogo)."""
    codice = pezzo.scheda.codice or pezzo.proposta.codice
    if not codice or vg.e_un_ean(codice):
        return
    trovato = vg.cerca_nel_catalogo(codice)
    if not trovato:
        return
    pezzo.catalogo = VoceCatalogo(**trovato)
    p = pezzo.proposta
    p.piattaforma = p.piattaforma or trovato["piattaforma"]
    p.regione = p.regione or trovato["regione"]
    if bozza or not p.nome:
        p.nome = p.nome or trovato["nome"]


def _salva_lettura(db: Session, article: Article, letture: Dict[str, Any]) -> None:
    metadati = dict(article.article_metadata or {})
    metadati[CHIAVE_LETTURA] = {"codici": letture.get("codici") or [], "avviso": letture.get("avviso"),
                                "letta_il": vg.adesso_iso()}
    article.article_metadata = metadati
    db.commit()
    db.refresh(article)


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
    senza_codice: bool = Query(False, description="Solo i pezzi con la scheda ma senza codice (lotti esclusi)"),
    lotto: Optional[str] = Query(None, max_length=20, description="Solo i pezzi di questo lotto d'acquisto"),
    includi_venduti: bool = Query(False),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """I pezzi della categoria Videogiochi (e sottocategorie), i piu'
    recenti prima. Le bozze nate qui ci sono sempre."""
    q = db.query(Article).filter(Article.category_id.in_(_id_categorie(db)))
    if lotto:
        q = q.filter(Article.lotto == lotto)
    if not includi_venduti:
        q = q.filter(Article.status.notin_([ArticleStatus.SOLD, ArticleStatus.ARCHIVED]))
    if da_completare:
        q = q.filter((Article.game_title.is_(None)) | (Article.game_platform.is_(None)))
    if senza_codice:
        q = q.filter(Article.game_title.isnot(None), Article.game_platform.isnot(None), Article.game_code.is_(None))
    pezzi = [_to_pezzo(a) for a in q.order_by(Article.id.desc()).all()]
    return [p for p in pezzi if not senza_codice or p.tipo != "lotto"]


class LottoAcquisto(BaseModel):
    codice: str
    titolo: Optional[str] = None
    pezzi: int


@router.get("/lotti", response_model=List[LottoAcquisto])
def lotti(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """I lotti d'acquisto che hanno videogiochi (non venduti), per il filtro."""
    from sqlalchemy import func
    from models.db import Lot

    conta = (db.query(Article.lotto, func.count(Article.id))
             .filter(Article.category_id.in_(_id_categorie(db)), Article.lotto.isnot(None),
                     Article.status.notin_([ArticleStatus.SOLD, ArticleStatus.ARCHIVED]))
             .group_by(Article.lotto).all())
    titoli = {l.code: l.title for l in db.query(Lot).filter(Lot.code.in_([c for c, _ in conta])).all()}
    return [LottoAcquisto(codice=c, titolo=titoli.get(c), pezzi=n) for c, n in sorted(conta)]


@router.get("/catalogo", response_model=VoceCatalogo)
def catalogo(codice: str = Query(..., min_length=2, max_length=40), _admin: User = Depends(require_admin)):
    """Il gioco di un codice stampato (per "🔎 Dal codice" nella scheda)."""
    trovato = vg.cerca_nel_catalogo(codice)
    if not trovato:
        raise HTTPException(404, f"{codice}: non e' nel catalogo")
    return VoceCatalogo(**trovato)


@router.get("/articoli/{article_id}", response_model=Pezzo)
def pezzo(article_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    return _to_pezzo(_pezzo_or_404(db, article_id))


@router.post("/articoli/{article_id}/leggi-codice", response_model=PezzoConLetture)
def leggi_codice(
    article_id: int,
    tutti: bool = Query(False, description="Lotto: tutti i codici delle foto, non solo il primo"),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """OCR delle foto dell'articolo: il codice stampato e quello che ne
    viene (piattaforma, regione). Qualche secondo a foto; per un lotto
    (`tutti`, o se l'articolo e' gia' un lotto) fino al tetto dei 45."""
    article = _pezzo_or_404(db, article_id)
    tutti = tutti or vg.tipo_articolo(article) == "lotto"
    piattaforma = article.game_platform or vg.piattaforma_dal_testo(article.title)
    letture = vg.leggi_codici(_leggi_foto(article), tutti=tutti, piattaforma=piattaforma)
    _salva_lettura(db, article, letture)
    risposta = _to_pezzo(article)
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
    _salva_lettura(db, article, letture)
    risposta = _to_pezzo(article)
    return PezzoConLetture(pezzo=risposta, letture=Letture(**letture))


def _applica_scheda(db: Session, article: Article, payload: SchedaRequest) -> bool:
    """La scheda sull'articolo: campi, categoria, titolo e descrizione
    rigenerati (con le note di prima, vedi vg.note_dalla_descrizione),
    prezzo, pubblicazione. Non fa commit. Ritorna se e' appena stato
    pubblicato. HTTPException se la scheda non va."""
    if article.status == ArticleStatus.SOLD and payload.pubblica:
        raise HTTPException(409, "L'articolo risulta gia' venduto")
    nome = payload.nome.strip()
    codice = (payload.codice or "").strip().upper() or None
    piattaforma = (payload.piattaforma or "").strip() or None
    giochi = []
    for g in (payload.giochi or []) if payload.tipo == "lotto" else []:
        voce = GiocoLotto(nome=g) if isinstance(g, str) else g
        nome_gioco = voce.nome.strip()[:200]
        codice_gioco = (voce.codice or "").strip().upper() or None
        if not nome_gioco and codice_gioco:
            raise HTTPException(400, f"Manca il nome del gioco col codice {codice_gioco}")
        if nome_gioco:
            giochi.append({"nome": nome_gioco, "codice": codice_gioco})
    if payload.tipo == "lotto" and not giochi:
        raise HTTPException(400, "Un lotto ha bisogno dell'elenco dei giochi")

    bozza = article.title == TITOLO_BOZZA
    aggiorna_descrizione = payload.aggiorna_descrizione
    if aggiorna_descrizione is None:
        aggiorna_descrizione = bozza or not article.description
    metadati = dict(article.article_metadata or {})
    if giochi:
        metadati[vg.CHIAVE_LOTTO] = giochi
    else:
        metadati.pop(vg.CHIAVE_LOTTO, None)
    note = vg.note_articolo(article)
    if payload.note is not None:
        # Scritte a mano: valgono loro. Se cambiano, la descrizione si
        # rigenera (se no non comparirebbero).
        scritte = [r.strip().lstrip("-• ").strip() for r in payload.note.splitlines()]
        scritte = [r for r in scritte if r]
        if scritte != note:
            aggiorna_descrizione = True
        note = scritte
        metadati[vg.CHIAVE_NOTE] = note
    elif aggiorna_descrizione and not bozza:
        # Prima di toccare il titolo: serve a riconoscerlo ripetuto.
        note = vg.note_dalla_descrizione(article.description, article.title)
        metadati[vg.CHIAVE_NOTE] = note
    article.article_metadata = metadati
    article.game_title = nome
    article.game_platform = piattaforma
    article.game_region = payload.regione
    article.game_completeness = payload.completezza
    article.game_code = codice
    article.category_id = _categoria_per_tipo(db, payload.tipo)

    if payload.aggiorna_titolo or bozza:
        article.title = vg.site_title(nome, piattaforma, payload.regione, payload.completezza, payload.tipo, giochi)
        article.titolo_a_mano = False
    if aggiorna_descrizione:
        article.description = vg.site_description(nome, piattaforma, payload.regione, payload.completezza,
                                                  codice, payload.tipo, giochi, note=note)
    if payload.prezzo is not None:
        article.price = payload.prezzo

    if payload.pubblica and article.status != ArticleStatus.PUBLISHED:
        if not article.price or article.price <= 0:
            raise HTTPException(400, "Manca il prezzo per pubblicare")
        if not article.images:
            raise HTTPException(400, "Mancano le foto per pubblicare")
        article.mark_as_published()
        return True
    return False


def _avvisa_nuovo(db: Session, article: Article) -> None:
    """Come una pubblicazione normale: avvisi a chi segue la categoria."""
    try:
        from utils.category_alerts import notify_new_article
        notify_new_article(db, article)
    except Exception as exc:  # noqa: BLE001
        LOGGER.info("Avvisi categoria non inviati per articolo %s: %s", article.id, exc)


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
    appena_pubblicato = _applica_scheda(db, article, payload)
    db.commit()
    db.refresh(article)
    if appena_pubblicato:
        _avvisa_nuovo(db, article)
    return _to_pezzo(article)


class Saltato(BaseModel):
    id: int
    title: str
    motivo: str


class EsitoSalvataggio(BaseModel):
    salvati: int
    saltati: List[Saltato]


@router.post("/salva-proposte", response_model=EsitoSalvataggio)
def salva_proposte(
    lotto: Optional[str] = Query(None, max_length=20, description="Solo i pezzi di questo lotto d'acquisto"),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Salva in un colpo la proposta di tutti i pezzi da completare che ne
    hanno una pronta: nome, piattaforma e il codice letto dalle foto (senza
    codice nome e piattaforma vengono solo dal titolo, e nessuno li ha
    guardati: quelli si salvano a mano). Titolo e descrizione rigenerati con
    le note, categoria dal tipo. Non pubblica e non tocca i prezzi. I lotti
    no: i nomi dei giochi li scrive una persona."""
    q = (db.query(Article)
         .filter(Article.category_id.in_(_id_categorie(db)),
                 Article.status.notin_([ArticleStatus.SOLD, ArticleStatus.ARCHIVED]),
                 (Article.game_title.is_(None)) | (Article.game_platform.is_(None)))
         .order_by(Article.id.desc()))
    if lotto:
        q = q.filter(Article.lotto == lotto)
    salvati, saltati = 0, []
    for article in q.all():
        pezzo = _to_pezzo(article)
        p = pezzo.proposta
        tipo = pezzo.tipo_proposto or pezzo.tipo
        motivo = None
        if tipo == "lotto":
            motivo = "lotto: i nomi dei giochi vanno scritti a mano"
        elif not p.nome:
            motivo = "manca il nome del gioco"
        elif not p.piattaforma:
            motivo = "manca la piattaforma"
        elif not p.codice:
            motivo = "manca il codice"
        if motivo:
            saltati.append(Saltato(id=article.id, title=article.title, motivo=motivo))
            continue
        try:
            _applica_scheda(db, article, SchedaRequest(
                tipo=tipo, nome=p.nome, piattaforma=p.piattaforma, regione=p.regione,
                completezza=p.completezza, codice=p.codice, aggiorna_titolo=True, aggiorna_descrizione=True))
            db.commit()
            salvati += 1
        except HTTPException as exc:
            db.rollback()
            saltati.append(Saltato(id=article.id, title=article.title, motivo=str(exc.detail)))
        except Exception as exc:  # noqa: BLE001 — un pezzo non ferma gli altri
            db.rollback()
            LOGGER.exception("Proposta dell'articolo %s non salvata", article.id)
            saltati.append(Saltato(id=article.id, title=article.title, motivo=str(exc)))
    return EsitoSalvataggio(salvati=salvati, saltati=saltati)


@router.post("/articoli/{article_id}/prezzi", response_model=Pezzo)
def prezzi(
    article_id: int,
    payload: PrezziRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """I venduti eBay del gioco (stessa piattaforma, regione e confezione):
    via API, o incollati a mano se l'API non c'e'. Un lotto: gioco per gioco,
    e il riferimento e' la somma (vg.venduti_lotto). Restano sull'articolo
    fino alla prossima ricerca. Con la ricerca via API si salvano anche le
    inserzioni ancora in vendita (non per i lotti): eBay i venduti altrui
    non li concede (Marketplace Insights), quelle invece si'."""
    article = _pezzo_or_404(db, article_id)
    nome = article.game_title
    if not nome:
        raise HTTPException(400, "Prima la scheda: serve almeno il nome del gioco")
    giochi = vg.giochi_lotto(article)
    query = (", ".join(g["nome"] for g in giochi) if giochi
             else vg.ebay_query(nome, article.game_platform, article.game_region))
    if payload.manuale and payload.manuale.strip():
        riepilogo = vg.riepilogo_manuale(cp.parse_manual_prices(payload.manuale))
        fonte = "manuale"
        if not riepilogo:
            raise HTTPException(400, "Nessun prezzo riconosciuto nel testo")
    else:
        if not eb.has_app_credentials():
            raise HTTPException(503, "eBay non configurato: incolla i venduti a mano")
        attivi, errore_attivi = None, None
        if not giochi:
            try:
                attivi = vg.attivi_ebay(nome, article.game_platform, article.game_region,
                                        article.game_completeness)
            except eb.EbayError as exc:
                errore_attivi = exc
        try:
            if giochi:
                riepilogo = vg.venduti_lotto(giochi, article.game_platform, article.game_region,
                                             article.game_completeness)
            else:
                riepilogo = vg.venduti_ebay(nome, article.game_platform, article.game_region,
                                            article.game_completeness)
        except eb.EbayError as exc:
            # I venduti non arrivano (Marketplace Insights negata): se ci sono
            # le inserzioni attive si salvano quelle e i venduti restano com'erano.
            if giochi or errore_attivi is not None:
                raise HTTPException(502, str(errore_attivi or exc)) from exc
            metadati = dict(article.article_metadata or {})
            metadati[CHIAVE_ATTIVI] = attivi
            article.article_metadata = metadati
            db.commit()
            db.refresh(article)
            return _to_pezzo(article)
        fonte = "api"
        if not giochi:
            metadati = dict(article.article_metadata or {})
            metadati[CHIAVE_ATTIVI] = attivi
            article.article_metadata = metadati
    metadati = dict(article.article_metadata or {})
    if riepilogo:
        metadati[CHIAVE_PREZZI] = {
            "fonte": fonte, "media": riepilogo["avg"], "mediana": riepilogo["median"],
            "quante": riepilogo["count"], "vendite": riepilogo["sales"], "query": query,
            "aggiornato": vg.adesso_iso(), "per_gioco": riepilogo.get("per_gioco"),
        }
    else:
        metadati.pop(CHIAVE_PREZZI, None)
    article.article_metadata = metadati
    db.commit()
    db.refresh(article)
    return _to_pezzo(article)


# ── Lettura del codice in blocco ──────────────────────────────────
#
# Tutti i pezzi da completare, uno dopo l'altro, in un thread: ognuno costa
# da qualche secondo a 45 (il tetto di leggi_codici), troppo per una
# richiesta sola. La lettura resta su ogni articolo (CHIAVE_LETTURA) appena
# fatta: un riavvio a meta' perde solo il pezzo in corso, e si riparte dai
# non letti. Meta' dei core: il sito intanto deve rispondere.

class StatoBlocco(BaseModel):
    in_corso: bool = False
    totale: int = 0
    fatti: int = 0
    con_codice: int = 0
    attuale: Optional[str] = None
    fermato: bool = False
    errore: Optional[str] = None


# In sottofondo nessuno aspetta, e con meta' dei core ogni pezzo costa il
# doppio: il tetto e' piu' alto di quello della lettura dal pulsante.
SECONDI_BLOCCO = 90

_STATO = StatoBlocco()
_LOCK = threading.Lock()
_FERMA = threading.Event()
# Sostituibile nei test (sessione sullo stesso DB del test).
_nuova_sessione = SessionLocal


Quali = Literal["nuovi", "senza_codice", "tutti"]


def _senza_codice(article: Article) -> bool:
    """Nessun codice: ne' nella scheda ne' nell'ultima lettura (per un lotto,
    nessuno dei suoi giochi)."""
    giochi = vg.giochi_lotto(article)
    if giochi:
        if any(g["codice"] for g in giochi):
            return False
    elif article.game_code:
        return False
    lettura = (article.article_metadata or {}).get(CHIAVE_LETTURA) or {}
    return not lettura.get("codici")


def _da_leggere(db: Session, quali: str, lotto: Optional[str] = None) -> List[int]:
    """I pezzi da leggere, coi loro foto:
    - nuovi: da completare e mai letti;
    - senza_codice: letti senza trovare codici, e le schede salvate senza
      codice (dopo un miglioramento della lettura, per non rifare tutto);
    - tutti: tutti i pezzi da completare."""
    q = (db.query(Article)
         .filter(Article.category_id.in_(_id_categorie(db)),
                 Article.status.notin_([ArticleStatus.SOLD, ArticleStatus.ARCHIVED]))
         .order_by(Article.id.desc()))
    if quali != "senza_codice":
        q = q.filter((Article.game_title.is_(None)) | (Article.game_platform.is_(None)))
    if lotto:
        q = q.filter(Article.lotto == lotto)
    ids = []
    for a in q.all():
        if not a.images:
            continue
        letto = bool((a.article_metadata or {}).get(CHIAVE_LETTURA))
        con_scheda = bool(a.game_title and a.game_platform)
        if (quali == "tutti" or (quali == "nuovi" and not letto)
                or (quali == "senza_codice" and (letto or con_scheda) and _senza_codice(a))):
            ids.append(a.id)
    return ids


def _leggi_in_blocco(ids: List[int]) -> None:
    paralleli = max(1, vg.OCR_PARALLELI // 2)
    try:
        for article_id in ids:
            if _FERMA.is_set():
                _STATO.fermato = True
                break
            db = _nuova_sessione()
            try:
                article = db.query(Article).filter(Article.id == article_id).first()
                if article is None:
                    continue
                _STATO.attuale = article.title
                # Un lotto ("Tre giochi ..."): tutti i codici, uno per disco.
                letture = vg.leggi_codici(_leggi_foto(article), paralleli=paralleli,
                                          tutti=vg.e_un_lotto(article.title),
                                          piattaforma=article.game_platform or vg.piattaforma_dal_testo(article.title),
                                          secondi=SECONDI_BLOCCO)
                _salva_lettura(db, article, letture)
                if letture.get("codici"):
                    _STATO.con_codice += 1
            except Exception:  # noqa: BLE001 — un pezzo rotto non ferma gli altri
                db.rollback()
                LOGGER.exception("Lettura del codice dell'articolo %s fallita", article_id)
            finally:
                db.close()
                _STATO.fatti += 1
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Lettura in blocco interrotta")
        _STATO.errore = str(exc)
    finally:
        _STATO.in_corso = False
        _STATO.attuale = None


@router.get("/leggi-tutti", response_model=StatoBlocco)
def stato_lettura_in_blocco(_admin: User = Depends(require_admin)):
    return _STATO


@router.post("/leggi-tutti", response_model=StatoBlocco, status_code=202)
def lettura_in_blocco(
    quali: Quali = Query("nuovi", description="nuovi / senza_codice / tutti (vedi _da_leggere)"),
    rileggi: bool = Query(False, description="Vecchio nome di quali=tutti"),
    lotto: Optional[str] = Query(None, max_length=20, description="Solo i pezzi di questo lotto d'acquisto"),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Legge il codice dalle foto dei pezzi scelti con `quali`. Torna
    subito: lo stato si segue con GET. Le schede gia' salvate non cambiano:
    il codice letto si conferma salvando la scheda."""
    global _STATO
    with _LOCK:
        if _STATO.in_corso:
            raise HTTPException(409, "Una lettura in blocco e' gia' in corso")
        ids = _da_leggere(db, "tutti" if rileggi else quali, lotto)
        _FERMA.clear()
        _STATO = StatoBlocco(in_corso=bool(ids), totale=len(ids))
        if ids:
            threading.Thread(target=_leggi_in_blocco, args=(ids,), daemon=True,
                             name="videogiochi-leggi-tutti").start()
    return _STATO


@router.delete("/leggi-tutti", response_model=StatoBlocco)
def ferma_lettura_in_blocco(_admin: User = Depends(require_admin)):
    """Si ferma dopo il pezzo in corso."""
    _FERMA.set()
    return _STATO
