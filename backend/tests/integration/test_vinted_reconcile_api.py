"""Test sul giro di riconciliazione Vinted: POST /api/vinted/import
(calcolo candidati) e POST /api/vinted/reconcile (archiviazione).

Il punto sensibile e' che un fetch parziale NON deve svuotare il catalogo:
la maggior parte di questi test verifica i guardrail, non l'happy path.
"""
import datetime as _dt
from datetime import datetime, timedelta

import pytest

from models.db import (
    Article,
    ArticleCondition,
    ArticleStatus,
    VintedStatus,
    VintedSyncLog,
)

# Un fetch sotto RECONCILE_MIN_SEEN non produce mai candidati: nei test che
# vogliono arrivare in fondo servono almeno 10 ID "visti".
FILLER_SEEN = list(range(900_000, 900_020))


def _article(admin_user, item_id, *, status=ArticleStatus.PUBLISHED,
             vinted_status=VintedStatus.LISTED, synced_at=None):
    return Article(
        user_id=admin_user.id,
        title=f"Game Boy #{item_id}",
        price=50,
        condition=ArticleCondition.USED,
        status=status,
        vinted_item_id=item_id,
        vinted_status=vinted_status,
        vinted_url=f"https://www.vinted.it/items/{item_id}",
        vinted_synced_at=synced_at or datetime(2026, 1, 1),
    )


@pytest.fixture()
def seed_catalog(db_session, admin_user):
    """3 articoli a catalogo: 2 PUBLISHED/LISTED, 1 gia' venduto."""
    rows = [
        _article(admin_user, 111),
        _article(admin_user, 222),
        _article(admin_user, 333, status=ArticleStatus.SOLD),
    ]
    for r in rows:
        db_session.add(r)
    db_session.commit()
    return rows


def _import(client, *, seen, items=None):
    return client.post(
        "/api/vinted/import",
        json={
            "items": items or [],
            "triggered_by": "remote",
            "seen_item_ids": seen,
        },
    )


# --------------------------- calcolo candidati ---------------------------
def test_candidati_sono_gli_articoli_non_visti(auth_client, seed_catalog):
    r = _import(auth_client, seen=[111] + FILLER_SEEN)
    assert r.status_code == 200
    body = r.json()
    assert body["reconcile_skipped_reason"] is None
    # 111 visto → resta; 222 non visto → candidato; 333 e' SOLD → ignorato
    assert body["reconcile_candidates"] == [222]


def test_articoli_sold_non_sono_candidati(auth_client, seed_catalog):
    r = _import(auth_client, seen=FILLER_SEEN)
    assert 333 not in r.json()["reconcile_candidates"]


def test_senza_seen_item_ids_nessuna_riconciliazione(auth_client, seed_catalog):
    """Chi non manda il campo (client vecchio) non deve innescare nulla."""
    r = auth_client.post(
        "/api/vinted/import", json={"items": [], "triggered_by": "remote"},
    )
    assert r.status_code == 200
    assert r.json()["reconcile_candidates"] == []
    assert r.json()["reconcile_skipped_reason"] is None


# --------------------------- guardrail ---------------------------
def test_fetch_minuscolo_non_produce_candidati(auth_client, seed_catalog):
    r = _import(auth_client, seen=[111, 222])
    body = r.json()
    assert body["reconcile_candidates"] == []
    assert "troppo piccolo" in body["reconcile_skipped_reason"]


def test_fetch_parziale_rispetto_alle_run_recenti_viene_bloccato(
    auth_client, db_session, seed_catalog,
):
    """Lo scenario da incubo: lo scroll del profilo si ferma a meta' e il
    catalogo viene giudicato sparito. La run precedente da 80 item fa da
    metro: 12 item sono il 15%, sotto la soglia del 70%."""
    db_session.add(VintedSyncLog(
        started_at=datetime(2026, 9, 1),
        finished_at=datetime(2026, 9, 1),
        triggered_by="remote",
        items_fetched=80,
    ))
    db_session.commit()

    r = _import(auth_client, seen=FILLER_SEEN[:12])
    body = r.json()
    assert body["reconcile_candidates"] == []
    assert "parziale" in body["reconcile_skipped_reason"]


def test_arretrato_di_orfani_non_blocca_la_riconciliazione(
    auth_client, db_session, admin_user,
):
    """Il metro sono le run recenti, non gli articoli a DB: 60 articoli
    orfani accumulati non devono impedire di smaltirli."""
    for item_id in range(500, 560):
        db_session.add(_article(admin_user, item_id))
    db_session.add(VintedSyncLog(
        started_at=datetime(2026, 9, 1),
        finished_at=datetime(2026, 9, 1),
        triggered_by="remote",
        items_fetched=20,
    ))
    db_session.commit()

    r = _import(auth_client, seen=FILLER_SEEN)
    body = r.json()
    assert body["reconcile_skipped_reason"] is None
    assert len(body["reconcile_candidates"]) == 60


# --------------------------- archiviazione ---------------------------
def test_reconcile_archivia_gli_item_confermati(
    auth_client, db_session, seed_catalog,
):
    db_session.add(VintedSyncLog(
        started_at=datetime(2026, 9, 10),
        finished_at=datetime(2026, 9, 10),
        triggered_by="remote",
        items_fetched=40,
    ))
    db_session.commit()

    r = auth_client.post("/api/vinted/reconcile", json={"missing_item_ids": [222]})
    assert r.status_code == 200
    assert r.json()["items_archived"] == 1

    db_session.expire_all()
    archiviato = db_session.query(Article).filter_by(vinted_item_id=222).one()
    vivo = db_session.query(Article).filter_by(vinted_item_id=111).one()
    assert archiviato.status == ArticleStatus.ARCHIVED
    assert archiviato.vinted_status == VintedStatus.NOT_LISTED
    assert vivo.status == ArticleStatus.PUBLISHED
    # archiviato, non cancellato: url e foto restano per lo storico
    assert archiviato.vinted_url is not None


def test_reconcile_rifiuta_articoli_toccati_dallultimo_import(
    auth_client, db_session, admin_user,
):
    """Secondo gate: anche se il client lo dichiara sparito, un articolo
    sincronizzato durante l'ultimo import e' vivo su Vinted."""
    inizio_import = datetime(2026, 9, 10, 3, 0)
    db_session.add(VintedSyncLog(
        started_at=inizio_import,
        finished_at=inizio_import + timedelta(minutes=5),
        triggered_by="remote",
        items_fetched=40,
    ))
    db_session.add(_article(
        admin_user, 777, synced_at=inizio_import + timedelta(minutes=2),
    ))
    db_session.commit()

    r = auth_client.post("/api/vinted/reconcile", json={"missing_item_ids": [777]})
    assert r.status_code == 200
    body = r.json()
    assert body["items_archived"] == 0
    assert body["items_skipped"] == 1

    db_session.expire_all()
    assert db_session.query(Article).filter_by(vinted_item_id=777).one().status == (
        ArticleStatus.PUBLISHED
    )


def test_reconcile_ignora_item_sconosciuti(auth_client, seed_catalog):
    r = auth_client.post("/api/vinted/reconcile", json={"missing_item_ids": [999999]})
    assert r.status_code == 200
    assert r.json()["items_archived"] == 0


def test_reconcile_richiede_admin(client, seed_catalog):
    r = client.post("/api/vinted/reconcile", json={"missing_item_ids": [222]})
    assert r.status_code in (401, 403)


def test_articolo_archiviato_sparisce_dal_catalogo_pubblico(
    auth_client, db_session, seed_catalog,
):
    """Il motivo per cui ARCHIVED e' sufficiente: la vetrina interroga
    /api/articles/?status=PUBLISHED."""
    auth_client.post("/api/vinted/reconcile", json={"missing_item_ids": [222]})

    r = auth_client.get("/api/articles/?status=PUBLISHED&limit=50")
    assert r.status_code == 200
    titoli = [a["title"] for a in r.json()["items"]]
    assert "Game Boy #111" in titoli
    assert "Game Boy #222" not in titoli


# --------------------------- venduti ---------------------------
def test_reconcile_marca_sold_invece_di_archiviare(
    auth_client, db_session, seed_catalog,
):
    """Un annuncio venduto esce dal catalogo come SOLD, non come ARCHIVED:
    la pagina su Vinted e' ancora viva, l'articolo e' stato venduto davvero
    e deve restare nello storico vendite."""
    db_session.add(VintedSyncLog(
        started_at=datetime(2026, 9, 10),
        finished_at=datetime(2026, 9, 10),
        triggered_by="remote",
        items_fetched=40,
    ))
    db_session.commit()

    r = auth_client.post("/api/vinted/reconcile", json={
        "missing_item_ids": [111],
        "sold_item_ids": [222],
    })
    assert r.status_code == 200
    body = r.json()
    assert body["items_archived"] == 1
    assert body["items_updated"] == 1

    db_session.expire_all()
    rimosso = db_session.query(Article).filter_by(vinted_item_id=111).one()
    venduto = db_session.query(Article).filter_by(vinted_item_id=222).one()
    assert rimosso.status == ArticleStatus.ARCHIVED
    assert rimosso.vinted_status == VintedStatus.NOT_LISTED
    assert venduto.status == ArticleStatus.SOLD
    assert venduto.vinted_status == VintedStatus.SOLD
    assert venduto.sold_at is not None


def test_venduto_sparisce_dalla_vetrina(auth_client, seed_catalog):
    auth_client.post("/api/vinted/reconcile", json={
        "missing_item_ids": [], "sold_item_ids": [222],
    })
    r = auth_client.get("/api/articles/?status=PUBLISHED&limit=50")
    titoli = [a["title"] for a in r.json()["items"]]
    assert "Game Boy #222" not in titoli
    assert "Game Boy #111" in titoli


def test_id_in_entrambe_le_liste_vince_missing(auth_client, db_session, seed_catalog):
    """Difesa da un client incoerente: in caso di conflitto si sceglie
    l'esito che non inventa una vendita."""
    r = auth_client.post("/api/vinted/reconcile", json={
        "missing_item_ids": [222], "sold_item_ids": [222],
    })
    assert r.status_code == 200
    assert r.json()["items_archived"] == 1
    assert r.json()["items_updated"] == 0
    db_session.expire_all()
    a = db_session.query(Article).filter_by(vinted_item_id=222).one()
    assert a.status == ArticleStatus.ARCHIVED


def test_sold_rispetta_il_gate_server_side(auth_client, db_session, admin_user):
    """Il gate vale anche per i venduti: un articolo toccato dall'ultimo
    import non si marca SOLD su richiesta del client."""
    inizio = datetime(2026, 9, 10, 3, 0)
    db_session.add(VintedSyncLog(
        started_at=inizio, finished_at=inizio + timedelta(minutes=5),
        triggered_by="remote", items_fetched=40,
    ))
    db_session.add(_article(admin_user, 888, synced_at=inizio + timedelta(minutes=2)))
    db_session.commit()

    r = auth_client.post("/api/vinted/reconcile", json={
        "missing_item_ids": [], "sold_item_ids": [888],
    })
    assert r.json()["items_updated"] == 0
    assert r.json()["items_skipped"] == 1
    db_session.expire_all()
    assert db_session.query(Article).filter_by(vinted_item_id=888).one().status == (
        ArticleStatus.PUBLISHED
    )


# --------------------------- import senza filtro ---------------------------
def test_import_porta_sul_sito_tutto_il_profilo_tranne_le_carte(
    auth_client, db_session, admin_user, monkeypatch,
):
    # Niente download foto in test.
    monkeypatch.setattr("utils.vinted_sync.download_photo", lambda url: b"")
    # Una carta gia' a catalogo: resta e si aggiorna (qui: venduta su Vinted).
    gia_online = _article(admin_user, 10313354869)
    gia_online.title = "Machamp vmax 73 lucentezza siderale"
    db_session.add(gia_online)
    db_session.commit()

    items = [
        {"item_id": 10312549335, "title": "Dragonite v astro swsh236 swsh black star promos",
         "url": "https://www.vinted.it/items/10312549335", "price": 3, "brand": "Pokémon"},
        {"item_id": 10636185855, "title": "Anguilla reale delle paludi crms-it086 cerimonia crisi yu gi oh",
         "url": "https://www.vinted.it/items/10636185855", "price": 3},
        {"item_id": 10313354869, "title": "Machamp vmax 73 lucentezza siderale",
         "url": "https://www.vinted.it/items/10313354869", "price": 4, "brand": "Pokémon",
         "status": "sold"},
        {"item_id": 10444176301, "title": "Glenn cooper la biblioteca dei morti",
         "url": "https://www.vinted.it/items/10444176301", "price": 5},
        {"item_id": 10496864879, "title": "Mini playset Gormiti cupola teschio + 2 personaggi",
         "url": "https://www.vinted.it/items/10496864879", "price": 15},
    ]
    r = _import(auth_client, seen=[i["item_id"] for i in items], items=items)
    assert r.status_code == 200
    body = r.json()
    assert body["items_imported"] == 2
    assert body["items_updated"] == 1

    rows = {a.vinted_item_id: a for a in db_session.query(Article).all()}
    assert 10312549335 not in rows
    assert 10636185855 not in rows
    assert rows[10313354869].vinted_status == VintedStatus.SOLD
    assert rows[10444176301].status == ArticleStatus.PUBLISHED
    assert rows[10496864879].status == ArticleStatus.PUBLISHED


def test_import_registra_i_preferiti_con_lo_storico(auth_client, db_session, seed_catalog, monkeypatch):
    from utils import vinted_sync
    monkeypatch.setattr("utils.vinted_sync.download_photo", lambda url: b"")
    item = {"item_id": 111, "title": "Game Boy #111", "url": "https://www.vinted.it/items/111", "price": 50,
            "favourite_count": 4}
    assert _import(auth_client, seen=[111], items=[item]).status_code == 200
    db_session.expire_all()
    pref = db_session.query(Article).filter_by(vinted_item_id=111).one().article_metadata["vinted_preferiti"]
    assert pref["n"] == 4 and list(pref["storia"].values()) == [4]

    # Il giorno dopo sono 6; lo storico tiene entrambi i giorni, e solo gli ultimi 60
    a = db_session.query(Article).filter_by(vinted_item_id=111).one()
    a.article_metadata = {**a.article_metadata, "vinted_preferiti": {
        "n": 4, "storia": {"2026-01-01": 1, "2026-12-09": 4}}}
    db_session.commit()
    from types import SimpleNamespace
    vinted_sync.registra_preferiti(db_session, SimpleNamespace(item_id=111, favourite_count=6), oggi="2026-12-10")
    db_session.expire_all()
    pref = db_session.query(Article).filter_by(vinted_item_id=111).one().article_metadata["vinted_preferiti"]
    assert pref == {"n": 6, "storia": {"2026-12-09": 4, "2026-12-10": 6}}
