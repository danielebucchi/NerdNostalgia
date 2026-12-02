"""
Carte Yu-Gi-Oh! in vendita collegate a CardTrader dal codice stampato nel
titolo, es. "Gladiatore bestia murmillo glas-it019 gladiator's assault".

Il codice e' sigla del set + lingua + numero (GLAS-IT019). Su CardTrader la
sigla e' il codice dell'espansione (glas) e il numero il collector_number
("019"); le versioni piu' rare dello stesso numero hanno un suffisso
("017ul") e la rarita' nel campo version ("Ultimate Rare"). Le stampe in
lingue diverse sono lo stesso blueprint.

Come per i Pokémon (price_guide.abbina_articoli) il blueprint va
sull'articolo, con il segno CHIAVE_ABBINATO; nel dubbio non si collega.
"""
import logging
import re
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from utils import cardtrader_client as ct

LOGGER = logging.getLogger("abbina_yugioh")

GIOCO_YUGIOH = 4
CODICE = re.compile(r"\b([a-z0-9]{2,5})-(?:it|en|de|fr|sp|pt|e|i)?(\d{3})\b", re.IGNORECASE)
RARITA = ("ultimate rare", "secret rare", "ultra rare", "super rare", "starlight rare", "ghost rare",
          "collector's rare", "quarter century secret rare", "prismatic secret rare", "gold rare",
          "platinum rare", "mosaic rare", "starfoil rare", "shatterfoil rare", "rare", "common")


def codice(titolo: str) -> Optional[tuple]:
    """("glas", "019") dal titolo, se c'e' un codice stampato."""
    m = CODICE.search(titolo or "")
    return (m.group(1).lower(), m.group(2)) if m else None


def scegli(blueprint: List[dict], numero: str, titolo: str) -> Optional[int]:
    """Il blueprint di quel numero; se ce ne sono piu' versioni, quella la
    cui rarita' compare nel titolo. None se resta il dubbio."""
    stesso = [b for b in blueprint
              if re.fullmatch(rf"0*{int(numero)}[a-z]*",
                              str((b.get("fixed_properties") or {}).get("collector_number") or "").lower())]
    if len(stesso) == 1:
        return stesso[0]["id"]
    testo = (titolo or "").lower()
    for rarita in RARITA:  # dalla piu' specifica: "super rare" prima di "rare"
        if rarita in testo:
            con = [b for b in stesso if (b.get("version") or "").lower() == rarita]
            return con[0]["id"] if len(con) == 1 else None
    # Senza rarita' nel titolo: la stampa base (numero senza suffisso), se e' una.
    base = [b for b in stesso if re.fullmatch(r"\d+", str(b["fixed_properties"]["collector_number"]))]
    return base[0]["id"] if len(base) == 1 else None


def abbina_articoli(db: Session) -> int:
    """Torna quanti articoli ha collegato."""
    from models.db import Article, ArticleStatus, Category, PersonalCard
    from utils.price_guide import CHIAVE_ABBINATO
    if not ct.is_configured():
        return 0
    collegati = {i for (i,) in db.query(PersonalCard.article_id)
                 .filter(PersonalCard.cardtrader_blueprint_id.isnot(None), PersonalCard.article_id.isnot(None))}
    articoli = (db.query(Article).join(Category, Category.id == Article.category_id)
                .filter(Category.slug == "yu-gi-oh", Article.status == ArticleStatus.PUBLISHED,
                        Article.cardtrader_blueprint_id.is_(None)).all())
    articoli = [a for a in articoli if a.id not in collegati and codice(a.title)]
    if not articoli:
        return 0
    espansioni: Dict[str, int] = {}
    for e in ct.expansions_cached():
        if e.get("game_id") == GIOCO_YUGIOH and e.get("code"):
            espansioni.setdefault(e["code"].lower(), e["id"])
    nuovi = 0
    for a in articoli:
        sigla, numero = codice(a.title)
        if sigla not in espansioni:
            continue
        try:
            bp = scegli(ct.blueprints_cached(espansioni[sigla]), numero, a.title)
        except ct.CardTraderError as exc:
            LOGGER.info("Yu-Gi-Oh!: blueprint di %s non letti (%s)", sigla, exc)
            continue
        if bp is None:
            LOGGER.info("Yu-Gi-Oh!: articolo %s (%s-%s) non abbinato, versione incerta", a.id, sigla, numero)
            continue
        a.cardtrader_blueprint_id = bp
        a.article_metadata = {**(a.article_metadata or {}), CHIAVE_ABBINATO: True}
        nuovi += 1
        LOGGER.warning("Yu-Gi-Oh!: articolo %s collegato al blueprint %s dal codice %s-%s", a.id, bp, sigla, numero)
    db.commit()
    return nuovi
