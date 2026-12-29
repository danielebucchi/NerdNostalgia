"""Carico videogiochi: dalle foto (o dall'annuncio Vinted) alla scheda, dalla
scheda al prezzo e alla vetrina. eBay e' finto."""
import io

import pytest
from PIL import Image

from models.db import Article, ArticleStatus, Category


@pytest.fixture(autouse=True)
def mondo_finto(monkeypatch, tmp_path, db_session):
    from utils import ebay_client as eb, storage

    monkeypatch.setattr(storage, "UPLOADS_DIR", tmp_path)
    monkeypatch.setitem(storage._SCOPES, "articles", tmp_path / "articles")
    monkeypatch.setattr(eb, "has_app_credentials", lambda: True)
    cercate = []

    def venduti(q, **kw):
        cercate.append(q)
        return [
            {"title": "Tom e Jerry Mousehunt Game Boy Color solo cartuccia",
             "lastSoldPrice": {"value": "10.00", "currency": "EUR"}, "lastSoldDate": "2026-12-01T10:00:00Z"},
            {"title": "Tom e Jerry Mousehunt Game Boy Color",
             "lastSoldPrice": {"value": "14.00", "currency": "EUR"}, "lastSoldDate": "2026-12-02T10:00:00Z"},
            {"title": "Tom e Jerry Mousehunt Game Boy Color completo scatola",
             "lastSoldPrice": {"value": "45.00", "currency": "EUR"}, "lastSoldDate": "2026-12-03T10:00:00Z"},
            {"title": "Lotto giochi Game Boy Color",
             "lastSoldPrice": {"value": "80.00", "currency": "EUR"}, "lastSoldDate": "2026-12-04T10:00:00Z"},
        ]
    monkeypatch.setattr(eb, "sold_items_search", venduti)

    def attivi(q, **kw):
        return [
            {"title": "Tom e Jerry Mousehunt Game Boy Color", "price": {"value": "18.00", "currency": "EUR"}},
            {"title": "Tom e Jerry Mousehunt GBC cartuccia", "price": {"value": "15.00", "currency": "EUR"}},
            {"title": "Tom e Jerry Mousehunt Game Boy Color completo scatola", "price": {"value": "60.00", "currency": "EUR"}},
            {"title": "Lotto Game Boy Color Tom e Jerry", "price": {"value": "90.00", "currency": "EUR"}},
            {"title": "Tom e Jerry Mousehunt Game Boy Color", "price": {"value": "999.00", "currency": "EUR"}},
        ]
    monkeypatch.setattr(eb, "active_items_search", attivi)

    radice = Category(name="Videogiochi", slug="videogiochi", display_order=20)
    db_session.add(radice)
    db_session.flush()
    for nome, slug in (("Console", "console"), ("Accessori", "accessori"), ("Giochi", "giochi")):
        db_session.add(Category(name=nome, slug=slug, parent_id=radice.id))
    db_session.add(Category(name="Carte", slug="carte"))
    db_session.commit()
    return cercate


def _cat(db, slug):
    return db.query(Category).filter(Category.slug == slug).one().id


def _foto():
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), "gray").save(buf, format="JPEG")
    return ("cartuccia.jpg", buf.getvalue(), "image/jpeg")


def _da_vinted(db, admin_user, **kw):
    a = Article(user_id=admin_user.id, title="Tom e Jerry Mousehunt Game Boy Color", price=10,
                description="Cartuccia originale\nSpedizione rapida", status=ArticleStatus.PUBLISHED,
                category_id=_cat(db, "videogiochi"), vinted_item_id=123, images=[], **kw)
    db.add(a)
    db.commit()
    return a


def test_nuovo_dalle_foto(client, admin_headers, db_session):
    r = client.post("/api/videogiochi/nuovo", headers=admin_headers, files=[("files", _foto())])
    assert r.status_code == 201, r.text
    pezzo = r.json()
    assert pezzo["status"] == "DRAFT"
    assert len(pezzo["images"]) == 1
    assert pezzo["proposta"]["nome"] is None
    assert pezzo["proposta"]["regione"] == "PAL"
    assert db_session.get(Article, pezzo["id"]).category_id == _cat(db_session, "giochi")


def test_scheda_titolo_e_pubblicazione(client, admin_headers, db_session):
    pezzo = client.post("/api/videogiochi/nuovo", headers=admin_headers, files=[("files", _foto())]).json()
    r = client.put(f"/api/videogiochi/articoli/{pezzo['id']}/scheda", headers=admin_headers, json={
        "nome": "Tom e Jerry Mousehunt", "piattaforma": "Game Boy Color", "regione": "PAL",
        "completezza": "sciolto", "prezzo": "12.00", "pubblica": True,
    })
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["title"] == "Game Boy Color · Tom e Jerry Mousehunt (PAL, solo cartuccia)"
    assert "Codice" not in p["description"]
    assert p["status"] == "PUBLISHED" and p["price"] == 12.0
    assert p["completa"] is True
    assert p["vinted_title"] == "Tom e Jerry Mousehunt game boy color pal"


def test_pubblicare_senza_prezzo_no(client, admin_headers):
    pezzo = client.post("/api/videogiochi/nuovo", headers=admin_headers, files=[("files", _foto())]).json()
    r = client.put(f"/api/videogiochi/articoli/{pezzo['id']}/scheda", headers=admin_headers,
                   json={"nome": "Zelda", "piattaforma": "Game Boy", "pubblica": True})
    assert r.status_code == 400


def test_articolo_vinted_tiene_la_descrizione(client, admin_headers, db_session, admin_user):
    a = _da_vinted(db_session, admin_user)
    lista = client.get("/api/videogiochi/articoli?da_completare=true", headers=admin_headers).json()
    assert [x["id"] for x in lista] == [a.id]
    assert lista[0]["proposta"]["nome"] == "Tom e Jerry Mousehunt"
    assert lista[0]["proposta"]["piattaforma"] == "Game Boy Color"

    r = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers, json={
        "nome": "Tom e Jerry Mousehunt", "piattaforma": "Game Boy Color", "completezza": "sciolto"})
    p = r.json()
    assert p["title"] == "Game Boy Color · Tom e Jerry Mousehunt (solo cartuccia)"
    assert p["description"] == "Cartuccia originale\nSpedizione rapida"
    db_session.refresh(a)
    assert a.category_id == _cat(db_session, "giochi")
    assert client.get("/api/videogiochi/articoli?da_completare=true", headers=admin_headers).json() == []


def test_tipo_console_cambia_categoria(client, admin_headers, db_session, admin_user):
    a = _da_vinted(db_session, admin_user)
    r = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers, json={
        "tipo": "console", "nome": "Nintendo 2DS", "piattaforma": "Nintendo 3DS", "completezza": "completo"})
    assert r.json()["tipo"] == "console"
    assert r.json()["title"] == "Nintendo 3DS · Nintendo 2DS (in scatola)"
    db_session.refresh(a)
    assert a.category_id == _cat(db_session, "console")


def test_prezzi_dai_venduti_ebay(client, admin_headers, db_session, admin_user, mondo_finto):
    a = _da_vinted(db_session, admin_user, game_title="Tom e Jerry Mousehunt", game_platform="Game Boy Color",
                   game_completeness="sciolto")
    r = client.post(f"/api/videogiochi/articoli/{a.id}/prezzi", headers=admin_headers, json={})
    assert r.status_code == 200, r.text
    v = r.json()["venduti"]
    assert mondo_finto == ["Tom e Jerry Mousehunt Game Boy Color"]
    assert v["fonte"] == "api" and v["quante"] == 2 and v["mediana"] == 12.0


def test_prezzi_a_mano(client, admin_headers, db_session, admin_user):
    a = _da_vinted(db_session, admin_user, game_title="Zelda", game_platform="Game Boy")
    r = client.post(f"/api/videogiochi/articoli/{a.id}/prezzi", headers=admin_headers,
                    json={"manuale": "12,50 9 15€"})
    v = r.json()["venduti"]
    assert v["fonte"] == "manuale" and v["mediana"] == 12.5


def test_prezzi_senza_scheda(client, admin_headers, db_session, admin_user):
    a = _da_vinted(db_session, admin_user)
    r = client.post(f"/api/videogiochi/articoli/{a.id}/prezzi", headers=admin_headers, json={})
    assert r.status_code == 400


def test_dettaglio_articolo_ha_i_testi_vinted(client, admin_headers, db_session, admin_user):
    a = _da_vinted(db_session, admin_user, game_title="Zelda", game_platform="Game Boy", game_region="PAL")
    r = client.get(f"/api/articles/{a.id}", headers=admin_headers).json()
    assert r["vinted_title"] == "Zelda game boy pal"
    assert r["vinted_description"] == "Zelda Game Boy\nPAL\nTestato e funzionante"
    assert r["game_platform"] == "Game Boy"
    assert r["vinted_price_suggested"] is not None


def test_solo_admin(client):
    assert client.get("/api/videogiochi/articoli").status_code in (401, 403)


def _con_foto(db, admin_user, titolo, **kw):
    a = Article(user_id=admin_user.id, title=titolo, price=10, status=ArticleStatus.PUBLISHED,
                category_id=_cat(db, "giochi"), images=["https://example.com/x.webp"], **kw)
    db.add(a)
    db.commit()
    return a


# ── Lotti ─────────────────────────────────────────────────────────

def test_lotto(client, admin_headers, db_session, admin_user, monkeypatch):
    from utils import videogiochi as vg
    a = Article(user_id=admin_user.id, title="Tre giochi skylanders nintendo wii", price=15,
                status=ArticleStatus.PUBLISHED, category_id=_cat(db_session, "videogiochi"), images=[])
    db_session.add(a)
    db_session.commit()
    p = client.get(f"/api/videogiochi/articoli/{a.id}", headers=admin_headers).json()
    assert p["tipo_proposto"] == "lotto" and p["proposta"]["nome"] == "Skylanders"

    giochi = [{"nome": "Skylanders Giants"},
              {"nome": "Skylanders Swap Force", "codice": "RVL-SVEP-EUR"},  # i vecchi col codice: si ignora
              "Skylanders Spyro's Adventure"]  # anche solo il nome
    r = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers, json={
        "tipo": "lotto", "nome": "Skylanders", "piattaforma": "Wii", "regione": "PAL",
        "completezza": "completo", "giochi": giochi + [{"nome": "  "}]})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["tipo"] == "lotto" and p["tipo_proposto"] is None
    assert p["title"] == "Wii · Lotto 3 giochi Skylanders (PAL, completi)"
    assert p["scheda"]["giochi"] == [
        {"nome": "Skylanders Giants"}, {"nome": "Skylanders Swap Force"}, {"nome": "Skylanders Spyro's Adventure"},
    ]
    assert "- Skylanders Swap Force\n" in p["description"] and "RVL" not in p["description"]
    assert p["vinted_title"] == "lotto 3 giochi skylanders wii pal completi"
    db_session.refresh(a)
    assert a.category_id == _cat(db_session, "giochi")

    # Prezzo: gioco per gioco, la somma delle mediane
    monkeypatch.setattr(vg, "venduti_ebay", lambda nome, *a, **k: {
        "avg": 5.0, "median": 5.0, "count": 2, "sales": [{"title": nome, "price": 5.0, "date": None, "url": None}]})
    v = client.post(f"/api/videogiochi/articoli/{a.id}/prezzi", headers=admin_headers, json={}).json()["venduti"]
    assert v["mediana"] == 15.0 and len(v["per_gioco"]) == 3

    # Dettaglio articolo: testi per Vinted del lotto
    d = client.get(f"/api/articles/{a.id}", headers=admin_headers).json()
    assert "- Skylanders Giants" in d["vinted_description"]

    # Tornare a gioco singolo toglie la lista
    p = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers, json={
        "tipo": "gioco", "nome": "Skylanders Giants", "piattaforma": "Wii"}).json()
    assert p["tipo"] == "gioco" and p["scheda"]["giochi"] is None


def test_lotto_senza_giochi_no(client, admin_headers, db_session, admin_user):
    a = _da_vinted(db_session, admin_user)
    r = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers,
                   json={"tipo": "lotto", "nome": "Skylanders", "piattaforma": "Wii", "giochi": []})
    assert r.status_code == 400


# ── Note e salvataggio globale ────────────────────────────────────

def test_rigenerare_la_descrizione_tiene_le_note(client, admin_headers, db_session, admin_user):
    a = Article(user_id=admin_user.id, title="Watchdogs2 ps4", price=10, status=ArticleStatus.PUBLISHED,
                description="Watchdogs2 ps4 - Watchdogs 2 ps4\nSpedizione rapida\nScatola sporca e un po' rovinata",
                category_id=_cat(db_session, "giochi"), images=[])
    db_session.add(a)
    db_session.commit()
    p = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers, json={
        "nome": "Watch Dogs 2", "piattaforma": "PlayStation 4", "aggiorna_descrizione": True}).json()
    assert p["description"].endswith("Note:\n- Scatola sporca e un po' rovinata")
    # Risalvando le note non si perdono ne' si duplicano
    p = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers, json={
        "nome": "Watch Dogs 2", "piattaforma": "PlayStation 4", "completezza": "completo",
        "aggiorna_descrizione": True}).json()
    assert p["description"].count("Scatola sporca") == 1
    d = client.get(f"/api/articles/{a.id}", headers=admin_headers).json()
    assert "Scatola sporca" in d["vinted_description"]


def test_salva_proposte(client, admin_headers, db_session, admin_user):
    pronto = _da_vinted(db_session, admin_user)  # "Tom e Jerry Mousehunt Game Boy Color"
    zelda = Article(user_id=admin_user.id, title="Zelda gameboy JPN", price=5, status=ArticleStatus.PUBLISHED,
                    category_id=_cat(db_session, "giochi"), images=[])
    senza_piattaforma = Article(user_id=admin_user.id, title="Libro misterioso", price=5,
                                status=ArticleStatus.PUBLISHED, category_id=_cat(db_session, "giochi"), images=[])
    lotto = Article(user_id=admin_user.id, title="Tre giochi skylanders nintendo wii", price=15,
                    status=ArticleStatus.PUBLISHED, category_id=_cat(db_session, "giochi"), images=[])
    con_scheda = Article(user_id=admin_user.id, title="Gia' fatto", price=5, status=ArticleStatus.PUBLISHED,
                         category_id=_cat(db_session, "giochi"), images=[], game_title="Mario",
                         game_platform="Game Boy")
    db_session.add_all([senza_piattaforma, lotto, con_scheda, zelda])
    db_session.commit()

    r = client.post("/api/videogiochi/salva-proposte", headers=admin_headers)
    assert r.status_code == 200, r.text
    esito = r.json()
    assert esito["salvati"] == 2
    motivi = {s["id"]: s["motivo"] for s in esito["saltati"]}
    assert set(motivi) == {senza_piattaforma.id, lotto.id}
    assert "lotto" in motivi[lotto.id]

    db_session.expire_all()
    a = db_session.get(Article, pronto.id)
    assert a.game_title == "Tom e Jerry Mousehunt" and a.game_platform == "Game Boy Color"
    assert a.title == "Game Boy Color · Tom e Jerry Mousehunt (PAL)"  # PAL: nessuno dice altro
    assert db_session.get(Article, zelda.id).game_region == "JPN"
    assert a.category_id == _cat(db_session, "giochi")
    assert "Note:\n- Cartuccia originale" in a.description  # la descrizione Vinted non si perde
    assert a.status == ArticleStatus.PUBLISHED and float(a.price) == 10.0
    assert db_session.get(Article, con_scheda.id).title == "Gia' fatto"


def test_accessori_fuori_dal_carico(client, admin_headers, db_session, admin_user):
    gioco = _da_vinted(db_session, admin_user)
    controller = Article(user_id=admin_user.id, title="Controller xbox 360", price=8,
                         status=ArticleStatus.PUBLISHED, category_id=_cat(db_session, "accessori"),
                         images=["https://example.com/x.webp"])
    db_session.add(controller)
    db_session.commit()
    ids = [p["id"] for p in client.get("/api/videogiochi/articoli", headers=admin_headers).json()]
    assert gioco.id in ids and controller.id not in ids
    # Un gioco spostato in Accessori dalla scheda esce dalla pagina
    client.put(f"/api/videogiochi/articoli/{gioco.id}/scheda", headers=admin_headers,
               json={"tipo": "accessorio", "nome": "Cavo", "piattaforma": "Game Boy Color"})
    assert client.get("/api/videogiochi/articoli", headers=admin_headers).json() == []


def test_note_scritte_a_mano(client, admin_headers, db_session, admin_user):
    """Le note della scheda vanno in fondo alla descrizione del sito (quella
    che usa anche eBay) e di Vinted; cambiandole la descrizione si rigenera
    anche senza la spunta."""
    a = _da_vinted(db_session, admin_user)  # descrizione Vinted "Cartuccia originale\nSpedizione rapida"
    p = client.get(f"/api/videogiochi/articoli/{a.id}", headers=admin_headers).json()
    assert p["proposta"]["note"] == ["Cartuccia originale"]

    r = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers, json={
        "nome": "Tom e Jerry Mousehunt", "piattaforma": "Game Boy Color", "aggiorna_descrizione": False,
        "note": "- Etichetta un po' rovinata\n\nManca la vite\n"})
    p = r.json()
    assert p["scheda"]["note"] == ["Etichetta un po' rovinata", "Manca la vite"]
    assert p["description"].endswith("Note:\n- Etichetta un po' rovinata\n- Manca la vite")
    d = client.get(f"/api/articles/{a.id}", headers=admin_headers).json()
    assert "Etichetta un po' rovinata\nManca la vite\nTestato e funzionante" in d["vinted_description"]

    # Note tolte: spariscono anche dalla descrizione
    p = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers, json={
        "nome": "Tom e Jerry Mousehunt", "piattaforma": "Game Boy Color", "note": ""}).json()
    assert p["scheda"]["note"] is None and "Note:" not in p["description"]


def test_filtro_per_lotto(client, admin_headers, db_session, admin_user):
    from models.db import Lot
    db_session.add(Lot(code="L0002", title="Videogiochi PS2"))
    db_session.commit()
    soulcalibur = _con_foto(db_session, admin_user, "Soulcalibur III PS2", lotto="L0002")
    jak = _con_foto(db_session, admin_user, "Jak X PS2", lotto="L0002")
    altro = _con_foto(db_session, admin_user, "Zelda gameboy", lotto="L0001")
    senza = _con_foto(db_session, admin_user, "Mario gameboy")

    lotti = client.get("/api/videogiochi/lotti", headers=admin_headers).json()
    assert lotti == [{"codice": "L0001", "titolo": None, "pezzi": 1},
                     {"codice": "L0002", "titolo": "Videogiochi PS2", "pezzi": 2}]
    lista = client.get("/api/videogiochi/articoli?lotto=L0002", headers=admin_headers).json()
    assert {p["id"] for p in lista} == {soulcalibur.id, jak.id}
    assert all(p["lotto"] == "L0002" for p in lista)

    # Anche il salvataggio globale
    esito = client.post("/api/videogiochi/salva-proposte?lotto=L0001", headers=admin_headers).json()
    assert esito["salvati"] == 1 and esito["saltati"] == []
    db_session.expire_all()
    assert db_session.get(Article, altro.id).game_title == "Zelda"
    assert db_session.get(Article, jak.id).game_title is None
    assert senza.lotto is None


def test_prezzi_anche_le_inserzioni_attive(client, admin_headers, db_session, admin_user, mondo_finto):
    """Con i venduti salva anche quanto chiedono gli altri, con le stesse
    regole (confezione, niente lotti) e senza i prezzi fuori scala."""
    a = _da_vinted(db_session, admin_user, game_title="Tom e Jerry Mousehunt", game_platform="Game Boy Color",
                   game_completeness="sciolto")
    p = client.post(f"/api/videogiochi/articoli/{a.id}/prezzi", headers=admin_headers, json={}).json()
    assert (p["attivi"]["count"], p["attivi"]["min"], p["attivi"]["max"]) == (2, 15.0, 18.0)
    assert "LH_BIN=1" in p["attivi"]["url"]
    assert p["terapeak_url"].startswith("https://www.ebay.it/sh/research?") and "dayRange=90" in p["terapeak_url"]


def test_senza_venduti_restano_le_inserzioni_attive(client, admin_headers, db_session, admin_user, mondo_finto,
                                                    monkeypatch):
    """eBay nega i venduti (Marketplace Insights): niente errore, si salvano
    le inserzioni attive."""
    from utils import ebay_client as eb

    def negato(q, **kw):
        raise eb.EbayError("Token applicazione eBay negato (400)", 400, {"error": "invalid_scope"})
    monkeypatch.setattr(eb, "sold_items_search", negato)
    a = _da_vinted(db_session, admin_user, game_title="Tom e Jerry Mousehunt", game_platform="Game Boy Color",
                   game_completeness="sciolto")
    r = client.post(f"/api/videogiochi/articoli/{a.id}/prezzi", headers=admin_headers, json={})
    assert r.status_code == 200, r.text
    assert r.json()["venduti"] is None and r.json()["attivi"]["count"] == 2
