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
    assert r["vinted_description"] == "Zelda Game Boy\nPAL\nTestato e funzionante"
    assert "DMG-ZL-ITA" not in r["vinted_description"]
    assert r["game_platform"] == "Game Boy"
    assert r["vinted_price_suggested"] is not None


def test_solo_admin(client):
    assert client.get("/api/videogiochi/articoli").status_code in (401, 403)


# ── Lettura in blocco ─────────────────────────────────────────────

@pytest.fixture()
def blocco_sincrono(monkeypatch, db_session):
    """Il thread parte e finisce dentro la richiesta, sullo stesso DB."""
    from sqlalchemy.orm import sessionmaker
    from api import videogiochi as api_vg

    class ThreadSubito:
        def __init__(self, target, args=(), **kw):
            self.target, self.args = target, args

        def start(self):
            self.target(*self.args)
    monkeypatch.setattr(api_vg.threading, "Thread", ThreadSubito)
    monkeypatch.setattr(api_vg, "_nuova_sessione", sessionmaker(bind=db_session.get_bind()))
    monkeypatch.setattr(api_vg, "_STATO", api_vg.StatoBlocco())
    return api_vg


def _con_foto(db, admin_user, titolo, **kw):
    a = Article(user_id=admin_user.id, title=titolo, price=10, status=ArticleStatus.PUBLISHED,
                category_id=_cat(db, "giochi"), images=["https://example.com/x.webp"], **kw)
    db.add(a)
    db.commit()
    return a


def test_lettura_in_blocco(client, admin_headers, db_session, admin_user, blocco_sincrono, monkeypatch):
    from utils import videogiochi as vg
    letti = []

    def finto(immagini, paralleli=None, tutti=False, piattaforma=None, secondi=None):
        letti.append(paralleli)
        return {"codici": vg.codici_dal_testo("CGB-BTJP-EUR"), "testo": ""}
    monkeypatch.setattr(vg, "leggi_codici", finto)
    da_leggere = _con_foto(db_session, admin_user, "Tom e Jerry Mousehunt")
    gia_letto = _con_foto(db_session, admin_user, "Zelda gameboy",
                          article_metadata={"videogioco_lettura": {"codici": [], "avviso": None}})
    con_scheda = _con_foto(db_session, admin_user, "Mario", game_title="Mario", game_platform="Game Boy")
    senza_foto = Article(user_id=admin_user.id, title="Senza foto", price=5, status=ArticleStatus.PUBLISHED,
                         category_id=_cat(db_session, "giochi"), images=[])
    db_session.add(senza_foto)
    db_session.commit()

    r = client.post("/api/videogiochi/leggi-tutti", headers=admin_headers)
    assert r.status_code == 202, r.text
    stato = client.get("/api/videogiochi/leggi-tutti", headers=admin_headers).json()
    assert stato["totale"] == 1 and stato["fatti"] == 1 and stato["con_codice"] == 1
    assert stato["in_corso"] is False
    assert letti and letti[0] >= 1

    db_session.expire_all()  # il thread ha scritto da un'altra sessione
    pezzo = client.get(f"/api/videogiochi/articoli/{da_leggere.id}", headers=admin_headers).json()
    assert pezzo["lettura"]["codici"][0]["codice"] == "CGB-BTJP-EUR"
    assert pezzo["lettura"]["letta_il"]
    # La lettura va nella proposta, la scheda resta da confermare
    assert pezzo["proposta"]["codice"] == "CGB-BTJP-EUR"
    assert pezzo["completa"] is False
    for a in (gia_letto, con_scheda, senza_foto):
        db_session.refresh(a)
        assert "videogioco_lettura" not in (a.article_metadata or {}) or a.id == gia_letto.id


def test_lettura_in_blocco_rileggi(client, admin_headers, db_session, admin_user, blocco_sincrono, monkeypatch):
    from utils import videogiochi as vg
    monkeypatch.setattr(vg, "leggi_codici", lambda immagini, paralleli=None, tutti=False, piattaforma=None, secondi=None: {"codici": [], "avviso": "x"})
    _con_foto(db_session, admin_user, "Zelda gameboy",
              article_metadata={"videogioco_lettura": {"codici": [], "avviso": None}})
    r = client.post("/api/videogiochi/leggi-tutti?rileggi=true", headers=admin_headers).json()
    assert r["totale"] == 1


def test_lettura_in_blocco_una_alla_volta(client, admin_headers, blocco_sincrono):
    blocco_sincrono._STATO.in_corso = True
    assert client.post("/api/videogiochi/leggi-tutti", headers=admin_headers).status_code == 409


def test_lettura_in_blocco_si_ferma(client, admin_headers, db_session, admin_user, blocco_sincrono, monkeypatch):
    from utils import videogiochi as vg
    chiamate = []

    def finto(immagini, paralleli=None, tutti=False, piattaforma=None, secondi=None):
        chiamate.append(1)
        blocco_sincrono._FERMA.set()  # come se si premesse "ferma" durante il primo
        return {"codici": [], "testo": ""}
    monkeypatch.setattr(vg, "leggi_codici", finto)
    for t in ("A ds", "B ds", "C ds"):
        _con_foto(db_session, admin_user, t)
    stato = client.post("/api/videogiochi/leggi-tutti", headers=admin_headers).json()
    assert len(chiamate) == 1
    assert stato["fermato"] is True and stato["fatti"] == 1


# ── Lotti ─────────────────────────────────────────────────────────

def test_lotto(client, admin_headers, db_session, admin_user, monkeypatch):
    from utils import videogiochi as vg
    a = Article(user_id=admin_user.id, title="Tre giochi skylanders nintendo wii", price=15,
                status=ArticleStatus.PUBLISHED, category_id=_cat(db_session, "videogiochi"), images=[])
    db_session.add(a)
    db_session.commit()
    p = client.get(f"/api/videogiochi/articoli/{a.id}", headers=admin_headers).json()
    assert p["tipo_proposto"] == "lotto" and p["proposta"]["nome"] == "Skylanders"

    giochi = [{"nome": "Skylanders Giants", "codice": "rvl-sspp-eur"},
              {"nome": "Skylanders Swap Force", "codice": None},
              "Skylanders Spyro's Adventure"]  # anche solo il nome
    r = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers, json={
        "tipo": "lotto", "nome": "Skylanders", "piattaforma": "Wii", "regione": "PAL",
        "completezza": "completo", "giochi": giochi + [{"nome": "  ", "codice": None}]})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["tipo"] == "lotto" and p["tipo_proposto"] is None
    assert p["title"] == "Wii · Lotto 3 giochi Skylanders (PAL, completi)"
    assert p["scheda"]["giochi"] == [
        {"nome": "Skylanders Giants", "codice": "RVL-SSPP-EUR"},
        {"nome": "Skylanders Swap Force", "codice": None},
        {"nome": "Skylanders Spyro's Adventure", "codice": None},
    ]
    assert "- Skylanders Giants (RVL-SSPP-EUR)" in p["description"]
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
    assert "RVL-SSPP-EUR" not in d["vinted_description"]  # i codici su Vinted no

    # Tornare a gioco singolo toglie la lista
    p = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers, json={
        "tipo": "gioco", "nome": "Skylanders Giants", "piattaforma": "Wii"}).json()
    assert p["tipo"] == "gioco" and p["scheda"]["giochi"] is None


def test_lotto_senza_giochi_no(client, admin_headers, db_session, admin_user):
    a = _da_vinted(db_session, admin_user)
    r = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers,
                   json={"tipo": "lotto", "nome": "Skylanders", "piattaforma": "Wii", "giochi": []})
    assert r.status_code == 400


def test_lotto_codice_senza_nome_no(client, admin_headers, db_session, admin_user):
    a = _da_vinted(db_session, admin_user)
    r = client.put(f"/api/videogiochi/articoli/{a.id}/scheda", headers=admin_headers, json={
        "tipo": "lotto", "nome": "Skylanders", "piattaforma": "Wii",
        "giochi": [{"nome": "Skylanders Giants"}, {"nome": "", "codice": "RVL-SVEP-EUR"}]})
    assert r.status_code == 400 and "RVL-SVEP-EUR" in r.json()["detail"]


def test_lotto_legge_tutti_i_codici(client, admin_headers, db_session, admin_user, monkeypatch):
    from utils import videogiochi as vg
    chiesto = {}

    def finto(immagini, paralleli=None, tutti=False, piattaforma=None, secondi=None):
        chiesto["tutti"] = tutti
        return {"codici": vg.codici_dal_testo("RVL-SSPP-EUR RVL-SVEP-EUR"), "testo": ""}
    monkeypatch.setattr(vg, "leggi_codici", finto)
    a = _con_foto(db_session, admin_user, "Tre giochi skylanders nintendo wii")
    r = client.post(f"/api/videogiochi/articoli/{a.id}/leggi-codice?tutti=true", headers=admin_headers).json()
    assert chiesto["tutti"] is True
    assert [c["codice"] for c in r["letture"]["codici"]] == ["RVL-SSPP-EUR", "RVL-SVEP-EUR"]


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
    pronto = _da_vinted(db_session, admin_user)  # "Tom e Jerry Mousehunt Game Boy Color", codice in descrizione
    pronto.description = "Cartuccia originale\nCodice: CGB-BTJP-EUR\nSpedizione rapida"
    senza_codice = Article(user_id=admin_user.id, title="Zelda gameboy", price=5, status=ArticleStatus.PUBLISHED,
                           category_id=_cat(db_session, "giochi"), images=[])
    senza_piattaforma = Article(user_id=admin_user.id, title="Libro misterioso", price=5,
                                status=ArticleStatus.PUBLISHED, category_id=_cat(db_session, "giochi"), images=[])
    lotto = Article(user_id=admin_user.id, title="Tre giochi skylanders nintendo wii", price=15,
                    status=ArticleStatus.PUBLISHED, category_id=_cat(db_session, "giochi"), images=[])
    con_scheda = Article(user_id=admin_user.id, title="Gia' fatto", price=5, status=ArticleStatus.PUBLISHED,
                         category_id=_cat(db_session, "giochi"), images=[], game_title="Mario",
                         game_platform="Game Boy")
    db_session.add_all([senza_piattaforma, lotto, con_scheda, senza_codice])
    db_session.commit()

    r = client.post("/api/videogiochi/salva-proposte", headers=admin_headers)
    assert r.status_code == 200, r.text
    esito = r.json()
    assert esito["salvati"] == 1
    motivi = {s["id"]: s["motivo"] for s in esito["saltati"]}
    assert set(motivi) == {senza_piattaforma.id, lotto.id, senza_codice.id}
    assert "lotto" in motivi[lotto.id]
    assert motivi[senza_codice.id] == "manca il codice"

    db_session.expire_all()
    a = db_session.get(Article, pronto.id)
    assert a.game_title == "Tom e Jerry Mousehunt" and a.game_platform == "Game Boy Color"
    assert a.title == "Game Boy Color · Tom e Jerry Mousehunt (PAL)"
    assert a.game_code == "CGB-BTJP-EUR"
    assert a.category_id == _cat(db_session, "giochi")
    assert "Note:\n- Cartuccia originale" in a.description  # la descrizione Vinted non si perde
    assert a.status == ArticleStatus.PUBLISHED and float(a.price) == 10.0
    assert db_session.get(Article, con_scheda.id).title == "Gia' fatto"


def test_lista_senza_codice(client, admin_headers, db_session, admin_user):
    senza = _da_vinted(db_session, admin_user, game_title="Tom e Jerry", game_platform="Game Boy Color")
    con = Article(user_id=admin_user.id, title="Zelda", price=5, status=ArticleStatus.PUBLISHED,
                  category_id=_cat(db_session, "giochi"), images=[], game_title="Zelda",
                  game_platform="Game Boy", game_code="DMG-ZL-ITA")
    lotto = Article(user_id=admin_user.id, title="Lotto", price=5, status=ArticleStatus.PUBLISHED,
                    category_id=_cat(db_session, "giochi"), images=[], game_title="Skylanders", game_platform="Wii",
                    article_metadata={"videogioco_lotto": [{"nome": "Giants", "codice": None}]})
    db_session.add_all([con, lotto])
    db_session.commit()
    lista = client.get("/api/videogiochi/articoli?senza_codice=true", headers=admin_headers).json()
    assert [p["id"] for p in lista] == [senza.id]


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


def test_lettura_in_blocco_solo_senza_codice(client, admin_headers, db_session, admin_user, blocco_sincrono,
                                             monkeypatch):
    from utils import videogiochi as vg
    letti = []

    def finto(immagini, paralleli=None, tutti=False, piattaforma=None, secondi=None):
        return {"codici": vg.codici_dal_testo("CUSA-05749"), "testo": ""}
    monkeypatch.setattr(vg, "leggi_codici", lambda *a, **k: letti.append(1) or finto(*a, **k))
    nessun_codice = _con_foto(db_session, admin_user, "Battlefront 2 ps4",
                              article_metadata={"videogioco_lettura": {"codici": [], "avviso": "x"}})
    salvato_senza = _con_foto(db_session, admin_user, "PlayStation 4 · Mafia 2", game_title="Mafia 2",
                              game_platform="PlayStation 4")
    con_codice = _con_foto(db_session, admin_user, "Zelda", game_title="Zelda", game_platform="Game Boy",
                           game_code="DMG-ZL-ITA")
    letto_con_codice = _con_foto(db_session, admin_user, "Mario gameboy", article_metadata={
        "videogioco_lettura": {"codici": [{"codice": "DMG-ML-ITA", "piattaforma": "Game Boy", "regione": "PAL"}]}})
    mai_letto = _con_foto(db_session, admin_user, "Sonic sega")

    stato = client.post("/api/videogiochi/leggi-tutti?quali=senza_codice", headers=admin_headers).json()
    assert stato["totale"] == 2 and len(letti) == 2
    db_session.expire_all()
    # La scheda salvata non cambia: il codice letto e' li', da confermare
    p = client.get(f"/api/videogiochi/articoli/{salvato_senza.id}", headers=admin_headers).json()
    assert p["scheda"]["codice"] is None and p["lettura"]["codici"][0]["codice"] == "CUSA-05749"
    for a in (con_codice, letto_con_codice, mai_letto):
        assert db_session.get(Article, a.id).article_metadata in (None, {}) or a.id == letto_con_codice.id
    assert nessun_codice.id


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


def test_filtro_per_lotto(client, admin_headers, db_session, admin_user, blocco_sincrono, monkeypatch):
    from models.db import Lot
    from utils import videogiochi as vg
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

    # Anche la lettura in blocco e il salvataggio globale
    letti = []
    monkeypatch.setattr(vg, "leggi_codici", lambda dati, **kw: letti.append(1) or {"codici": [], "testo": ""})
    stato = client.post("/api/videogiochi/leggi-tutti?lotto=L0002", headers=admin_headers).json()
    assert stato["totale"] == 2
    esito = client.post("/api/videogiochi/salva-proposte?lotto=L0001", headers=admin_headers).json()
    assert {s["id"] for s in esito["saltati"]} == {altro.id}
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


def test_catalogo_compila_la_proposta(client, admin_headers, db_session, admin_user):
    from models.db import Article
    # Pezzo nuovo (bozza): il nome viene dal catalogo
    bozza = Article(user_id=admin_user.id, title="Videogioco da catalogare", price=0, status=ArticleStatus.DRAFT,
                    category_id=_cat(db_session, "giochi"), images=[],
                    article_metadata={"videogioco_lettura": {"codici": [
                        {"codice": "SLES-54994", "piattaforma": "PlayStation 2", "regione": "PAL"}]}})
    # Annuncio Vinted: il nome del titolo resta, il catalogo e' un suggerimento
    vinted = Article(user_id=admin_user.id, title="Horsez la scuderia nella valle ps2", price=5,
                     description="Codice: SLES-54994", status=ArticleStatus.PUBLISHED,
                     category_id=_cat(db_session, "giochi"), images=[])
    db_session.add_all([bozza, vinted])
    db_session.commit()
    p = client.get(f"/api/videogiochi/articoli/{bozza.id}", headers=admin_headers).json()
    assert p["proposta"]["nome"] == "Pippa Funnell - Ranch Rescue"
    assert p["catalogo"]["piattaforma"] == "PlayStation 2"
    p = client.get(f"/api/videogiochi/articoli/{vinted.id}", headers=admin_headers).json()
    assert p["proposta"]["nome"] == "Horsez la scuderia nella valle"
    assert p["catalogo"]["nome"] == "Pippa Funnell - Ranch Rescue"

    r = client.get("/api/videogiochi/catalogo?codice=CTR-AEQP-EUR", headers=admin_headers).json()
    assert r["nome"] == "Ben 10: Omniverse 2" and r["regione"] == "PAL"
    assert client.get("/api/videogiochi/catalogo?codice=CUSA-00135", headers=admin_headers).status_code == 404
