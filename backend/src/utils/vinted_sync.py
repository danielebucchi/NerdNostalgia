"""
Sync service Vinted → NerdNostalgia.

Pipeline:
  1) Legge vinted_settings (user_id, enabled)
  2) Fetcha gli items del profilo (utils.vinted_client, Playwright headless)
  3) Auto-detect categoria via CATEGORY_RULES (titolo + descrizione + brand)
  4) Crea Article PUBLISHED (o aggiorna esistente)
  5) Scarica foto in WebP + thumbnail locale
  6) Scrive vinted_sync_logs con counters

Nessun filtro per keyword: il profilo sincronizzato e' dedicato al negozio,
tutto quello che c'e' sopra va sul sito.

La rimozione degli articoli spariti da Vinted NON fa parte di questo giro:
e' un secondo passaggio esplicito (reconcile_candidates + archive_missing_items,
in fondo al modulo) guidato dal client, che deve poter confermare il 404 da un
IP residenziale.
"""
from __future__ import annotations

import datetime as _dt
import io
import logging
import re
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Iterable, List, Optional

from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from models.db import (
    Article,
    ArticleCondition,
    ArticleStatus,
    Category,
    User,
    VintedSettings,
    VintedStatus,
    VintedSyncLog,
)
from utils.storage import (
    ARTICLES_UPLOADS_DIR,
    LARGE_MAX_WIDTH,
    THUMB_MAX_WIDTH,
    WEBP_QUALITY,
    public_url,
)
from utils.vinted_client import (
    VintedClientError,
    VintedItem,
    download_photo,
    fetch_user_items,
)

LOGGER = logging.getLogger("vinted_sync")


def _word_match(pattern: str, text: str) -> bool:
    """Match con word-boundary: il pattern e' una parola/locuzione,
    cerchiamo che compaia delimitata da non-parola (\\b).
    Es: 'card' matcha 'card' o 'gift card' ma non 'cardine'.
    Multi-word ('mario kart') funziona perche' lo spazio e' un confine.
    """
    return re.search(rf"\b{re.escape(pattern)}\b", text) is not None


# ─────────────────────────────────────────────────────────────────────────
# Auto-detect categoria/sottocategoria dal titolo (+ descrizione)
# ─────────────────────────────────────────────────────────────────────────
#
# Match in ordine di specificita': prima le sottocategorie carte, poi
# console specifiche, poi sottocategorie nerdate, poi top-level fallback.
# Ogni regola e' (slug_target, tuple di keyword da cercare).
#
# Strategia: il primo match vince. Vince la sottocategoria piu' specifica
# che combacia con qualche keyword del titolo.

# Le parole degli accessori: nel titolo vincono sulla console che citano
# ("Controller xbox 360" e' un accessorio, non un gioco).
ACCESSORI_KEYWORDS = (
    "controller", "joypad", "joystick", "dualshock", "dualsense",
    "pad nintendo", "memory card", "lente ingrandimento",
    "base ricarica ps", "dashcam", "caricatore", "alimentatore",
    "custodia console", "cavo av", "cavo link", "volante",
)

# Regole col terzo elemento "titolo": si cercano solo nel titolo (la
# descrizione di un gioco cita spesso console e controller).
CATEGORY_RULES: list[tuple] = [
    # ─── PRIORITA' 1: forma fisica/merchandise → Nerdate/Gadget
    # (vince anche se il franchise e' pokemon/disney/marvel)
    # Esempio: "Quadro pirografato pokemon" → gadget, NON carte/pokemon
    ("gadget", (
        "quadro", "quadretto", "orecchini", "spilla", "spille",
        "portachiavi", "tappetino", "astuccio", "zainetto",
        "fiocco nascita", "sticker", "stickers", "tatuaggi",
        "poster", "campanella", "magnete", "calamita",
        "borraccia", "tazza", "felpa", "maglietta", "t-shirt", "tshirt",
        "cosplay", "cover", "pirografat",
    )),

    # ─── PRIORITA' 2: Giocattoli / Funko Pop / Action Figure / Modellini
    # Giocattoli prima di action-figure: "Gormiti action figure" e' un
    # giocattolo, non un pezzo da collezione. Il videogioco della serie
    # ("Bakugan Nintendo DS") lo dirotta _detect_category_slug su giochi.
    ("gormiti",          ("gormiti",)),
    ("bakugan",          ("bakugan",)),
    ("beyblade",         ("beyblade",)),
    ("altri-giocattoli", ("gogo's", "gogos", "crazy bones", "tamagotchi",
                          "micro machines", "polly pocket")),
    ("funko-pop",     ("funko", "bitty pop")),
    ("action-figure", ("action figure", "warhammer", "neca",
                       "mafex", "shf ", "s.h.figuarts")),
    ("modellini",     ("modellino", "modellini", "lego", "playmobil",
                       "miniatura", "miniature", "macchinina",
                       "macchinine", "cars disney")),
    ("peluche",       ("peluche", "plush")),

    # ─── PRIORITA' 3: la console stessa e gli accessori, dal titolo
    # ("Nintendo 2DS console", "Controller xbox 360"). "Gioco per console"
    # resta un gioco (vedi _detect_category_slug).
    ("console", ("console", "consolle"), "titolo"),
    ("accessori", ACCESSORI_KEYWORDS, "titolo"),

    # ─── PRIORITA' 4: Videogame disco/cartuccia (console name in titolo)
    # Console+game name → videogiochi/giochi (es. "Spiderman 2 PSP")
    ("giochi", (
        "psp", "ps vita", "psvita", "ps1", "psx", "psone", "ps2", "ps3", "ps4", "ps5",
        "playstation", "xbox", "gamecube", "game cube", "wii", "gba", "nds", "3ds",
        "nintendo ds", "ds", "2ds", "dsi", "nintendo 3ds",
        "nintendo switch", "nintendo64", "nintendo 64", "n64", "snes", "nes",
        "super nintendo", "famicom", "game gear", "master system",
        "sega", "dreamcast", "megadrive", "mega drive", "saturn",
        "gameboy", "game boy", "atari",
        "uncharted", "the last of us", "mario kart", "mario party",
        "zelda", "metroid", "kirby", "tetris", "sonic", "doom", "halo",
        "fifa", "pes ", "nba 2k", "minecraft", "fortnite",
        "skyrim", "fallout", "gta ", "call of duty", "battlefield",
        "ducktales", "robocop", "spiderman", "spider-man",
        "invizimals", "prince of persia", "mario kart",
        "mario bros", "super mario", "donkey kong",
    )),

    # ─── PRIORITA' 5: accessori console (anche solo in descrizione)
    ("accessori", ACCESSORI_KEYWORDS),

    # ─── PRIORITA' 6: Carte (franchise specifico nel titolo)
    ("pokemon",             ("pokemon", "pokémon", "pokeball", "pikachu",
                             "charizard", "eevee", "mew", "mewtwo")),
    ("magic-the-gathering", ("magic the gathering", "magic: the gathering", " mtg",)),
    ("yu-gi-oh",            ("yu-gi-oh", "yugioh", "yu gi oh")),
    ("dragon-ball",         ("dragon ball", "dragonball")),
    ("one-piece",           ("one piece", "onepiece")),
    ("carte",               ("lorcana", "tcg ", "carte da gioco",
                             "trading card", "keyforge",
                             "treasure box", "anthology")),

    # ─── PRIORITA' 7: Gadget franchise (Disney/Marvel/HP senza forma)
    ("gadget", (
        "marvel", "spiderman", "spider-man", "harry potter", "stranger things",
        "studio ghibli", "ghibli", "disney", "topolino",
        "stitch", "groot", "iron man", "spidey",
        "minions", "duracel", "kinder", "sorpresa", "uovo kinder",
        "manga", "fumetto", "fumetti", "lucca comics", "comicon",
        "naruto", "anime", "figurine", "calciatori", "panini",
    )),

    # ─── PRIORITA' 8: Top-level generici
    ("videogiochi", ("videogioco", "videogame", "videogiochi",
                     "nintendo", "console", "gaming")),
    ("carte",       (" carta ", " carte ", " card ")),
    ("giocattoli",  ("giocattolo", "giocattoli")),
    ("nerdate",     ("nerd", "vintage", "retro")),
]


# Le carte non arrivano piu' dal profilo Vinted: hanno il loro canale
# (eBay/CardTrader). Un annuncio carta nuovo non diventa articolo; quelli
# gia' a catalogo restano e si aggiornano (prezzo, venduto) come prima.
CARD_SLUGS = frozenset({
    "carte", "pokemon", "magic-the-gathering", "yu-gi-oh",
    "dragon-ball", "one-piece",
})

# Sottocategorie di Giocattoli: le serie hanno anche i loro videogiochi.
TOY_SLUGS = frozenset({"gormiti", "bakugan", "beyblade", "altri-giocattoli"})

# Console nel titolo di un giocattolo → e' il videogioco, non il giocattolo.
CONSOLE_KEYWORDS = (
    "nintendo", "ds", "nds", "3ds", "wii", "switch", "gameboy", "game boy",
    "gba", "psp", "ps vita", "psvita", "ps1", "ps2", "ps3", "ps4", "ps5",
    "playstation", "xbox", "videogioco", "videogame",
)


# "Gioco per console Nintendo DS": il titolo parla del gioco.
PAROLE_GIOCO = ("gioco", "giochi", "videogioco", "videogiochi", "videogame")


def _detect_category_slug(*texts: Optional[str]) -> Optional[str]:
    """Ritorna lo slug della categoria piu' specifica che matcha. None se
    nessuna regola matcha.

    Usa word-boundary matching cosi' 'card' non matcha 'cardine' e
    'pes ' non sbatte su 'pesante'. Le regole con trailing space dei vecchi
    pattern (es. 'pes ', 'tcg ') vengono normalizzate.

    Il primo testo e' il titolo: solo li' si cerca la console che trasforma
    un giocattolo nel suo videogioco (la descrizione cita troppe cose).
    """
    combined = " ".join(t.lower() for t in texts if t)
    title = (texts[0] or "").lower() if texts else ""
    for slug, keywords, *dove in CATEGORY_RULES:
        testo = title if dove else combined
        if slug == "console" and any(_word_match(g, title) for g in PAROLE_GIOCO):
            continue
        for kw in keywords:
            if _word_match(kw.strip(), testo):
                if slug in TOY_SLUGS and any(
                    _word_match(c, title) for c in CONSOLE_KEYWORDS
                ):
                    return "giochi"
                return slug
    return None


def _resolve_category_id(db: Session, slug: str) -> Optional[int]:
    """Lookup category_id by slug."""
    cat = db.query(Category).filter(Category.slug == slug).first()
    return cat.id if cat else None


def _admin_user_id(db: Session) -> int:
    """Trova l'id dell'admin (owner di default per gli articoli importati)."""
    user = db.query(User).order_by(User.id.asc()).first()
    if not user:
        raise RuntimeError("Nessun utente in DB, impossibile assegnare gli articoli importati")
    return user.id


def _save_photo(photo_bytes: bytes, article_id: int) -> Optional[str]:
    """Salva una foto Vinted come WebP locale (+ thumb). Ritorna l'URL pubblico."""
    try:
        with Image.open(io.BytesIO(photo_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode in ("P", "RGBA"):
                img = img.convert("RGBA")
            else:
                img = img.convert("RGB")

            uid = uuid.uuid4().hex
            dest_dir = ARTICLES_UPLOADS_DIR / str(article_id)
            dest_dir.mkdir(parents=True, exist_ok=True)
            large_path = dest_dir / f"{uid}.webp"
            thumb_path = dest_dir / f"{uid}.thumb.webp"

            def resize(image: Image.Image, max_width: int) -> bytes:
                if image.width > max_width:
                    ratio = max_width / float(image.width)
                    image = image.resize(
                        (max_width, int(image.height * ratio)),
                        Image.Resampling.LANCZOS,
                    )
                out = io.BytesIO()
                image.save(out, format="WEBP", quality=WEBP_QUALITY, method=6)
                return out.getvalue()

            large_path.write_bytes(resize(img.copy(), LARGE_MAX_WIDTH))
            thumb_path.write_bytes(resize(img.copy(), THUMB_MAX_WIDTH))

            relative = f"articles/{article_id}/{large_path.name}"
            return public_url(relative)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Save photo failed: %s", exc)
        return None


def _norm_titolo(t: Optional[str]) -> str:
    return " ".join((t or "").lower().split())


def _carta_del_sito(db: Session, item: VintedItem) -> Optional[Article]:
    """L'articolo di una carta dello scanner il cui titolo Vinted (quello
    copiato dal pannello, card_listing.vinted_title, anche nella versione
    senza condizione degli annunci piu' vecchi) e' il titolo di questo
    annuncio. Solo se ce n'e' uno: due copie della stessa carta
    avrebbero lo stesso titolo, e meglio non agganciare che sbagliare."""
    from models.db import PersonalCard
    from utils.card_listing import vinted_title
    cercato = _norm_titolo(item.title)
    if not cercato:
        return None
    trovati = []
    for card in (db.query(PersonalCard)
                 .filter(PersonalCard.article_id.isnot(None), PersonalCard.status != "SOLD").all()):
        art = card.article
        if (art is not None and art.vinted_item_id is None and art.status == ArticleStatus.PUBLISHED
                and cercato in (_norm_titolo(vinted_title(card)),
                                _norm_titolo(vinted_title(card, con_condizione=False)))):
            trovati.append(art)
    return trovati[0] if len(trovati) == 1 else None


def _compatto(t: Optional[str]) -> str:
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())


def _nomi(article: Article) -> set:
    """Il nome del pezzo in forma confrontabile: quello della scheda gioco
    e quello del titolo senza piattaforma e parole di contorno."""
    from utils import videogiochi as vg
    return {n for n in (_compatto(article.game_title), _compatto(vg.nome_dal_titolo(article.title))) if len(n) >= 3}


def _stesso_nome(a: set, b: set) -> bool:
    # Anche solo l'inizio ("Need for Speed The Run" e "... Limited Edition"),
    # ma con un nome vero: "Mario" non e' "Mario Kart".
    for x in a:
        for y in b:
            corto, lungo = sorted((x, y), key=len)
            if corto == lungo or (len(corto) >= 8 and lungo.startswith(corto)):
                return True
    return False


def doppioni(db: Session, article: Article) -> List[Article]:
    """Gli altri articoli in vendita con lo stesso nome (stessa piattaforma,
    se tutti e due ne dicono una) che su Vinted non sono collegati: due copie
    con due annunci Vinted sono due pezzi veri, non un doppione."""
    from utils import videogiochi as vg
    nomi = _nomi(article)
    if not nomi:
        return []
    piattaforma = article.game_platform or vg.piattaforma_dal_testo(article.title)
    trovati = []
    for altro in (db.query(Article)
                  .filter(Article.id != article.id, Article.status == ArticleStatus.PUBLISHED,
                          Article.vinted_item_id.is_(None), Article.vinted_url.is_(None)).all()):
        sua = altro.game_platform or vg.piattaforma_dal_testo(altro.title)
        if piattaforma and sua and piattaforma != sua:
            continue
        if _stesso_nome(nomi, _nomi(altro)):
            trovati.append(altro)
    return trovati


def _avvisa_doppioni(db: Session, article: Article) -> None:
    """Un annuncio Vinted diventato articolo nuovo, quando sul sito c'e' gia'
    un articolo con lo stesso nome ma senza Vinted: di solito e' lo stesso
    pezzo, messo su Vinted senza incollare il link. Solo un messaggio
    Telegram privato: cosa farne lo decide una persona (agganciare da soli
    rischia di sbagliare)."""
    from html import escape
    from utils import telegram_admin
    from utils.category_alerts import _site_url
    if article.status != ArticleStatus.PUBLISHED:
        return
    altri = doppioni(db, article)
    if not altri:
        return
    base = _site_url().rstrip("/")
    righe = [f'• <a href="{base}/admin/articles/{a.id}">#{a.id}</a> {escape(a.title)}' for a in altri[:5]]
    testo = (f"⚠️ Possibile doppione dalla sync Vinted\n\n"
             f'Nuovo: <a href="{base}/admin/articles/{article.id}">#{article.id}</a> {escape(article.title)}\n'
             f"Già sul sito:\n" + "\n".join(righe) + "\n\n"
             "Se è lo stesso pezzo: cancella il nuovo e incolla il link Vinted in quello vecchio.")
    telegram_admin.manda(db, testo)


def _stacca_da_vinted(article: Article) -> None:
    """L'annuncio Vinted venduto non e' piu' di questo articolo: quelli che
    restano li rimetti tu, con un annuncio nuovo."""
    article.vinted_item_id = None
    article.vinted_url = None
    article.vinted_status = VintedStatus.NOT_LISTED


def _venduto_un_pezzo(db: Session, article: Article) -> bool:
    """Venduto su Vinted un pezzo di un articolo che ne ha di piu' (una carta
    da 2 copie): non e' venduto tutto. Si stacca l'annuncio Vinted, la
    quantita' scende di 1 qui e su ogni piattaforma collegata, e l'articolo
    resta in vendita. False se l'articolo ha un pezzo solo (venduto tutto).

    L'annuncio venduto resta su Vinted e la sync lo rivede: il suo id resta
    segnato sulla carta (vendite_contate), cosi' non toglie un'altra copia."""
    from models.db import PersonalCard, PersonalCardStatus
    from utils import card_listing as cl
    item_id = article.vinted_item_id
    prezzo = float(article.vinted_price or article.price or 0)
    card = (db.query(PersonalCard)
            .filter(PersonalCard.article_id == article.id, PersonalCard.status != PersonalCardStatus.SOLD)
            .first())
    if card is not None:
        contate = dict(card.vendite_contate or {})
        viste = [int(x) for x in contate.get("vinted") or []]
        if item_id is not None and int(item_id) in viste:
            _stacca_da_vinted(article)  # gia' contata: solo riagganciata dal titolo
            db.commit()
            return True
        if int(card.quantity or 1) <= 1:
            return False
        if item_id is not None:
            contate["vinted"] = viste + [int(item_id)]
            card.vendite_contate = contate
        _stacca_da_vinted(article)
        db.commit()
        da_sistemare = cl.vendita_parziale(db, card, "vinted", 1, prezzo)
        LOGGER.info("Carta %s: venduta 1 copia su Vinted, ne restano %s%s", card.id, card.quantity,
                    f" (da sistemare a mano su {', '.join(da_sistemare)})" if da_sistemare else "")
        return True

    # Articolo che non viene dallo scanner (un gioco con piu' pezzi).
    if (article.quantity or 1) - (article.quantity_sold or 0) <= 1:
        return False
    article.quantity = (article.quantity or 1) - 1
    _stacca_da_vinted(article)
    db.commit()
    restano = (article.quantity or 1) - (article.quantity_sold or 0)
    if article.cardtrader_product_id:
        try:
            from utils import cardtrader_client as ct
            ct.update_product(article.cardtrader_product_id, quantity=restano)
        except Exception as exc:  # noqa: BLE001 — la vendita e' gia' avvenuta
            LOGGER.warning("Articolo %s: quantita' non aggiornata su CardTrader: %s", article.id, exc)
    if article.ebay_listing_id:
        try:
            from utils import article_ebay
            article_ebay.publish(db, article)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            LOGGER.warning("Articolo %s: quantita' non aggiornata su eBay: %s", article.id, exc)
    LOGGER.info("Articolo %s: venduto 1 pezzo su Vinted, ne restano %s", article.id, restano)
    return True


def _venduto_su_vinted(db: Session, article: Article) -> None:
    """Venduto su Vinted: venduto anche sul sito, e la carta collegata (se
    e' una carta dello scanner) via da CardTrader ed eBay. Se di pezzi ce
    n'erano di piu', ne scende uno e basta (_venduto_un_pezzo)."""
    if _venduto_un_pezzo(db, article):
        return
    article.status = ArticleStatus.SOLD
    article.vinted_status = VintedStatus.SOLD
    if not article.sold_at:
        article.sold_at = datetime.now(_dt.UTC)
    db.commit()
    from utils.cardtrader_sync import auto_unpublish_on_sold
    auto_unpublish_on_sold(db, article, "vinted")


def _apply_item_to_article(
    db: Session,
    item: VintedItem,
    user_id: int,
) -> tuple[Optional[Article], str]:
    """Ritorna (article, op) dove op = 'created' | 'updated' | 'skipped'
    | 'card_skipped' (carta nuova, non importata: article e' None)."""
    existing = (
        db.query(Article)
        .filter(Article.vinted_item_id == item.item_id)
        .first()
    )

    # Auto-detect categoria via keyword nel titolo/descrizione/branch
    target_category_id: Optional[int] = None
    detected_slug = _detect_category_slug(
        item.title, item.description, item.catalog_branch_title, item.brand,
    )
    if existing is None and detected_slug in CARD_SLUGS:
        # Una carta nuova non diventa articolo, ma puo' essere una carta del
        # sito copiata su Vinted: se il titolo e' quello che generiamo noi,
        # la si aggancia e da qui in poi si segue (venduta → ritirata).
        existing = _carta_del_sito(db, item)
        if existing is None:
            return None, "card_skipped"
        existing.vinted_item_id = item.item_id
        LOGGER.info("Annuncio Vinted %s agganciato all'articolo %s (titolo carta)", item.item_id, existing.id)
    if detected_slug:
        target_category_id = _resolve_category_id(db, detected_slug)

    now = datetime.now(_dt.UTC)
    price = Decimal(str(item.price)) if item.price else Decimal("0")

    if existing is not None:
        # Update soft: prezzo + sync time + descrizione/categoria SE prima
        # erano vuote (popola dati mancanti senza sovrascrivere edit admin).
        changed = False
        if existing.vinted_price != price:
            existing.vinted_price = price
            changed = True
        if existing.vinted_url != item.url:
            existing.vinted_url = item.url
            changed = True
        new_status = (
            VintedStatus.SOLD if (item.status or "").lower() == "sold"
            else VintedStatus.LISTED
        )
        if existing.status == ArticleStatus.SOLD and existing.vinted_status == VintedStatus.SOLD:
            # Venduto altrove e segnato venduto anche qui: l'annuncio ancora
            # online su Vinted non lo rimette in vendita.
            if new_status == VintedStatus.SOLD:
                # ...e se su Vinted risulta venduto, non c'e' piu' da toglierlo.
                from utils import vinted_da_togliere
                changed = vinted_da_togliere.togli(existing) or changed
            new_status = VintedStatus.SOLD
        if existing.vinted_status != new_status:
            existing.vinted_status = new_status
            changed = True
        if new_status == VintedStatus.SOLD and existing.status == ArticleStatus.PUBLISHED:
            _venduto_su_vinted(db, existing)
            return existing, "updated"
        if (not existing.description) and item.description:
            existing.description = item.description
            changed = True
        if existing.category_id is None and target_category_id is not None:
            existing.category_id = target_category_id
            changed = True
        existing.vinted_synced_at = now
        if changed:
            db.commit()
            db.refresh(existing)
            return existing, "updated"
        return existing, "skipped"

    # Nuovo articolo: pubblicato direttamente (sync Vinted = catalogo live)
    sold_on_vinted = (item.status or "").lower() == "sold"
    article = Article(
        user_id=user_id,
        title=item.title or f"Vinted #{item.item_id}",
        description=item.description,
        price=price,
        currency=item.currency or "EUR",
        condition=ArticleCondition.USED,
        status=ArticleStatus.SOLD if sold_on_vinted else ArticleStatus.PUBLISHED,
        quantity=1,
        category_id=target_category_id,
        images=[],
        vinted_item_id=item.item_id,
        vinted_url=item.url,
        vinted_price=price,
        vinted_status=VintedStatus.SOLD if sold_on_vinted else VintedStatus.LISTED,
        vinted_synced_at=now,
        purchase_platform="Vinted",
        published_at=now if not sold_on_vinted else None,
        sold_at=now if sold_on_vinted else None,
    )
    db.add(article)
    db.commit()
    db.refresh(article)

    # Scarica le foto (best-effort, limita a 8 per articolo)
    saved_urls: List[str] = []
    for url in (item.photos or [])[:8]:
        try:
            data = download_photo(url)
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("Download photo failed for %s: %s", url, exc)
            continue
        saved = _save_photo(data, article.id)
        if saved:
            saved_urls.append(saved)

    if saved_urls:
        article.images = saved_urls
        db.commit()
        db.refresh(article)

    # Avviso "nuovo arrivo" agli iscritti (best-effort, dopo le foto cosi'
    # il link nell'email punta a un articolo gia' completo).
    if not sold_on_vinted:
        try:
            from utils.category_alerts import notify_new_article
            notify_new_article(db, article)
        except Exception:  # noqa: BLE001
            LOGGER.exception("Notifica nuovo arrivo fallita per %s", article.id)
    try:
        _avvisa_doppioni(db, article)
    except Exception:  # noqa: BLE001
        LOGGER.exception("Controllo doppioni fallito per %s", article.id)

    return article, "created"


def persist_items(
    db: Session,
    items: "Iterable[VintedItem]",
    triggered_by: str = "cron",
    update_last_run: bool = True,
) -> VintedSyncLog:
    """Pipeline di sola persistenza: prende un iterable di VintedItem già
    fetchati (da dove vuole il chiamante: server-side Playwright, client
    remoto via POST /api/vinted/import, fixture di test, ecc.) e li
    riversa nel DB applicando filtri, auto-detect categoria e upsert.

    Scrive un record in vinted_sync_logs e lo restituisce.

    triggered_by: "cron" | "manual" | "remote" | qualsiasi tag custom.
    update_last_run: se True aggiorna settings.last_run_at al termine.
    """
    log = VintedSyncLog(
        started_at=datetime.now(_dt.UTC),
        triggered_by=triggered_by,
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    fetched = 0
    imported = 0
    updated = 0
    skipped = 0
    cards_skipped = 0

    try:
        owner_user_id = _admin_user_id(db)
        for item in items:
            fetched += 1
            try:
                _, op = _apply_item_to_article(db, item, owner_user_id)
            except Exception:  # noqa: BLE001
                LOGGER.exception("Errore importando item %s", item.item_id)
                skipped += 1
                continue
            try:
                registra_preferiti(db, item)
            except Exception:  # noqa: BLE001 — i preferiti sono un di piu'
                db.rollback()
                LOGGER.warning("Preferiti non registrati per l'item %s", item.item_id)
            if op == "created":
                imported += 1
            elif op == "updated":
                updated += 1
            else:
                skipped += 1
                if op == "card_skipped":
                    cards_skipped += 1
        if cards_skipped:
            LOGGER.info("Carte nuove non importate (canale carte separato): %d",
                        cards_skipped)

        if update_last_run:
            settings = db.query(VintedSettings).order_by(VintedSettings.id.asc()).first()
            if settings is not None:
                settings.last_run_at = datetime.now(_dt.UTC)
                db.commit()
    except Exception as exc:  # noqa: BLE001
        log.error_message = f"Errore inatteso: {exc}"
        LOGGER.exception("persist_items inattesa")
    finally:
        log.finished_at = datetime.now(_dt.UTC)
        log.items_fetched = fetched
        log.items_imported = imported
        log.items_updated = updated
        log.items_skipped = skipped
        db.commit()
        db.refresh(log)

    return log


PREFERITI = "vinted_preferiti"
GIORNI_STORIA_PREFERITI = 60


def registra_preferiti(db: Session, item: VintedItem, oggi: Optional[str] = None) -> None:
    """Quante persone hanno l'annuncio nei preferiti, con lo storico
    giornaliero (ultimi 60 giorni) per vedere come cambia: in
    article_metadata["vinted_preferiti"] = {"n": 3, "storia": {"2026-12-10": 3}}.
    Vale anche per le carte (articoli dello scanner su Vinted), che l'import
    salta."""
    if item.favourite_count is None:
        return
    article = db.query(Article).filter(Article.vinted_item_id == item.item_id).first()
    if article is None:
        return
    oggi = oggi or datetime.now(_dt.UTC).date().isoformat()
    meta = dict(article.article_metadata or {})
    pref = dict(meta.get(PREFERITI) or {})
    storia = dict(pref.get("storia") or {})
    storia[oggi] = item.favourite_count
    limite = (datetime.fromisoformat(oggi) - timedelta(days=GIORNI_STORIA_PREFERITI)).date().isoformat()
    storia = {g: n for g, n in storia.items() if g >= limite}
    if pref.get("n") == item.favourite_count and storia == pref.get("storia"):
        return
    meta[PREFERITI] = {"n": item.favourite_count, "storia": storia}
    article.article_metadata = meta  # nuovo dict: SQLAlchemy vede il cambio del JSON
    db.commit()


def run_sync(db: Session, triggered_by: str = "cron") -> VintedSyncLog:
    """Esegue la sync server-side (Playwright headless) e ritorna il log.

    Wrapper: fa il fetch via vinted_client + delega la persistenza a
    persist_items(). Se sei su un IP datacenter dove Cloudflare blocca
    Playwright, vedi `scripts/sync_from_local.py` e l'endpoint
    POST /api/vinted/import per la pipeline "fetch da Mac → push al server".

    La sync fa SOLO insert/update: gli articoli spariti da Vinted vengono
    archiviati a parte, vedi `reconcile_candidates()` / `archive_missing_items()`
    e `POST /api/vinted/reconcile`. Il motivo e' che la conferma del 404 va
    fatta da un IP residenziale, quindi non puo' partire dal server.
    """
    settings = db.query(VintedSettings).order_by(VintedSettings.id.asc()).first()
    if settings is None or not settings.enabled:
        log = VintedSyncLog(
            started_at=datetime.now(_dt.UTC),
            finished_at=datetime.now(_dt.UTC),
            triggered_by=triggered_by,
            error_message="Sync Vinted disabilitata o non configurata",
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return log

    try:
        items_iter = list(fetch_user_items(settings.vinted_user_id))
    except VintedClientError as exc:
        log = VintedSyncLog(
            started_at=datetime.now(_dt.UTC),
            finished_at=datetime.now(_dt.UTC),
            triggered_by=triggered_by,
            error_message=f"Client Vinted: {exc}",
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        LOGGER.error("Vinted sync fallita: %s", exc)
        return log

    return persist_items(db, items_iter, triggered_by=triggered_by)


# ----------------------------- Riconciliazione -----------------------------
# Un item che sparisce da Vinted (venduto e rimosso, o delistato) resta
# altrimenti PUBLISHED sul sito per sempre: persist_items() fa solo upsert.
# La rimozione e' volutamente a DUE gate indipendenti, perche' uno scroll
# parziale del profilo (CF, rate-limit, rete) non deve svuotare il catalogo:
#
#   gate 1 (client) — l'item non compare nel fetch E `verify_items_missing`
#                     conferma 404/410 navigando su /items/{id}
#   gate 2 (server) — l'articolo non e' stato toccato dall'ultimo import
#                     (vinted_synced_at piu' vecchio del suo started_at)
#
# In piu' `reconcile_candidates()` si rifiuta di produrre candidati se il
# fetch corrente e' anomalmente piccolo rispetto alle run recenti.

# Sotto questo numero di item visti non si riconcilia mai: un fetch cosi'
# piccolo e' quasi certamente una run degenere, non un profilo svuotato.
RECONCILE_MIN_SEEN = 10

# Il fetch corrente deve valere almeno questa frazione della miglior run
# recente, altrimenti e' parziale e i "mancanti" sono falsi positivi.
RECONCILE_MIN_RATIO = 0.7

# Quante run guardare indietro per stabilire il riferimento.
RECONCILE_REFERENCE_RUNS = 5

# Tetto ai candidati per run: ogni verifica e' una navigazione Playwright
# (~1s + restart browser ogni 8), il resto slitta alla run successiva.
RECONCILE_MAX_CANDIDATES = 150


def _as_naive_utc(value: Optional[datetime]) -> Optional[datetime]:
    """SQLite restituisce datetime naive, il codice ne crea di aware:
    normalizza a naive-UTC cosi' i confronti non esplodono."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value
    return value.astimezone(_dt.UTC).replace(tzinfo=None)


def _reference_fetch_size(db: Session, exclude_log_id: Optional[int] = None) -> int:
    """Miglior `items_fetched` fra le ultime run andate a buon fine.

    Usato come metro per capire se il fetch corrente e' parziale. NON si
    confronta col numero di articoli a DB: un arretrato di articoli orfani
    abbasserebbe la copertura in modo permanente, bloccando per sempre la
    riconciliazione che serve proprio a smaltirlo.
    """
    q = (
        db.query(VintedSyncLog)
        .filter(VintedSyncLog.error_message.is_(None))
        .filter(VintedSyncLog.items_fetched > 0)
    )
    if exclude_log_id is not None:
        q = q.filter(VintedSyncLog.id != exclude_log_id)
    recent = q.order_by(VintedSyncLog.started_at.desc()).limit(RECONCILE_REFERENCE_RUNS).all()
    return max((r.items_fetched or 0) for r in recent) if recent else 0


def reconcile_candidates(
    db: Session,
    seen_item_ids: Iterable[int],
    exclude_log_id: Optional[int] = None,
) -> tuple[List[int], Optional[str]]:
    """Articoli PUBLISHED/LISTED il cui item non compare nel fetch corrente.

    Ritorna (candidati, motivo_skip). Se motivo_skip non e' None la lista e'
    vuota e il chiamante NON deve rimuovere nulla.

    Sono solo *candidati*: vanno confermati con `verify_items_missing()`
    lato client (dal Mac: da un IP datacenter Cloudflare risponde challenge
    e ogni item sembrerebbe sparito).
    """
    seen = {int(i) for i in seen_item_ids}

    if len(seen) < RECONCILE_MIN_SEEN:
        return [], (
            f"fetch troppo piccolo ({len(seen)} item < {RECONCILE_MIN_SEEN})"
        )

    reference = _reference_fetch_size(db, exclude_log_id=exclude_log_id)
    if reference and len(seen) < RECONCILE_MIN_RATIO * reference:
        return [], (
            f"fetch parziale: {len(seen)} item contro un riferimento di "
            f"{reference} (soglia {RECONCILE_MIN_RATIO:.0%})"
        )

    rows = (
        db.query(Article.vinted_item_id)
        .filter(Article.vinted_item_id.isnot(None))
        .filter(Article.status == ArticleStatus.PUBLISHED)
        .filter(Article.vinted_status == VintedStatus.LISTED)
        .all()
    )
    candidates = sorted({int(r[0]) for r in rows} - seen)

    if len(candidates) > RECONCILE_MAX_CANDIDATES:
        LOGGER.info(
            "Riconciliazione: %d candidati, ne verifico %d (il resto alla "
            "prossima run)", len(candidates), RECONCILE_MAX_CANDIDATES,
        )
        candidates = candidates[:RECONCILE_MAX_CANDIDATES]

    return candidates, None


def archive_missing_items(
    db: Session,
    missing_item_ids: Iterable[int],
    triggered_by: str = "reconcile",
    sold_item_ids: Optional[Iterable[int]] = None,
) -> VintedSyncLog:
    """Toglie dal catalogo gli articoli che su Vinted non sono piu' in vendita.

    Due esiti distinti, perche' le due cose non si equivalgono:
      - `missing_item_ids` → ARCHIVED (annuncio rimosso: 404 su Vinted)
      - `sold_item_ids`    → SOLD     (annuncio ancora online, venduto)

    Il venduto e' il caso che sfuggiva: sparisce dal guardaroba, quindi
    l'import non lo rivede e non puo' marcarlo, ma la sua pagina resta
    viva, quindi per un controllo basato solo sul 404 "non e' sparito".
    Risultato: restava PUBLISHED per sempre.

    Non cancella niente: entrambi gli stati tolgono l'articolo dalla
    vetrina (che interroga status=PUBLISHED) e dagli ordinabili, ma
    preservano foto, storico e i riferimenti da order_items.

    Gate server-side: si agisce solo se `vinted_synced_at` e' anteriore
    all'inizio dell'ultimo import. Se l'import appena concluso ha toccato
    l'articolo, l'item e' vivo su Vinted e la richiesta viene rifiutata,
    qualunque cosa dica il client.
    """
    log = VintedSyncLog(
        started_at=datetime.now(_dt.UTC),
        triggered_by=triggered_by,
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    archived: List[int] = []
    sold: List[int] = []
    rejected: List[int] = []

    try:
        # item_id → stato da applicare. Se un id arriva in entrambe le
        # liste vince "missing": e' il piu' conservativo dei due, toglie
        # l'articolo senza inventare una vendita che non sappiamo esserci.
        piano: dict[int, str] = {}
        for i in (sold_item_ids or []):
            piano[int(i)] = "sold"
        for i in missing_item_ids:
            piano[int(i)] = "missing"
        ids = sorted(piano)
        last_import = (
            db.query(VintedSyncLog)
            .filter(VintedSyncLog.id != log.id)
            .filter(VintedSyncLog.items_fetched > 0)
            .order_by(VintedSyncLog.started_at.desc())
            .first()
        )
        cutoff = _as_naive_utc(last_import.started_at) if last_import else None

        for item_id in ids:
            article = (
                db.query(Article)
                .filter(Article.vinted_item_id == item_id)
                .first()
            )
            if article is None or article.status != ArticleStatus.PUBLISHED:
                rejected.append(item_id)
                continue

            synced = _as_naive_utc(article.vinted_synced_at)
            if cutoff is not None and synced is not None and synced >= cutoff:
                # Visto nell'ultimo import: vivo su Vinted, non si tocca.
                LOGGER.warning(
                    "Riconciliazione: rifiuto item %s, sincronizzato a %s "
                    "(>= inizio ultimo import %s)", item_id, synced, cutoff,
                )
                rejected.append(item_id)
                continue

            if piano[item_id] == "sold":
                _venduto_su_vinted(db, article)
                sold.append(item_id)
                LOGGER.info(
                    "Articolo %s (Vinted item %s) marcato SOLD: venduto su Vinted",
                    article.id, item_id,
                )
            else:
                from utils.card_listing import is_collection_article
                if is_collection_article(db, article):
                    # Carta nata sul sito e copiata su Vinted: tolta da Vinted
                    # resta in vendita qui, si stacca solo l'annuncio.
                    article.vinted_status = VintedStatus.NOT_LISTED
                    article.vinted_item_id = None
                    db.commit()
                    LOGGER.info("Articolo %s: annuncio Vinted %s tolto, resta sul sito",
                                article.id, item_id)
                    continue
                article.status = ArticleStatus.ARCHIVED
                article.vinted_status = VintedStatus.NOT_LISTED
                db.commit()
                archived.append(item_id)
                LOGGER.info(
                    "Archiviato articolo %s (Vinted item %s): annuncio rimosso",
                    article.id, item_id,
                )

        if rejected:
            log.error_message = (
                f"{len(rejected)} item rifiutati dal gate server-side: "
                f"{rejected[:20]}"
            )
    except Exception as exc:  # noqa: BLE001
        log.error_message = f"Errore inatteso: {exc}"
        LOGGER.exception("archive_missing_items inattesa")
    finally:
        log.finished_at = datetime.now(_dt.UTC)
        log.items_archived = len(archived)
        # I venduti finiscono in items_updated: non sono archiviati, ma
        # nemmeno "saltati". Il log distingue cosi' le due colonne.
        log.items_updated = len(sold)
        log.items_skipped = len(rejected)
        db.commit()
        db.refresh(log)

    return log
