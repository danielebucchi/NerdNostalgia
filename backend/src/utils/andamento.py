"""
Andamento del negozio: cosa si vende, dove, in quanto tempo, e cosa fare.

Riepilogo per la pagina admin "Andamento" e per il riepilogo settimanale
(email + ntfy, lunedi' mattina):
- vendite per settimana e per canale (Vinted, sito, eBay, CardTrader...);
- cosa c'e' in vendita, da quanto, e su quali canali;
- per categoria: quanto vende rispetto a quanto c'e' (sell-through) e in
  quanti giorni;
- consigli concreti, articolo per articolo: rinnovare su Vinted gli annunci
  fermi (Vinted spinge quelli nuovi), mettere su Vinted quello che non c'e'
  (e' da li' che arriva la maggior parte delle vendite), ritoccare il prezzo
  di quello fermo da mesi, le categorie da ricaricare e quelle ferme, le
  foto che mancano, le carte sopra il mercato.

Solo dati gia' nel database. I preferiti Vinted arrivano dalla sync del Mac
(article_metadata["vinted_preferiti"]); le visualizzazioni Vinted le vede
solo il proprietario loggato. Visite e impressioni eBay le raccoglie ogni
notte utils/ebay_traffico (article_metadata["ebay_traffico"]).
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from models.db import Article, ArticleStatus, PersonalCard
from models.db.articles import EbayStatus, VintedStatus
from models.db.orders import Order, OrderItem, OrderStatus

SETTIMANE = 12
GIORNI_RINNOVO_VINTED = 30      # su Vinted da tanto: toglierlo e rimetterlo lo riporta in cima
GIORNI_FERMO = 90               # fermo da mesi: ripensare il prezzo
RIBASSO = Decimal("0.10")       # proposta di ribasso per i fermi
MIN_FOTO = 3
SOPRA_MERCATO = Decimal("1.6")  # carte: prezzo oltre 1,6 volte il minimo CardTrader...
SOPRA_MERCATO_EURO = Decimal("2")  # ...e almeno 2 euro sopra (sulle carte da centesimi il minimo di prezzo gonfia il rapporto)
MAX_PER_CONSIGLIO = 10
MIN_PREFERITI_OFFERTA = 3       # tanti preferiti ma non si vende: offerta a chi l'ha salvato
GIORNI_OFFERTA = 14
EBAY_VISTE_SENZA_VENDITA = 15   # in 30 giorni: lo guardano ma non lo comprano → prezzo/foto
EBAY_POCHE_IMPRESSIONI = 30     # in 30 giorni: eBay non lo mostra → titolo/categoria
GIORNI_SU_EBAY = 30
ORDINI_VENDUTI = (OrderStatus.PAID, OrderStatus.SHIPPED, OrderStatus.COMPLETED)

CANALI = ("vinted", "sito", "ebay", "cardtrader", "altro")


def _adesso() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _lunedi(d: datetime) -> datetime:
    return (d - timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def _da_quando(a: Article) -> Optional[datetime]:
    return a.published_at or a.created_at


def _giorni(da: Optional[datetime], a: datetime) -> Optional[int]:
    return (a - da).days if da else None


def _euro(v) -> float:
    return round(float(v or 0), 2)


def _canali_di_vendita(db: Session) -> Dict[int, str]:
    """articolo → canale su cui si e' venduto, quando lo si sa da altro che
    dagli stati Vinted/eBay dell'articolo: ordini del sito, carte della
    collezione (sold_platform)."""
    canali: Dict[int, str] = {}
    for (article_id,) in (db.query(OrderItem.article_id)
                          .join(Order, Order.id == OrderItem.order_id)
                          .filter(Order.status.in_(ORDINI_VENDUTI), OrderItem.article_id.isnot(None))):
        canali[article_id] = "sito"
    for article_id, piattaforma in (db.query(PersonalCard.article_id, PersonalCard.sold_platform)
                                    .filter(PersonalCard.status == "SOLD", PersonalCard.article_id.isnot(None))):
        if piattaforma:
            canali.setdefault(article_id, piattaforma)
    return canali


def canale(a: Article, noti: Dict[int, str]) -> str:
    if a.vinted_status == VintedStatus.SOLD:
        return "vinted"
    if a.ebay_status == EbayStatus.SOLD:
        return "ebay"
    c = noti.get(a.id)
    return c if c in CANALI else "altro"


def _incasso(a: Article, can: str) -> float:
    if can == "vinted" and a.vinted_price:
        return _euro(a.vinted_price)
    if can == "ebay" and a.ebay_price:
        return _euro(a.ebay_price)
    return _euro(a.price)


def preferiti(a: Article) -> Optional[int]:
    """Preferiti Vinted dell'articolo all'ultima sync (None se mai letti)."""
    n = ((a.article_metadata or {}).get("vinted_preferiti") or {}).get("n")
    return n if isinstance(n, int) else None


def _preferiti_nuovi(a: Article, oggi: datetime, giorni: int = 7) -> int:
    """Quanti preferiti in piu' negli ultimi `giorni` (dallo storico giornaliero)."""
    storia = ((a.article_metadata or {}).get("vinted_preferiti") or {}).get("storia") or {}
    if not storia:
        return 0
    limite = (oggi - timedelta(days=giorni)).date().isoformat()
    prima = [n for g, n in sorted(storia.items()) if g <= limite]
    base = prima[-1] if prima else min(storia.values())
    return max(0, (preferiti(a) or 0) - base)


def traffico_ebay(a: Article) -> Optional[Dict[str, int]]:
    """Visite e impressioni eBay degli ultimi 30 giorni (None se mai lette)."""
    t = (a.article_metadata or {}).get("ebay_traffico")
    return t if isinstance(t, dict) else None


def _riga(a: Article, testo: str, **extra) -> Dict[str, Any]:
    return {"article_id": a.id, "titolo": a.title, "prezzo": _euro(a.price),
            "foto": (a.images or [None])[0], "testo": testo, **extra}


def riepilogo(db: Session, settimane: int = SETTIMANE, oggi: Optional[datetime] = None) -> Dict[str, Any]:
    oggi = oggi or _adesso()
    noti = _canali_di_vendita(db)
    venduti = db.query(Article).filter(Article.status == ArticleStatus.SOLD, Article.sold_at.isnot(None)).all()
    in_vendita = db.query(Article).filter(Article.status == ArticleStatus.PUBLISHED).all()

    # ── Vendite per settimana ────────────────────────────────────────
    primo = _lunedi(oggi) - timedelta(weeks=settimane - 1)
    per_sett: Dict[datetime, Dict[str, Any]] = {
        primo + timedelta(weeks=i): {"per_canale": Counter(), "incasso": 0.0} for i in range(settimane)}
    canale_di: Dict[int, str] = {}
    for a in venduti:
        canale_di[a.id] = can = canale(a, noti)
        lun = _lunedi(a.sold_at)
        if lun in per_sett:
            per_sett[lun]["per_canale"][can] += 1
            per_sett[lun]["incasso"] += _incasso(a, can)
    serie = [{"settimana": k.date().isoformat(), "totale": sum(v["per_canale"].values()),
              "per_canale": {c: v["per_canale"].get(c, 0) for c in CANALI},
              "incasso": round(v["incasso"], 2)} for k, v in sorted(per_sett.items())]

    ultime8 = [a for a in venduti if a.sold_at >= oggi - timedelta(weeks=8)]
    quota = Counter(canale_di[a.id] for a in ultime8)
    tot8 = sum(quota.values())
    quota_vinted = round(100 * quota.get("vinted", 0) / tot8) if tot8 else None

    giorni_vendita = [g for g in (_giorni(_da_quando(a), a.sold_at) for a in ultime8) if g is not None and g >= 0]

    # ── In vendita ───────────────────────────────────────────────────
    eta = [g for g in (_giorni(_da_quando(a), oggi) for a in in_vendita) if g is not None]
    su_vinted = [a for a in in_vendita if a.vinted_status == VintedStatus.LISTED]
    stato_vendita = {
        "totale": len(in_vendita),
        "su_vinted": len(su_vinted),
        "su_ebay": sum(1 for a in in_vendita if a.ebay_listing_id),
        "su_cardtrader": sum(1 for a in in_vendita if a.cardtrader_product_id),
        "eta_media_giorni": round(sum(eta) / len(eta)) if eta else None,
        "fermi_oltre_90_giorni": sum(1 for g in eta if g > GIORNI_FERMO),
        "valore": round(sum(_euro(a.price) for a in in_vendita), 2),
        "preferiti_vinted": sum(preferiti(a) or 0 for a in su_vinted),
        "preferiti_vinted_7_giorni": sum(_preferiti_nuovi(a, oggi) for a in su_vinted),
        "senza_preferiti_vinted": sum(1 for a in su_vinted if preferiti(a) == 0),
        **_traffico_ebay_totale(in_vendita),
    }

    # ── Per categoria ────────────────────────────────────────────────
    cat_vendute: Dict[str, List[Article]] = defaultdict(list)
    for a in ultime8:
        cat_vendute[a.category.name if a.category else "—"].append(a)
    cat_in_vendita = Counter(a.category.name if a.category else "—" for a in in_vendita)
    categorie = []
    for nome in set(cat_vendute) | set(cat_in_vendita):
        v, d = len(cat_vendute[nome]), cat_in_vendita.get(nome, 0)
        tempi = [g for g in (_giorni(_da_quando(a), a.sold_at) for a in cat_vendute[nome]) if g is not None and g >= 0]
        categorie.append({"categoria": nome, "vendute_8_settimane": v, "in_vendita": d,
                          "sell_through": round(100 * v / (v + d)) if v + d else 0,
                          "giorni_medi_per_vendere": round(sum(tempi) / len(tempi)) if tempi else None})
    categorie.sort(key=lambda c: (-c["vendute_8_settimane"], -c["in_vendita"]))

    consigli = _consigli(db, oggi, in_vendita, su_vinted, categorie, quota_vinted)
    return {
        "generato": oggi.isoformat(timespec="minutes"),
        "settimane": serie,
        "questa_settimana": serie[-1] if serie else None,
        "settimana_scorsa": serie[-2] if len(serie) > 1 else None,
        "ultime_8_settimane": {"vendute": tot8, "per_canale": {c: quota.get(c, 0) for c in CANALI},
                               "quota_vinted": quota_vinted,
                               "giorni_medi_per_vendere": round(sum(giorni_vendita) / len(giorni_vendita))
                               if giorni_vendita else None},
        "in_vendita": stato_vendita,
        "categorie": categorie,
        "consigli": consigli,
        "mancano": ["visualizzazioni Vinted: le vede solo il proprietario loggato, non la sync"]
        + ([] if stato_vendita["ebay_letto"] or not stato_vendita["su_ebay"]
           else ["visite eBay: rifai il consenso eBay da Impostazioni (serve sell.analytics), poi si aggiornano "
                 "ogni notte"])
        + ([] if any(preferiti(a) is not None for a in su_vinted)
           else ["preferiti Vinted: arrivano con la prossima sync dal Mac"])
        + (["costo d'acquisto: non segnato su nessun articolo, il margine non si calcola"]
           if not db.query(Article.id).filter(Article.cost.isnot(None)).first() else []),
    }


def _traffico_ebay_totale(in_vendita: List[Article]) -> Dict[str, Any]:
    """Le inserzioni con varianti valgono per tante carte: le visite si
    contano una volta per inserzione."""
    per_inserzione: Dict[str, Dict[str, int]] = {}
    letto = None
    for a in in_vendita:
        t = traffico_ebay(a)
        if t and a.ebay_listing_id:
            per_inserzione[a.ebay_listing_id] = t
            letto = max(letto or "", t.get("letto") or "")
    return {"ebay_viste_30_giorni": sum(t.get("viste", 0) for t in per_inserzione.values()),
            "ebay_impressioni_30_giorni": sum(t.get("impressioni", 0) for t in per_inserzione.values()),
            "ebay_letto": letto or None}


def _consigli(db: Session, oggi: datetime, in_vendita: List[Article], su_vinted: List[Article],
              categorie: List[Dict[str, Any]], quota_vinted: Optional[int]) -> List[Dict[str, Any]]:
    consigli: List[Dict[str, Any]] = []

    def gruppo(tipo: str, titolo: str, spiegazione: str, righe: List[Dict[str, Any]], totale: int):
        if righe:
            consigli.append({"tipo": tipo, "titolo": titolo, "spiegazione": spiegazione,
                             "totale": totale, "articoli": righe[:MAX_PER_CONSIGLIO]})

    def per_eta(articoli):
        return sorted(articoli, key=lambda a: _da_quando(a) or oggi)

    def con_preferiti(a: Article, testo: str) -> str:
        n = preferiti(a)
        return testo if n is None else f"{testo}, {n} nei preferiti"

    # 1. Vinted: tanti preferiti ma non si vende → offerta a chi l'ha salvato
    salvati = sorted((a for a in su_vinted if (preferiti(a) or 0) >= MIN_PREFERITI_OFFERTA
                      and (_giorni(_da_quando(a), oggi) or 0) >= GIORNI_OFFERTA),
                     key=lambda a: -(preferiti(a) or 0))
    gruppo("offerta_preferiti", "Manda un'offerta a chi l'ha nei preferiti",
           f"Almeno {MIN_PREFERITI_OFFERTA} persone l'hanno salvato ma in {GIORNI_OFFERTA} giorni nessuno l'ha "
           "comprato: piace, ma il prezzo frena. Dall'annuncio Vinted, \"Invia offerta\" ai preferiti (anche "
           "solo -10%) di solito chiude.",
           [_riga(a, con_preferiti(a, f"su Vinted da {_giorni(_da_quando(a), oggi)} giorni"), link=a.vinted_url,
                  preferiti=preferiti(a)) for a in salvati], len(salvati))

    # 2. Vinted: annunci fermi da rinnovare (prima quelli che nessuno ha salvato)
    vecchi = [a for a in per_eta(su_vinted) if (_giorni(_da_quando(a), oggi) or 0) >= GIORNI_RINNOVO_VINTED
              and (preferiti(a) or 0) < MIN_PREFERITI_OFFERTA]
    vecchi.sort(key=lambda a: (preferiti(a) is None or preferiti(a) > 0))  # stabile: a parita', i piu' vecchi
    gruppo("rinnova_vinted", "Togli e rimetti su Vinted",
           f"Su Vinted da oltre {GIORNI_RINNOVO_VINTED} giorni senza vendersi. Vinted mostra prima gli annunci "
           "nuovi: toglierlo e ricaricarlo (stesse foto, magari un titolo ritoccato) lo riporta in cima. Prima "
           "quelli che nessuno ha messo nei preferiti: non li sta vedendo nessuno.",
           [_riga(a, con_preferiti(a, f"su Vinted da {_giorni(_da_quando(a), oggi)} giorni"), link=a.vinted_url,
                  preferiti=preferiti(a)) for a in vecchi],
           len(vecchi))

    # eBay: visto ma non comprato / non mostrato (una riga per inserzione)
    su_ebay: Dict[str, Article] = {}
    for a in per_eta(in_vendita):
        if a.ebay_listing_id and traffico_ebay(a) and (_giorni(_da_quando(a), oggi) or 0) >= GIORNI_SU_EBAY:
            su_ebay.setdefault(a.ebay_listing_id, a)
    guardati = sorted((a for a in su_ebay.values() if traffico_ebay(a)["viste"] >= EBAY_VISTE_SENZA_VENDITA),
                      key=lambda a: -traffico_ebay(a)["viste"])
    gruppo("ebay_visto_non_comprato", "eBay: lo guardano ma non lo comprano",
           f"Almeno {EBAY_VISTE_SENZA_VENDITA} visite in 30 giorni e nessuna vendita: chi lo apre trova qualcosa che "
           "non convince. Di solito e' il prezzo (confronta i venduti simili) o le foto.",
           [_riga(a, f"{traffico_ebay(a)['viste']} visite, {traffico_ebay(a)['impressioni']} impressioni in 30 giorni",
                  link=a.ebay_url, viste=traffico_ebay(a)["viste"]) for a in guardati], len(guardati))
    invisibili = sorted((a for a in su_ebay.values() if traffico_ebay(a)["impressioni"] < EBAY_POCHE_IMPRESSIONI),
                        key=lambda a: traffico_ebay(a)["impressioni"])
    gruppo("ebay_invisibile", "eBay: non lo vede nessuno",
           f"Meno di {EBAY_POCHE_IMPRESSIONI} impressioni in 30 giorni: eBay non lo mostra nelle ricerche. Rivedi il "
           "titolo (le parole che la gente cerca: nome, set, numero, lingua), la categoria e le specifiche.",
           [_riga(a, f"{traffico_ebay(a)['impressioni']} impressioni, {traffico_ebay(a)['viste']} visite in 30 giorni",
                  link=a.ebay_url) for a in invisibili], len(invisibili))

    # 3. Non su Vinted, che e' dove si vende
    if quota_vinted is not None and quota_vinted >= 50:
        fuori = sorted((a for a in in_vendita if a.vinted_status == VintedStatus.NOT_LISTED),
                       key=lambda a: -float(a.price or 0))
        gruppo("metti_su_vinted", "Mettilo anche su Vinted",
               f"Il {quota_vinted}% delle vendite delle ultime 8 settimane e' arrivato da Vinted, e questi non ci sono "
               "(prima i piu' cari).", [_riga(a, "solo sul sito") for a in fuori], len(fuori))

    # 4. Fermi da mesi: ritoccare il prezzo
    fermi = [a for a in per_eta(in_vendita) if (_giorni(_da_quando(a), oggi) or 0) >= GIORNI_FERMO]
    righe = []
    for a in fermi:
        nuovo = (Decimal(str(a.price or 0)) * (1 - RIBASSO)).quantize(Decimal("0.5"))
        righe.append(_riga(a, f"in vendita da {_giorni(_da_quando(a), oggi)} giorni: prova a {nuovo:.2f} €",
                           prezzo_proposto=float(nuovo)))
    gruppo("ribasso", "Fermi da mesi: ritocca il prezzo",
           f"In vendita da oltre {GIORNI_FERMO} giorni. Un ribasso del {int(RIBASSO * 100)}% (o un'offerta a chi l'ha "
           "messo nei preferiti su Vinted) spesso sblocca la vendita.", righe, len(fermi))

    # 5. Categorie che vanno / ferme
    vanno = [c for c in categorie if c["vendute_8_settimane"] >= 3][:3]
    if vanno:
        consigli.append({"tipo": "categorie_che_vanno", "titolo": "Carica altro di queste categorie",
                         "spiegazione": "Le categorie che vendono di piu' nelle ultime 8 settimane.",
                         "totale": len(vanno), "categorie": vanno})
    ferme = [c for c in categorie if c["vendute_8_settimane"] == 0 and c["in_vendita"] >= 10]
    if ferme:
        consigli.append({"tipo": "categorie_ferme", "titolo": "Categorie ferme",
                         "spiegazione": "Almeno 10 pezzi in vendita e nessuna vendita in 8 settimane: prezzi, foto "
                                        "o canale da ripensare.", "totale": len(ferme), "categorie": ferme})

    # 6. Poche foto
    poche = [a for a in in_vendita if len(a.images or []) < MIN_FOTO]
    gruppo("poche_foto", "Aggiungi foto",
           f"Meno di {MIN_FOTO} foto: su Vinted e eBay gli annunci con piu' foto (dettagli, retro, difetti) vendono "
           "di piu'.", [_riga(a, f"{len(a.images or [])} foto") for a in poche], len(poche))

    # 7. Carte sopra il mercato
    carte = (db.query(PersonalCard)
             .filter(PersonalCard.status != "SOLD", PersonalCard.cardtrader_price.isnot(None),
                     PersonalCard.list_price.isnot(None), PersonalCard.article_id.isnot(None)).all())
    def troppo(c) -> bool:
        prezzo, minimo = Decimal(str(c.list_price)), Decimal(str(c.cardtrader_price))
        return minimo > 0 and prezzo > SOPRA_MERCATO * minimo and prezzo - minimo >= SOPRA_MERCATO_EURO

    sopra = sorted((c for c in carte if troppo(c)), key=lambda c: -(float(c.list_price) - float(c.cardtrader_price)))
    per_articolo = {a.id: a for a in in_vendita}
    righe = [_riga(per_articolo[c.article_id],
                   f"{_euro(c.list_price):.2f} € contro un minimo CardTrader di {_euro(c.cardtrader_price):.2f} €")
             for c in sopra if c.article_id in per_articolo]
    gruppo("carte_sopra_mercato", "Carte sopra il mercato",
           f"Prezzo oltre {SOPRA_MERCATO} volte il minimo su CardTrader (e almeno {SOPRA_MERCATO_EURO} € sopra): "
           "chi cerca carte confronta i prezzi.",
           righe, len(righe))
    return consigli


def invia_settimanale(db: Session) -> Dict[str, Any]:
    """Il riepilogo del lunedi': email (con i consigli) e una notifica ntfy
    breve che rimanda alla pagina Andamento dell'admin."""
    from utils import notify
    from utils.email import _config, send_email
    r = riepilogo(db)
    s = r["settimana_scorsa"] or {}
    send_email(to=_config()["to_admin"],
               subject=f"Andamento: {s.get('totale', 0)} vendute la settimana scorsa",
               text_body=testo_settimanale(r) + "\n\nDettagli e grafico: /admin/andamento")
    da_fare = ", ".join(f"{c['titolo'].lower()} {c['totale']}" for c in r["consigli"] if c.get("articoli"))
    notify.invia("Andamento della settimana",
                 f"{s.get('totale', 0)} vendute ({s.get('incasso', 0):.2f} €). Consigli: {da_fare or 'nessuno'}.",
                 tags="chart_with_upwards_trend")
    return r


def testo_settimanale(r: Dict[str, Any]) -> str:
    """Il riepilogo in testo, per l'email del lunedi'."""
    s = r["settimana_scorsa"] or {}
    q = r["ultime_8_settimane"]
    iv = r["in_vendita"]
    righe = [
        f"Settimana scorsa: {s.get('totale', 0)} vendute, {s.get('incasso', 0):.2f} € "
        f"({', '.join(f'{k} {v}' for k, v in (s.get('per_canale') or {}).items() if v) or 'nessuna'}).",
        f"Ultime 8 settimane: {q['vendute']} vendute"
        + (f", {q['quota_vinted']}% da Vinted" if q["quota_vinted"] is not None else "")
        + (f", in media in {q['giorni_medi_per_vendere']} giorni" if q["giorni_medi_per_vendere"] is not None else "")
        + ".",
        f"In vendita: {iv['totale']} articoli ({iv['valore']:.2f} €), {iv['su_vinted']} su Vinted, "
        f"{iv['fermi_oltre_90_giorni']} fermi da oltre 90 giorni.",
        f"Preferiti Vinted: {iv['preferiti_vinted']} in tutto, {iv['preferiti_vinted_7_giorni']} nuovi in 7 giorni, "
        f"{iv['senza_preferiti_vinted']} annunci senza nessuno.",
        *([f"eBay, ultimi 30 giorni: {iv['ebay_viste_30_giorni']} visite, "
           f"{iv['ebay_impressioni_30_giorni']} impressioni."] if iv.get("ebay_letto") else []),
        "",
        "Consigli:",
    ]
    for c in r["consigli"]:
        righe.append(f"- {c['titolo']}: {c['totale']}")
        for a in (c.get("articoli") or [])[:3]:
            righe.append(f"    · {a['titolo']} ({a['testo']})")
    return "\n".join(righe)
