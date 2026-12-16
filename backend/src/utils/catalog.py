"""
Catalogo pubblico: ricerca, filtri e conteggi lato server.

Prima la home scaricava tutto il catalogo e filtrava nel browser: con 321
articoli erano ~650 KB, con qualche migliaio la pagina diventava pesante.
Ora il browser chiede una pagina alla volta e i conteggi dei filtri
("Carte 236") arrivano gia' fatti.

Le regole sono quelle che stavano in CatalogSection.tsx, per non cambiare
cosa vede chi cerca:
  - la ricerca e' "contiene", senza maiuscole, su titolo, descrizione,
    marca, modello, nomi di categoria e numero della carta; un numero di
    carta ("005/025", "223/197", "223") trova la carta anche scritto con o
    senza gli zeri davanti (vedi numero_cercato);
  - il conteggio di un'opzione applica tutti gli ALTRI filtri piu' quella
    opzione (il classico facet count: "Pokemon (3)").

Per filtrare servono poche colonne, lette per tutti gli articoli pubblicati;
gli articoli completi si caricano solo per la pagina richiesta.
"""
import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from sqlalchemy import asc, desc
from sqlalchemy.orm import Session

from models.db import Article, ArticleStatus, Category

SORT = ("recent", "price_asc", "price_desc", "title")


@dataclass
class Filtri:
    search: str = ""
    category: Optional[str] = None      # slug top-level
    subcategory: Optional[str] = None   # slug sottocategoria
    condition: Optional[str] = None
    brand: Optional[str] = None
    min_price: Optional[Decimal] = None
    max_price: Optional[Decimal] = None
    # Solo carte: espansione, condizione (Near Mint...), lingua (it, en...),
    # prima edizione, reverse
    espansione: Optional[str] = None
    condizione_carta: Optional[str] = None
    lingua: Optional[str] = None
    prima_edizione: bool = False
    reverse: bool = False


@dataclass
class _Riga:
    id: int
    price: Decimal
    condition: str
    brand: Optional[str]
    top: Optional[str]          # slug top-level
    top_name: Optional[str]
    sub: Optional[str]          # slug sottocategoria (None se solo top)
    sub_name: Optional[str]
    testo: str = field(repr=False, default="")
    title: str = ""
    espansione: Optional[str] = None
    condizione_carta: Optional[str] = None
    lingua: Optional[str] = None
    prima_edizione: bool = False
    reverse: bool = False
    numero: Optional[str] = None        # card_number, per la ricerca per numero


# Un numero di carta come lo scrive chi cerca: "005/025", "223/197", "223",
# "#4", "TG05/TG30", "SV049". Lettere davanti (al massimo 4) e una dopo.
_NUMERO = re.compile(r"^#?\s*([a-z]{0,4}\d{1,4}[a-z]?)\s*(?:/\s*([a-z]{0,4}\d{1,4}))?$", re.IGNORECASE)


def _parte(p: str) -> str:
    """"005" → "5", "TG05" → "tg5": gli zeri davanti non contano."""
    return re.sub(r"(?<![0-9])0+(?=[0-9])", "", p.strip().lower())


def numero_cercato(search: str) -> Optional[Tuple[str, Optional[str]]]:
    """La ricerca e' un numero di carta? (numero, totale) normalizzati,
    il totale None se non c'e' ("223" → ("223", None))."""
    m = _NUMERO.match((search or "").strip())
    if not m:
        return None
    return _parte(m.group(1)), (_parte(m.group(2)) if m.group(2) else None)


def numero_corrisponde(card_number: Optional[str], cercato: Tuple[str, Optional[str]]) -> bool:
    """"5/25" corrisponde a "005/025" e a "005"; "223/197" a "223"."""
    if not card_number:
        return False
    pezzi = card_number.split("/", 1)
    numero, totale = _parte(pezzi[0]), (_parte(pezzi[1]) if len(pezzi) > 1 else None)
    if numero != cercato[0]:
        return False
    return cercato[1] is None or totale is None or totale == cercato[1]


def _righe(db: Session) -> List[_Riga]:
    cat = {c.id: c for c in db.query(Category).all()}
    q = (db.query(Article.id, Article.title, Article.description, Article.brand, Article.model,
                  Article.condition, Article.price, Article.category_id, Article.card_collection,
                  Article.card_condition, Article.card_language, Article.card_first_edition,
                  Article.card_reverse, Article.card_number)
         .filter(Article.status == ArticleStatus.PUBLISHED, Article.reserved_order_id.is_(None))
         .order_by(asc(Article.display_order), desc(Article.created_at)))
    righe = []
    for (id_, title, descr, brand, model, cond, price, cat_id, espansione, cond_carta, lingua,
         prima, rev, numero) in q.all():
        c = cat.get(cat_id)
        padre = cat.get(c.parent_id) if c is not None and c.parent_id else None
        top, sub = (padre, c) if padre is not None else (c, None)
        testo = " ".join(x for x in (title, descr, brand, model, numero,
                                     c.name if c else None, padre.name if padre else None) if x).lower()
        righe.append(_Riga(
            id=id_, price=Decimal(str(price or 0)), condition=getattr(cond, "value", cond),
            brand=brand, top=top.slug if top else None, top_name=top.name if top else None,
            sub=sub.slug if sub else None, sub_name=sub.name if sub else None,
            testo=testo, title=title or "",
            espansione=(espansione or "").strip() or None, condizione_carta=cond_carta or None,
            lingua=(lingua or "").strip().lower() or None, prima_edizione=bool(prima), reverse=bool(rev),
            numero=numero,
        ))
    return righe


def _cerca_testo(r: _Riga, search: str) -> bool:
    if search.lower() in r.testo:
        return True
    cercato = numero_cercato(search)
    return cercato is not None and numero_corrisponde(r.numero, cercato)


def _passa(r: _Riga, f: Filtri, escludi: Optional[str] = None) -> bool:
    """Tutti i filtri, tranne la dimensione `escludi` (per i conteggi)."""
    if escludi != "search" and f.search.strip() and not _cerca_testo(r, f.search.strip()):
        return False
    if escludi != "category" and f.category and r.top != f.category:
        return False
    if escludi != "subcategory" and f.subcategory and r.sub != f.subcategory:
        return False
    if escludi != "condition" and f.condition and r.condition != f.condition:
        return False
    if escludi != "brand" and f.brand and r.brand != f.brand:
        return False
    if escludi != "espansione" and f.espansione and r.espansione != f.espansione:
        return False
    if escludi != "condizione_carta" and f.condizione_carta and r.condizione_carta != f.condizione_carta:
        return False
    if escludi != "lingua" and f.lingua and r.lingua != f.lingua:
        return False
    if escludi != "prima_edizione" and f.prima_edizione and not r.prima_edizione:
        return False
    if escludi != "reverse" and f.reverse and not r.reverse:
        return False
    if escludi != "price":
        if f.min_price is not None and r.price < f.min_price:
            return False
        if f.max_price is not None and r.price > f.max_price:
            return False
    return True


def _conta(righe: List[_Riga], f: Filtri, dim: str, chiave) -> Tuple[Dict[str, int], int]:
    """Conteggi per opzione della dimensione `dim` e totale ("Tutte")."""
    conti: Dict[str, int] = {}
    totale = 0
    for r in righe:
        if not _passa(r, f, escludi=dim):
            continue
        totale += 1
        k = chiave(r)
        if k:
            conti[k] = conti.get(k, 0) + 1
    return conti, totale


def cerca(db: Session, f: Filtri, sort: str = "recent", skip: int = 0, limit: int = 24) -> dict:
    righe = _righe(db)
    trovate = [r for r in righe if _passa(r, f)]
    if sort == "price_asc":
        trovate.sort(key=lambda r: r.price)
    elif sort == "price_desc":
        trovate.sort(key=lambda r: r.price, reverse=True)
    elif sort == "title":
        trovate.sort(key=lambda r: r.title.lower())

    # Nomi delle opzioni: da tutto il catalogo, come prima (un'opzione a 0
    # resta visibile, spenta, invece di sparire).
    nomi_cat = {r.top: r.top_name for r in righe if r.top}
    cat_conti, cat_tot = _conta(righe, f, "category", lambda r: r.top)
    cond_conti, cond_tot = _conta(righe, f, "condition", lambda r: r.condition)
    brand_conti, brand_tot = _conta(righe, f, "brand", lambda r: r.brand)
    sub_conti: Dict[str, int] = {}
    sub_nomi: Dict[str, str] = {}
    sub_tot = 0
    if f.category:
        sub_nomi = {r.sub: r.sub_name for r in righe if r.top == f.category and r.sub}
        sub_conti, sub_tot = _conta(righe, f, "subcategory", lambda r: r.sub)
    prezzi = [r.price for r in righe]
    # Filtri delle carte: solo guardando le carte (non hanno senso altrove).
    carte: dict = {}
    if f.category == "carte":
        esp, _ = _conta(righe, f, "espansione", lambda r: r.espansione)
        cond_c, _ = _conta(righe, f, "condizione_carta", lambda r: r.condizione_carta)
        ling, _ = _conta(righe, f, "lingua", lambda r: r.lingua)
        prime, _ = _conta(righe, f, "prima_edizione", lambda r: "si" if r.prima_edizione else None)
        rev, _ = _conta(righe, f, "reverse", lambda r: "si" if r.reverse else None)
        carte = {
            "espansioni": dict(sorted(esp.items(), key=lambda x: x[0].lower())),
            "condizioni": cond_c,
            "lingue": dict(sorted(ling.items(), key=lambda x: -x[1])),
            "prima_edizione": prime.get("si", 0),
            "reverse": rev.get("si", 0),
        }

    pagina = trovate[skip:skip + limit]
    per_id = {a.id: a for a in db.query(Article).filter(Article.id.in_([r.id for r in pagina])).all()}
    return {
        "items": [per_id[r.id] for r in pagina if r.id in per_id],
        "total": len(trovate),
        "facets": {
            "categories": {s: {"name": nomi_cat[s], "count": cat_conti.get(s, 0)} for s in sorted(nomi_cat)},
            "total_all_categories": cat_tot,
            "subcategories": {s: {"name": sub_nomi[s], "count": sub_conti.get(s, 0)} for s in sorted(sub_nomi)},
            "total_all_subcategories": sub_tot,
            "conditions": {c: cond_conti.get(c, 0) for c in sorted({r.condition for r in righe})},
            "total_all_conditions": cond_tot,
            "brands": {b: n for b, n in sorted(brand_conti.items(), key=lambda x: -x[1])[:8]},
            "total_all_brands": brand_tot,
            "carte": carte,
            "price_min": int(min(prezzi)) if prezzi else 0,
            "price_max": int(-(-max(prezzi) // 1)) if prezzi else 0,
        },
    }
