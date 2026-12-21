"""Carico videogiochi: dalle foto (o dall'annuncio Vinted) alla scheda, dalla
scheda al prezzo e alla vetrina. Tesseract ed eBay sono finti."""
import io

import pytest
from PIL import Image

from models.db import Article, ArticleStatus, Category


@pytest.fixture(autouse=True)
def mondo_finto(monkeypatch, tmp_path, db_session):
    from utils import ebay_client as eb, storage, videogiochi as vg

    monkeypatch.setattr(storage, "UPLOADS_DIR", tmp_path)
    monkeypatch.setitem(storage._SCOPES, "articles", tmp_path / "articles")
    monkeypatch.setattr(vg, "leggi_codici", lambda immagini: {
        "codici": vg.codici_dal_testo("Nintendo CGB-BTJP-EUR MADE IN JAPAN"), "testo": "CGB-BTJP-EUR"})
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
    body = r.json()
    pezzo = body["pezzo"]
    assert pezzo["status"] == "DRAFT"
    assert len(pezzo["images"]) == 1
    assert pezzo["proposta"]["codice"] == "CGB-BTJP-EUR"
    assert pezzo["proposta"]["piattaforma"] == "Game Boy Color"
    assert pezzo["proposta"]["regione"] == "PAL"
    assert db_session.get(Article, pezzo["id"]).category_id == _cat(db_session, "giochi")


def test_scheda_titolo_e_pubblicazione(client, admin_headers, db_session):
    pezzo = client.post("/api/videogiochi/nuovo", headers=admin_headers, files=[("files", _foto())]).json()["pezzo"]
    r = client.put(f"/api/videogiochi/articoli/{pezzo['id']}/scheda", headers=admin_headers, json={
        "nome": "Tom e Jerry Mousehunt", "piattaforma": "Game Boy Color", "regione": "PAL",
        "completezza": "sciolto", "codice": "cgb-btjp-eur", "prezzo": "12.00", "pubblica": True,
    })
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["title"] == "Game Boy Color · Tom e Jerry Mousehunt (PAL, solo cartuccia)"
    assert "Codice: CGB-BTJP-EUR" in p["description"]
    assert p["status"] == "PUBLISHED" and p["price"] == 12.0
    assert p["completa"] is True
    assert p["vinted_title"] == "Tom e Jerry Mousehunt game boy color pal"


def test_pubblicare_senza_prezzo_no(client, admin_headers):
    pezzo = client.post("/api/videogiochi/nuovo", headers=admin_headers, files=[("files", _foto())]).json()["pezzo"]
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
    a = _da_vinted(db_session, admin_user, game_title="Zelda", game_platform="Game Boy", game_region="PAL",
                   game_code="DMG-ZL-ITA")
    r = client.get(f"/api/articles/{a.id}", headers=admin_headers).json()
    assert r["vinted_title"] == "Zelda game boy pal"
    # Il codice stampato su Vinted no
    assert "Piattaforma: Game Boy" in r["vinted_description"]
    assert "DMG-ZL-ITA" not in r["vinted_description"]
    assert r["game_platform"] == "Game Boy"
    assert r["vinted_price_suggested"] is not None


def test_solo_admin(client):
    assert client.get("/api/videogiochi/articoli").status_code in (401, 403)
