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

Le copie della stessa carta (stessa carta CardTrader, in qualunque
condizione, lingua e versione) si vedono come una scheda sola,
con le varianti fra cui scegliere; dietro restano articoli separati, ognuno
col suo prezzo, e si compra il singolo articolo. Il totale e i conteggi dei
filtri contano le schede.
"""
import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from sqlalchemy import asc, desc
from sqlalchemy.orm import Session

from models.db import Article, ArticleStatus, Category, PersonalCard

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
    blueprint: Optional[int] = None
    gruppo: str = ""                    # le copie della stessa carta hanno lo stesso


# Ordine delle condizioni nel selettore: dalla migliore.
ORDINE_CONDIZIONI = {c: i for i, c in enumerate(
    ("Mint", "Near Mint", "Slightly Played", "Moderately Played", "Played", "Poor"))}


def chiave_gruppo(id_: int, blueprint: Optional[int]) -> str:
    """Le copie della stessa carta: un gruppo, in qualunque condizione,
    lingua e versione (reverse, prima edizione). Su CardTrader sono
    proprieta' della copia: la carta e' la stessa. Senza blueprint ogni
    articolo fa gruppo a se'."""
    return f"bp:{blueprint}" if blueprint else f"id:{id_}"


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
    # La carta della collezione (scanner) ha blueprint, condizione e lingua
    # anche quando l'articolo non li riporta.
    q = (db.query(Article.id, Article.title, Article.description, Article.brand, Article.model,
                  Article.condition, Article.price, Article.category_id, Article.card_collection,
                  Article.card_condition, Article.card_language, Article.card_first_edition,
                  Article.card_reverse, Article.card_number, Article.cardtrader_blueprint_id,
                  PersonalCard.cardtrader_blueprint_id, PersonalCard.condition, PersonalCard.language,
                  PersonalCard.reverse, PersonalCard.first_edition)
         .outerjoin(PersonalCard, PersonalCard.article_id == Article.id)
         .filter(Article.status == ArticleStatus.PUBLISHED, Article.reserved_order_id.is_(None))
         .order_by(asc(Article.display_order), desc(Article.created_at)))
    righe = []
    visti = set()
    for (id_, title, descr, brand, model, cond, price, cat_id, espansione, cond_carta, lingua,
         prima, rev, numero, bp_art, bp_carta, cond_pc, lingua_pc, rev_pc, prima_pc) in q.all():
        if id_ in visti:
            continue
        visti.add(id_)
        cond_carta = cond_carta or cond_pc
        lingua = lingua or lingua_pc
        rev, prima = bool(rev or rev_pc), bool(prima or prima_pc)
        blueprint = bp_carta or bp_art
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
            numero=numero, blueprint=blueprint,
            gruppo=chiave_gruppo(id_, blueprint),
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
    """Conteggi per opzione della dimensione `dim` e totale ("Tutte"): schede,
    non articoli (le copie della stessa carta contano una volta)."""
    conti: Dict[str, set] = {}
    totale = set()
    for r in righe:
        if not _passa(r, f, escludi=dim):
            continue
        totale.add(r.gruppo)
        k = chiave(r)
        if k:
            conti.setdefault(k, set()).add(r.gruppo)
    return {k: len(v) for k, v in conti.items()}, len(totale)


def _ordinate(gruppo: List["_Riga"]) -> List["_Riga"]:
    # Dalla condizione migliore; a parita', prima la versione normale e
    # l'italiano.
    return sorted(gruppo, key=lambda r: (ORDINE_CONDIZIONI.get(r.condizione_carta or "", 99),
                                         r.prima_edizione, r.reverse, r.lingua != "it", r.price, r.id))


def _variante(a: Article, r: "_Riga") -> dict:
    return {"id": a.id, "title": a.title, "price": float(a.price or 0),
            "condition": r.condizione_carta, "language": r.lingua,
            "reverse": r.reverse, "first_edition": r.prima_edizione}


def varianti(db: Session, article: Article) -> List[dict]:
    """Le copie in vendita dello stesso gruppo dell'articolo (lui compreso),
    dalla condizione migliore: il selettore della pagina. Vuota se e' solo."""
    righe = [r for r in _righe(db)]
    mia = next((r for r in righe if r.id == article.id), None)
    if mia is None or mia.gruppo.startswith("id:"):
        return []
    gruppo = [r for r in righe if r.gruppo == mia.gruppo]
    if len(gruppo) < 2:
        return []
    per_id = {a.id: a for a in db.query(Article).filter(Article.id.in_([r.id for r in gruppo])).all()}
    return [_variante(per_id[r.id], r) for r in _ordinate(gruppo) if r.id in per_id]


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

    # Una scheda per gruppo: la prima nell'ordine scelto (la piu' recente, o
    # la piu' economica...), con tutte le copie che passano i filtri.
    gruppi: Dict[str, List[_Riga]] = {}
    for r in trovate:
        gruppi.setdefault(r.gruppo, []).append(r)
    schede = list(gruppi.values())
    pagina = schede[skip:skip + limit]
    ids = [r.id for g in pagina for r in g]
    per_id = {a.id: a for a in db.query(Article).filter(Article.id.in_(ids)).all()} if ids else {}
    return {
        "items": [per_id[g[0].id] for g in pagina if g[0].id in per_id],
        "variants": {g[0].id: [_variante(per_id[r.id], r) for r in _ordinate(g) if r.id in per_id]
                     for g in pagina if len(g) > 1},
        "total": len(schede),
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
