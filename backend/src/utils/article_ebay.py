"""
Articoli del sito su eBay tramite Inventory API: un'inserzione per articolo
(niente varianti), con le stesse regole delle carte dello scanner.

- Prezzo: quello scritto per eBay nell'articolo se c'e' (all'euro sopra),
  se no la regola delle carte (card_listing.regola_carte) sul prezzo
  dell'articolo piu' la commissione eBay della sua categoria; mai sotto 1
  euro.
- Testi senza link, email o altri canali (eBay toglie le inserzioni che
  rimandano fuori), piu' il footer eBay delle impostazioni.
- Offerta bloccata da eBay (25098): la si sostituisce con una nuova.
- Venduto altrove o archiviato: l'inserzione eBay si ritira.

La categoria eBay la propone eBay dal titolo (Taxonomy API) e resta
nell'articolo (article_metadata["ebay_category_id"]): ripubblicando non
cambia. Gli item specifics obbligatori si riempiono con quello che si sa
(marca, modello, valori della categoria che compaiono nel titolo).

Le carte della collezione (scanner) hanno la loro pubblicazione eBay, anche
con varianti: i loro articoli non passano da qui.
"""
import html
import logging
import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from models.db import Article, ArticleCondition, ArticleStatus, PersonalCard
from models.db.articles import EbayStatus
from utils import card_listing as cl
from utils import ebay_client as eb

LOGGER = logging.getLogger("article_ebay")

MAX_TITOLO = 80

# Condizione dell'articolo → condizioni eBay (Inventory API), in ordine di
# preferenza: si usa la prima che la categoria accetta. Nei videogiochi, ad
# esempio, eBay non ha piu' "Usato" (USED_EXCELLENT) ma "Ottime condizioni".
CONDIZIONI_EBAY = {
    ArticleCondition.NEW: ("NEW", "NEW_OTHER", "LIKE_NEW"),
    ArticleCondition.USED: ("USED_EXCELLENT", "USED_VERY_GOOD", "LIKE_NEW", "USED_GOOD"),
    ArticleCondition.REFURBISHED: ("SELLER_REFURBISHED", "CERTIFIED_REFURBISHED", "USED_EXCELLENT",
                                   "USED_VERY_GOOD"),
    ArticleCondition.FOR_PARTS: ("FOR_PARTS_OR_NOT_WORKING",),
}

# Gli ID numerici delle condizioni (Metadata API) → i nomi dell'Inventory API.
ID_CONDIZIONI_EBAY = {
    1000: "NEW", 1500: "NEW_OTHER", 1750: "NEW_WITH_DEFECTS", 2000: "CERTIFIED_REFURBISHED",
    2500: "SELLER_REFURBISHED", 2750: "LIKE_NEW", 3000: "USED_EXCELLENT", 4000: "USED_VERY_GOOD",
    5000: "USED_GOOD", 6000: "USED_ACCEPTABLE", 7000: "FOR_PARTS_OR_NOT_WORKING",
}

# Item specifics obbligatori di cui non si sa niente: eBay accetta questi.
SENZA_MARCA = "Senza marca"
NON_APPLICABILE = "Non applicabile"
# Caratteristiche obbligatorie per cui eBay non accetta "Non applicabile":
# vanno scritte nell'articolo (il Set e' card_collection).
DA_COMPILARE = {"set"}


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _carta(db: Session, article: Article) -> Optional[PersonalCard]:
    return db.query(PersonalCard).filter(PersonalCard.article_id == article.id).first()


def carta_della_collezione(db: Session, article: Article) -> bool:
    return _carta(db, article) is not None


# Le carte create da carta_da_articolo hanno questa nota: sono articoli
# inseriti a mano entrati in un'inserzione con varianti, non carte dello
# scanner. Per l'articolo restano un articolo (CardTrader dalla scheda,
# vendite dell'articolo).
NOTA_DA_ARTICOLO = "Dall'articolo #"


def nata_dall_articolo(carta: Optional[PersonalCard]) -> bool:
    return carta is not None and (carta.notes or "").startswith(NOTA_DA_ARTICOLO)


def carta_scanner(db: Session, article: Article) -> Optional[PersonalCard]:
    """La carta dello scanner venduta tramite l'articolo (None se non c'e' o
    se e' nata dall'articolo per le varianti)."""
    carta = _carta(db, article)
    return None if nata_dall_articolo(carta) else carta


def ebay_price_auto(db: Session, article: Article) -> float:
    """La regola delle carte sul prezzo dell'articolo con la commissione eBay
    della sua categoria (sul lordo)."""
    base = Decimal(str(article.price or 0))
    if base <= 0:
        raise ValueError("L'articolo non ha un prezzo")
    percentuale, fisso = cl.marketplace_fee(db, "ebay", article.category_id)
    lordo = (base + fisso) / (1 - percentuale / 100)
    return max(cl.regola_carte(float(lordo), cl.EBAY_SCALINI), float(cl.EBAY_PREZZO_MINIMO))


def ebay_price(db: Session, article: Article) -> float:
    """Il prezzo scritto per eBay se c'e' (coi centesimi, mai sotto 1 euro),
    se no quello calcolato."""
    if article.ebay_price is not None and float(article.ebay_price) > 0:
        return float(max(cl._centesimi(Decimal(str(article.ebay_price))), cl.EBAY_PREZZO_MINIMO))
    return ebay_price_auto(db, article)


def ebay_sku(article: Article) -> str:
    return article.ebay_sku or f"NN-ART-{article.id}"


def _sku_nuovo(article: Article) -> str:
    """NN-ART-12 → NN-ART-12-r2 → NN-ART-12-r3: per ripartire da un'offerta
    pulita quando eBay blocca quella vecchia."""
    sku = article.ebay_sku or ""
    n = int(sku.rsplit("-r", 1)[1]) + 1 if "-r" in sku and sku.rsplit("-r", 1)[1].isdigit() else 2
    return f"NN-ART-{article.id}-r{n}"


def listing_url(article: Article) -> Optional[str]:
    if not article.ebay_listing_id:
        return None
    host = "sandbox.ebay.com" if eb.is_sandbox() else "www.ebay.it"
    return f"https://{host}/itm/{article.ebay_listing_id}"


def _quantita(article: Article) -> int:
    return (article.quantity or 1) - (article.quantity_sold or 0)


def _immagini(article: Article) -> List[str]:
    return [u for u in (article.images or []) if isinstance(u, str) and u.startswith("https://")][:12]


# I segni dei titoli e delle descrizioni del sito ("PlayStation 3 · Need for
# Speed", "Nome — Piattaforma") su eBay non si vogliono: spazio o trattino.
_SEGNI_SPECIALI = str.maketrans({"·": " ", "•": " ", "—": "-", "–": "-", "|": " "})


def senza_segni(testo: str) -> str:
    righe = [re.sub(r"[ \t]+", " ", r.translate(_SEGNI_SPECIALI)).strip() for r in (testo or "").splitlines()]
    return "\n".join(righe).strip()


def _con_scheda_gioco(article: Article) -> bool:
    """Un videogioco con la scheda (Carico videogiochi)."""
    return bool(article.game_title and article.game_platform)


def _titolo_automatico(article: Article) -> str:
    """Per un videogioco con la scheda quello di Vinted (nome e piattaforma),
    per il resto quello del sito. Senza segni speciali."""
    titolo = article.title or ""
    if _con_scheda_gioco(article):
        from utils import videogiochi as vg
        titolo = vg.vinted_title(article.game_title, article.game_platform,
                                 tipo=vg.tipo_articolo(article), giochi=vg.giochi_lotto(article))
    return senza_segni(titolo)[:MAX_TITOLO].strip()


def _titolo(article: Article) -> str:
    """Il titolo per eBay scritto nel box (metadati), se no quello automatico."""
    scritto = (article.article_metadata or {}).get("ebay_title")
    return senza_segni(scritto)[:MAX_TITOLO].strip() if scritto else _titolo_automatico(article)


def imposta_titolo(db: Session, article: Article, titolo: Optional[str]) -> None:
    """Titolo solo per eBay (max 80); vuoto, o uguale a quello automatico
    (che il box propone), = quello automatico, che segue la scheda."""
    meta = dict(article.article_metadata or {})
    titolo = (titolo or "").strip()
    if len(titolo) > MAX_TITOLO:
        raise ValueError(f"Titolo troppo lungo: eBay ne accetta {MAX_TITOLO} caratteri")
    if titolo and titolo not in ((article.title or "").strip(), _titolo_automatico(article)):
        meta["ebay_title"] = titolo
    else:
        meta.pop("ebay_title", None)
    article.article_metadata = meta
    db.commit()


# Condizione della carta letta dal titolo/descrizione, quando l'articolo non
# la dice: le sigle e le parole che si usano scrivendo gli annunci.
CONDIZIONI_NEL_TESTO = (
    (r"near\s*mint|\bnm\b", "Near Mint"),
    # EX solo come sigla nel titolo del sito, "(IT, EX)": "ex" da solo e'
    # anche nei nomi delle carte (Charizard ex).
    (r"slightly\s*played|lightly\s*played|\bsp\b|\blp\b|\bexc(ellent)?\b|[(,]\s*ex\s*[,)]", "Slightly Played"),
    (r"moderately\s*played|\bmp\b", "Moderately Played"),
    (r"heavily\s*played|\bhp\b|\bplayed\b", "Played"),
    (r"\bpoor\b|\bdamaged\b|danneggiat", "Poor"),
    (r"\bmint\b", "Mint"),
)


def condizione_dal_testo(testo: str) -> Optional[str]:
    t = (testo or "").lower()
    for schema, condizione in CONDIZIONI_NEL_TESTO:
        if re.search(schema, t):
            return condizione
    return None


def _condizione_carta(article: Article) -> str:
    """Per le carte singole eBay vuole la condizione: quella dell'articolo,
    se no quella scritta nel titolo. Mai un Near Mint inventato."""
    condizione = article.card_condition or condizione_dal_testo(f"{article.title} {article.description or ''}")
    if not condizione:
        raise ValueError("Di che condizione e' la carta? Scrivila nel titolo (es. NM, played, poor) "
                         "o sceglila nel box CardTrader")
    return condizione


def _descrizione(db: Session, article: Article) -> str:
    """Un videogioco con la scheda: la descrizione di Vinted (gia' comincia
    con nome e piattaforma). Il resto: titolo e descrizione del sito. Senza
    segni speciali."""
    if _con_scheda_gioco(article):
        from utils import videogiochi as vg
        testo = vg.vinted_description(article.game_title, article.game_platform, article.game_region,
                                      article.game_completeness, vg.tipo_articolo(article),
                                      vg.giochi_lotto(article), note=vg.note_articolo(article))
        return "<p>" + "<br>".join(html.escape(r) for r in senza_segni(testo).splitlines()) + "</p>"
    righe = [f"<p><b>{html.escape(_titolo(article))}</b></p>"]
    testo = senza_segni(cl.senza_contatti_esterni(article.description or ""))
    if testo:
        righe.append("<p>" + "<br>".join(html.escape(r) for r in testo.splitlines()) + "</p>")
    # Niente footer eBay: e' scritto per le carte dello scanner ("condizioni
    # come da scansione"), e su un fumetto o un videogioco non c'entra.
    return "".join(righe)


def _categoria_carte(db: Session) -> str:
    return cl._setting(db, "ebay_card_category_id") or cl.EBAY_CATEGORIA_CARTE


def cerca_categorie(testo: str) -> List[Dict[str, Any]]:
    """Le categorie eBay che eBay propone per un testo (per cambiarla a mano)."""
    proposte = (eb.category_suggestions(eb.default_category_tree_id(), testo) or {}).get("categorySuggestions") or []
    esito = []
    for p in proposte[:10]:
        cat = p.get("category") or {}
        sopra = [a.get("categoryName") for a in reversed(p.get("categoryTreeNodeAncestors") or [])]
        esito.append({"id": cat.get("categoryId"), "name": cat.get("categoryName"),
                      "path": " > ".join([x for x in sopra if x] + [cat.get("categoryName") or ""])})
    return esito


# La categoria la sceglie chi pubblica: quella proposta da eBay dal titolo
# sbagliava spesso, e cambiarla dopo non sempre riesce (eBay chiede altre
# caratteristiche, o non la cambia su un'inserzione viva).
CATEGORIA_SCELTA = "ebay_category_scelta"


def imposta_categoria(db: Session, article: Article, categoria_id: str, nome: Optional[str]) -> None:
    meta = dict(article.article_metadata or {})
    meta["ebay_category_id"], meta["ebay_category_name"] = str(categoria_id), nome
    meta[CATEGORIA_SCELTA] = True
    article.article_metadata = meta
    db.commit()


def categoria(db: Session, article: Article) -> Tuple[str, Optional[str]]:
    """(id, nome) della categoria eBay. La prima volta la propone eBay dal
    titolo; poi resta quella (anche cambiata a mano nei metadati)."""
    meta = dict(article.article_metadata or {})
    if meta.get("ebay_category_id"):
        return str(meta["ebay_category_id"]), meta.get("ebay_category_name")
    cid, nome = None, None
    try:
        albero = eb.default_category_tree_id()
        proposte = (eb.category_suggestions(albero, _titolo(article)) or {}).get("categorySuggestions") or []
        if proposte:
            cid = proposte[0]["category"]["categoryId"]
            nome = proposte[0]["category"].get("categoryName")
    except eb.EbayError as exc:
        LOGGER.info("Categoria eBay non proposta per l'articolo %s: %s", article.id, exc)
    if not cid:
        cid = cl._setting(db, "ebay_default_category_id")
    if not cid:
        raise ValueError("eBay non propone una categoria per questo titolo e manca la categoria "
                         "predefinita (Impostazioni → eBay)")
    meta["ebay_category_id"], meta["ebay_category_name"] = str(cid), nome
    article.article_metadata = meta  # nuovo dict: SQLAlchemy vede il cambio del JSON
    db.commit()
    return str(cid), nome


def _aspetti(article: Article, categoria_id: str) -> Dict[str, List[str]]:
    """Item specifics: quelli che si sanno, e gli obbligatori della categoria
    (un valore ammesso che compare nel titolo, se no "Non applicabile")."""
    aspetti: Dict[str, List[str]] = {}
    if article.brand:
        aspetti["Marca"] = [article.brand.strip()]
    if article.model:
        aspetti["Modello"] = [article.model.strip()]
    if article.card_collection:
        aspetti["Set"] = [article.card_collection]
    if article.card_number:
        aspetti["Numero carta"] = [article.card_number]
    lingua = cl.LINGUE_EBAY.get((article.card_language or "").lower())
    if lingua:
        aspetti["Lingua"] = [lingua]
    try:
        info = eb.item_aspects_for_category(eb.default_category_tree_id(), categoria_id) or {}
    except eb.EbayError as exc:
        LOGGER.info("Caratteristiche della categoria eBay %s non lette: %s", categoria_id, exc)
        return aspetti
    testo = _norm(f"{article.title or ''} {article.description or ''}")
    parole = set(testo.split())
    mancanti = []
    for a in info.get("aspects") or []:
        vincoli = a.get("aspectConstraint") or {}
        nome = a.get("localizedAspectName")
        if not nome or not vincoli.get("aspectRequired") or nome in aspetti:
            continue
        ammessi = [v.get("localizedValue") for v in a.get("aspectValues") or [] if v.get("localizedValue")]
        nel_titolo = [v for v in ammessi if len(v) >= 3 and _norm(v) in testo]
        if not nel_titolo and len(ammessi) <= 300:
            # "pokemon" nel titolo vale "Pokémon TCG": basta la prima parola,
            # se e' lunga abbastanza da non essere generica e porta a un solo
            # valore ("nintendo" non sceglie fra Nintendo 64 e Game Boy). Non
            # sulle liste enormi (i Set), dove troverebbe sempre qualcosa.
            candidati = [v for v in ammessi if len(_norm(v).split()[0] if _norm(v) else "") >= 4
                         and _norm(v).split()[0] in parole]
            nel_titolo = candidati if len(candidati) == 1 else []
        if nel_titolo:
            aspetti[nome] = [max(nel_titolo, key=len)]
        elif nome.lower() in ("marca", "brand"):
            aspetti[nome] = [SENZA_MARCA]
        elif nome.lower() in DA_COMPILARE:
            # "Non applicabile" qui eBay lo tratta come mancante: meglio
            # dirlo subito, e chiaro, che girare il suo errore.
            mancanti.append(nome)
        elif vincoli.get("aspectMode") == "FREE_TEXT" or NON_APPLICABILE in ammessi:
            aspetti[nome] = [NON_APPLICABILE]
        # Altrimenti resta fuori: eBay dira' quale manca.
    if mancanti:
        raise ValueError(
            f"Per questa categoria eBay serve: {', '.join(mancanti)}. Compila il campo «Set» "
            f"dell'articolo (es. «Luce Nera e Fuoco Bianco») e riprova.")
    return aspetti


def _norm(testo: str) -> str:
    """Minuscolo e senza accenti: "Pokémon" e "pokemon" sono la stessa parola."""
    import unicodedata
    return unicodedata.normalize("NFKD", testo or "").encode("ascii", "ignore").decode().lower()


def _articolo_ebay(db: Session, article: Article, categoria_id: str) -> Dict[str, Any]:
    item: Dict[str, Any] = {
        "availability": {"shipToLocationAvailability": {"quantity": _quantita(article)}},
        "product": {
            "title": _titolo(article),
            "description": _descrizione(db, article),
            "imageUrls": _immagini(article),
            "aspects": _aspetti(article, categoria_id),
        },
    }
    if categoria_id == _categoria_carte(db):
        # Carte singole: "Non gradata" con la condizione della carta, come lo scanner.
        item["condition"] = "USED_VERY_GOOD"
        item["conditionDescriptors"] = [{
            "name": "40001",
            "values": [cl.EBAY_CONDIZIONE_CARTA.get(_condizione_carta(article), "400010")],
        }]
    else:
        item["condition"] = _condizione_ebay(article, categoria_id)
    return item


def _condizione_ebay(article: Article, categoria_id: str) -> str:
    """La prima condizione adatta all'articolo che la categoria accetta. Se
    eBay non dice quali accetta, la prima della lista (come prima)."""
    preferite = CONDIZIONI_EBAY.get(article.condition, CONDIZIONI_EBAY[ArticleCondition.USED])
    try:
        ammesse = {ID_CONDIZIONI_EBAY.get(i) for i in eb.item_condition_ids(categoria_id)}
    except eb.EbayError as exc:
        LOGGER.info("Condizioni della categoria eBay %s non lette: %s", categoria_id, exc)
        return preferite[0]
    return next((c for c in preferite if c in ammesse), preferite[0])


def _offerta_ebay(db: Session, article: Article, conf: Dict[str, str], sku: str,
                  categoria_id: str, prezzo: float) -> Dict[str, Any]:
    return {
        "sku": sku,
        "marketplaceId": eb.marketplace_id(),
        "format": "FIXED_PRICE",
        "availableQuantity": _quantita(article),
        "categoryId": categoria_id,
        "listingDescription": _descrizione(db, article),
        "listingPolicies": {
            "fulfillmentPolicyId": conf["fulfillmentPolicyId"],
            "paymentPolicyId": conf["paymentPolicyId"],
            "returnPolicyId": conf["returnPolicyId"],
        },
        "merchantLocationKey": conf["merchantLocationKey"],
        "pricingSummary": {"price": {"value": f"{prezzo:.2f}", "currency": "EUR"}},
    }


def cosa_va_su_ebay(article: Article) -> tuple:
    """Quello dell'articolo che finisce nell'inserzione: se cambia
    salvando, l'inserzione si riallinea."""
    return (article.title, (article.article_metadata or {}).get("ebay_title"), article.description,
            str(article.price), str(article.ebay_price),
            tuple(article.images or []), article.condition, article.quantity, article.quantity_sold,
            article.card_condition, article.brand, article.model)


def _controlli(db: Session, article: Article) -> None:
    if not eb.is_configured():
        raise ValueError("eBay non collegato: completa il collegamento dalla pagina eBay del pannello")
    if carta_della_collezione(db, article):
        raise ValueError("E' una carta della collezione: si mette su eBay dallo scanner carte (Collezione)")
    if article.ebay_listing_id and not article.ebay_offer_id:
        raise ValueError("L'inserzione eBay e' collegata a mano: si modifica su eBay "
                         "(scollegala per pubblicarla da qui)")
    if article.status in (ArticleStatus.SOLD, ArticleStatus.ARCHIVED):
        raise ValueError("L'articolo e' venduto o archiviato")
    if article.reserved_order_id is not None:
        raise ValueError("L'articolo e' impegnato in un ordine")
    if _quantita(article) < 1:
        raise ValueError("Nessun pezzo disponibile")
    if not _titolo(article):
        raise ValueError("Manca il titolo")
    if not _immagini(article):
        raise ValueError("eBay vuole almeno una foto")


def _prezzo_carta(db: Session, carta: Optional[PersonalCard]) -> Optional[float]:
    if carta is None:
        return None
    try:
        return cl.ebay_price(db, carta)
    except ValueError:
        return None


def anteprima(db: Session, article: Article) -> Dict[str, Any]:
    """Cosa andrebbe su eBay, senza pubblicare: prezzo e categoria."""
    try:
        prezzo: Optional[float] = ebay_price(db, article)
        suggerito: Optional[float] = ebay_price_auto(db, article)
    except ValueError:
        prezzo = suggerito = None
    meta = article.article_metadata or {}
    carta = _carta(db, article)
    # Le carte dello scanner stanno su eBay come carte della collezione:
    # l'inserzione (singola o con varianti) e' registrata sulla carta.
    in_vendita = carta is not None and carta.status != "SOLD" and carta.ebay_listing_id
    return {
        "price_eur": prezzo,
        "price_suggested": suggerito,
        "price_manual": article.ebay_price is not None and float(article.ebay_price) > 0,
        "category_id": meta.get("ebay_category_id"),
        "category_name": meta.get("ebay_category_name"),
        # Scelta da una persona: senza, la prima pubblicazione non parte.
        "category_chosen": bool(meta.get(CATEGORIA_SCELTA)) or bool(article.ebay_listing_id),
        "title": _titolo(article),
        "title_custom": bool(meta.get("ebay_title")),
        "listing_id": article.ebay_listing_id,
        "url": listing_url(article),
        # Inserzione fatta a mano su eBay e collegata col link: l'API non la gestisce.
        "linked_by_hand": bool(article.ebay_listing_id and not article.ebay_offer_id),
        "collection_card": carta is not None,
        # Articolo entrato in un'inserzione con varianti (non dallo scanner)
        "collection_from_article": nata_dall_articolo(carta),
        "collection_card_id": carta.id if carta is not None else None,
        # Il prezzo con cui la carta va su eBay da sola (regola carte o scritto).
        "collection_ebay_price": _prezzo_carta(db, carta),
        "collection_ebay_url": cl.ebay_listing_url(carta) if in_vendita else None,
        "collection_ebay_variations": bool(in_vendita and carta.ebay_group_key),
    }


def imposta_prezzo(db: Session, article: Article, prezzo: Optional[Decimal]) -> None:
    """Il prezzo scelto per eBay resta nell'articolo (anche per gli
    aggiornamenti dopo); None = torna al suggerito."""
    article.ebay_price = prezzo if prezzo is not None and prezzo > 0 else None
    db.commit()


def publish(db: Session, article: Article) -> Dict[str, Any]:
    """Mette l'articolo su eBay, o aggiorna l'inserzione che ha gia'."""
    _controlli(db, article)
    if not article.ebay_listing_id and not (article.article_metadata or {}).get(CATEGORIA_SCELTA):
        raise ValueError("Prima di pubblicare scegli la categoria eBay (riquadro eBay → Categoria).")
    conf = cl._ebay_config(db)
    categoria_id, categoria_nome = categoria(db, article)
    prezzo = ebay_price(db, article)
    sku = ebay_sku(article)
    item = _articolo_ebay(db, article, categoria_id)
    eb.put_inventory_item(sku, item)
    offerta = _offerta_ebay(db, article, conf, sku, categoria_id, prezzo)
    offer_id = article.ebay_offer_id
    if not offer_id:
        # Un'offerta per lo SKU puo' esistere gia' (tentativo precedente
        # fallito alla pubblicazione): la si riusa invece di duplicarla.
        try:
            esistenti = (eb.get_offers(sku) or {}).get("offers") or []
            offer_id = esistenti[0]["offerId"] if esistenti else None
        except eb.EbayError as exc:
            if exc.status != 404:
                raise
    if offer_id:
        eb.update_offer(offer_id, offerta)
        azione = "updated"
    else:
        offer_id = (eb.create_offer(offerta) or {}).get("offerId")
        azione = "created"
    article.ebay_sku, article.ebay_offer_id = sku, offer_id
    db.commit()

    if not article.ebay_listing_id:
        try:
            pub = eb.publish_offer(offer_id) or {}
        except eb.EbayError as exc:
            if not cl._offerta_bloccata(exc):
                raise
            LOGGER.warning("Offerta eBay %s bloccata da eBay (25098): ne creo una nuova", offer_id)
            try:
                eb.delete_offer(offer_id)
            except eb.EbayError as exc_del:
                LOGGER.info("Offerta %s non cancellata: %s", offer_id, exc_del)
            sku = _sku_nuovo(article)
            eb.put_inventory_item(sku, item)
            offer_id = (eb.create_offer({**offerta, "sku": sku}) or {}).get("offerId")
            article.ebay_sku, article.ebay_offer_id = sku, offer_id
            db.commit()
            try:
                pub = eb.publish_offer(offer_id) or {}
            except eb.EbayError as exc2:
                if cl._offerta_bloccata(exc2):
                    raise ValueError(
                        "eBay blocca anche l'offerta nuova per 'vendita fuori da eBay': c'e' ancora un "
                        "link, un'email o un altro canale nella descrizione o nel footer eBay"
                    ) from exc2
                raise
            azione = "recreated"
        article.ebay_listing_id = pub.get("listingId")
        eb.promuovi(article.ebay_listing_id)
    article.ebay_status = EbayStatus.LISTED
    article.ebay_url = listing_url(article)
    article.ebay_synced_at = _now()
    db.commit()
    return {"action": azione, "listing_id": article.ebay_listing_id, "price_eur": prezzo,
            "url": article.ebay_url, "category_id": categoria_id, "category_name": categoria_nome}


# ── Nelle inserzioni con varianti ──────────────────────────────────
#
# Le inserzioni con varianti sono fatte di carte della collezione (scanner).
# Un articolo-carta inserito a mano (o dal carico in blocco) ci entra
# diventando una carta della collezione collegata a lui: da li' vale tutto
# quello che vale per le carte dello scanner (voce del menu, prezzo, ritiro
# quando si vende sul sito o altrove).

def _gioco(article: Article) -> Optional[int]:
    testo = f"{article.title or ''} {article.category.name if article.category else ''}".lower()
    for game_id, nome in cl.GIOCHI_VETRINA.items():
        varianti = {nome.lower(), nome.lower().replace("é", "e")}
        if any(v in testo for v in varianti):
            return game_id
    return None


def _nome_carta(article: Article) -> str:
    """Il nome della carta dal titolo: "Pokémon · Vaporeon · Jungle 12/64
    (IT, SP)" → "Vaporeon". Titoli scritti a mano: senza set, numero e
    parentesi."""
    titolo = re.sub(r"\([^)]*\)", "", article.title or "").strip()
    parti = [p.strip() for p in titolo.split("·") if p.strip()]
    giochi = {n.lower() for n in cl.GIOCHI_VETRINA.values()} | {"pokemon"}
    if len(parti) > 1:
        parti = [p for p in parti if p.lower() not in giochi]
        return parti[0][:200]
    for via in (article.card_collection, article.card_number):
        if via:
            titolo = titolo.replace(via, "")
    return (" ".join(titolo.split()) or article.title or "Carta")[:200]


def carta_da_articolo(db: Session, article: Article) -> PersonalCard:
    """La carta della collezione dell'articolo: quella che c'e', o una
    nuova coi dati dell'articolo."""
    carta = _carta(db, article)
    if carta is not None:
        return carta
    lingua = (article.card_language or "it").lower()
    carta = PersonalCard(
        name=_nome_carta(article),
        collection=article.card_collection,
        card_number=article.card_number,
        printed_code=article.card_number,
        language=lingua,
        condition=_condizione_carta(article),
        reverse=bool(article.card_reverse),
        first_edition=bool(article.card_first_edition),
        game_id=_gioco(article),
        quantity=max(_quantita(article), 1),
        purchase_cost=article.cost,
        list_price=article.price,
        list_price_ebay=article.ebay_price,
        images=_immagini(article),
        article_id=article.id,
        notes=f"{NOTA_DA_ARTICOLO}{article.id} (per le inserzioni eBay con varianti)",
    )
    db.add(carta)
    db.commit()
    return carta


def _dati_per_la_carta(article: Article, carta: PersonalCard) -> Dict[str, Any]:
    """Quello dell'articolo che la sua carta (nata per le varianti) ripete."""
    dati: Dict[str, Any] = dict(
        name=_nome_carta(article),
        collection=article.card_collection,
        card_number=article.card_number,
        printed_code=article.card_number,
        language=(article.card_language or "it").lower(),
        reverse=bool(article.card_reverse),
        first_edition=bool(article.card_first_edition),
        game_id=_gioco(article) or carta.game_id,
        quantity=max(_quantita(article), 1),
        purchase_cost=article.cost,
        list_price=article.price,
        list_price_ebay=article.ebay_price,
        images=_immagini(article) or carta.images,
    )
    try:
        dati["condition"] = _condizione_carta(article)
    except ValueError:
        pass  # condizione non detta: resta quella che aveva
    return dati


def allinea_carta(db: Session, article: Article) -> Optional[str]:
    """L'articolo e' entrato in un'inserzione con varianti tramite la sua
    carta, che dalla Collezione non si vede (non e' abbinata a CardTrader):
    salvando l'articolo la carta prende i suoi dati, e la voce su eBay si
    riallinea. Solo eBay: sito, CardTrader e Vinted sono dell'articolo.
    Ritorna l'errore di eBay, se c'e'."""
    from utils import ebay_variations
    carta = _carta(db, article)
    if not nata_dall_articolo(carta) or carta.status == "SOLD":
        return None
    voci_prima = ebay_variations.stato_voci(db, carta)
    nuovi = _dati_per_la_carta(article, carta)
    cambiati = {k for k, v in nuovi.items() if getattr(carta, k) != v}
    if not cambiati:
        return None
    for k in cambiati:
        setattr(carta, k, nuovi[k])
    db.commit()
    if not carta.ebay_listing_id or not (cambiati - {"purchase_cost"}):
        return None  # il costo d'acquisto su eBay non si vede
    try:
        if carta.ebay_group_key:
            if voci_prima is not None:
                ebay_variations.aggiorna_voce(db, carta, voci_prima)
        else:
            cl.publish_ebay(db, carta)
    except (ValueError, eb.EbayError) as exc:
        db.rollback()
        LOGGER.warning("Articolo %s: carta %s aggiornata ma voce eBay no: %s", article.id, carta.id, exc)
        return str(exc)
    return None


def _perche_non_nel_gruppo(db: Session, article: Article) -> Optional[str]:
    """Il motivo per cui l'articolo non puo' entrare in un'inserzione con
    varianti, None se puo'."""
    if article.status in (ArticleStatus.SOLD, ArticleStatus.ARCHIVED):
        return "venduto o archiviato"
    if _quantita(article) < 1:
        return "nessun pezzo disponibile"
    if article.ebay_listing_id:
        return "gia' su eBay da solo: ritiralo (o scollegalo) prima"
    if not _immagini(article):
        return "eBay vuole almeno una foto"
    carta = _carta(db, article)
    if carta is not None and (carta.ebay_group_key or carta.ebay_listing_id):
        return "gia' su eBay"
    return None


def aggiungi_a_gruppo(db: Session, articoli: List[Article], chiave: str) -> Dict[str, Any]:
    """Mette gli articoli-carta in un'inserzione eBay con varianti gia'
    pubblicata, ripubblicandola una volta sola. Quelli che non possono
    entrarci si saltano, col motivo (in "saltati")."""
    from utils import ebay_variations
    if not eb.is_configured():
        raise ValueError("eBay non collegato: completa il collegamento dalla pagina eBay del pannello")
    saltati, buoni = [], []
    for a in articoli:
        motivo = _perche_non_nel_gruppo(db, a)
        if motivo:
            saltati.append({"article_id": a.id, "title": a.title, "reason": motivo})
        else:
            buoni.append(a)
    if not buoni:
        raise ValueError("Nessun articolo da aggiungere: " + "; ".join(
            f"#{s['article_id']} {s['reason']}" for s in saltati))
    nuove = {a.id for a in buoni if _carta(db, a) is None}
    carte = [carta_da_articolo(db, a) for a in buoni]
    try:
        esito = ebay_variations.publish_group(db, carte, None, chiave)
    except Exception:
        db.rollback()
        # Le carte create solo per questo e non entrate nel gruppo si
        # tolgono: gli articoli restano articoli normali.
        for carta in carte:
            if (carta.article_id in nuove and not carta.ebay_group_key and not carta.ebay_listing_id
                    and not carta.cardtrader_product_id):
                db.delete(carta)
        db.commit()
        raise
    return {**esito, "added": len(buoni), "saltati": saltati}


# L'ID dell'inserzione negli URL eBay: /itm/123456789012 o /itm/titolo/123456789012
_ID_INSERZIONE = re.compile(r"/itm/(?:[^/?#]+/)?(\d{9,15})(?:[/?#]|$)")


def collega(db: Session, article: Article, url: str) -> Dict[str, Any]:
    """Collega un'inserzione messa su eBay a mano: l'articolo risulta in
    vendita su eBay col suo link. Non la gestisce l'API (niente offerta):
    si aggiorna e si ritira su eBay."""
    trovato = _ID_INSERZIONE.search(url or "")
    if not trovato:
        raise ValueError("Non e' un link a un'inserzione eBay (es. https://www.ebay.it/itm/123456789012)")
    if article.ebay_offer_id and article.ebay_listing_id:
        raise ValueError("L'articolo e' gia' su eBay da qui: ritiralo prima di collegare un'altra inserzione")
    article.ebay_listing_id = trovato.group(1)
    article.ebay_offer_id = None
    article.ebay_status = EbayStatus.LISTED
    article.ebay_url = listing_url(article)
    article.ebay_synced_at = _now()
    db.commit()
    return anteprima(db, article)


def unpublish(db: Session, article: Article) -> None:
    """Ritira l'inserzione (l'offerta resta, per ripubblicarla uguale)."""
    if article.ebay_offer_id and article.ebay_listing_id:
        try:
            eb.withdraw_offer(article.ebay_offer_id)
        except eb.EbayError as exc:
            if exc.status != 404:
                raise
    article.ebay_listing_id = None
    if article.ebay_status == EbayStatus.LISTED:
        article.ebay_status = EbayStatus.NOT_LISTED
        article.ebay_url = None
    article.ebay_synced_at = _now()
    db.commit()


def on_sold_elsewhere(db: Session, article: Article) -> None:
    """Venduto sul sito o su Vinted, o archiviato: l'inserzione eBay si
    ritira, per non vendere due volte lo stesso pezzo. Best effort."""
    if not article.ebay_listing_id:
        return
    try:
        unpublish(db, article)
        LOGGER.info("Articolo %s ritirato da eBay (venduto altrove)", article.id)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        LOGGER.warning("Articolo %s non ritirato da eBay: %s", article.id, exc)
