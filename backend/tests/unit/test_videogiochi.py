"""Unit: scheda dei videogiochi (utils/videogiochi.py)."""
import pytest

from utils import videogiochi as vg


@pytest.mark.parametrize("testo, piattaforma", [
    ("Tom e Jerry Mousehunt Game Boy Color", "Game Boy Color"),
    ("Racing Damashii Game Boy JPN", "Game Boy"),
    ("Pokemon Smeraldo GBA", "Game Boy Advance"),
    ("Ralph spaccatutto nintendo ds", "Nintendo DS"),
    ("Mario Kart 7 3DS", "Nintendo 3DS"),
    ("Uncharted the Nathan drake collection ps4", "PlayStation 4"),
    ("Gran Turismo 4 PlayStation 2", "PlayStation 2"),
    ("Crash Bandicoot PlayStation", "PlayStation"),
    ("Controller xbox 360", "Xbox 360"),
    ("Zelda Twilight Princess Wii", "Wii"),
    ("Mario Kart 8 Wii U", "Wii U"),
    ("Libro di cucina", None),
])
def test_piattaforma_dal_testo(testo, piattaforma):
    assert vg.piattaforma_dal_testo(testo) == piattaforma


@pytest.mark.parametrize("testo, codice, piattaforma, regione", [
    ("Codice gioco: DMG-RDJ", "DMG-RDJ", "Game Boy", None),
    ("Codice: CGB-BTJP-EUR", "CGB-BTJP-EUR", "Game Boy Color", "PAL"),
    ("AGB-AXVP-ITA", "AGB-AXVP-ITA", "Game Boy Advance", "PAL"),
    ("NTR-ADAJ-JPN", "NTR-ADAJ-JPN", "Nintendo DS", "JPN"),
    ("NUS-NSME-USA", "NUS-NSME-USA", "Nintendo 64", "USA"),
    ("etichetta AGB-BPEJ", "AGB-BPEJ", "Game Boy Advance", "JPN"),
    ("SLES-02965", "SLES-02965", "PlayStation", "PAL"),
    ("SCES 50294", "SCES-50294", "PlayStation 2", "PAL"),
    ("SLUS-20946", "SLUS-20946", "PlayStation 2", "USA"),
    ("SLUS-00594", "SLUS-00594", "PlayStation", "USA"),
    ("BLES-01807", "BLES-01807", "PlayStation 3", "PAL"),
    ("ULES 00151", "ULES-00151", "PSP", "PAL"),
    ("CUSA-00341", "CUSA-00341", "PlayStation 4", None),
    # Tesseract legge la O al posto dello zero
    ("SLES-O2965", "SLES-02965", "PlayStation", "PAL"),
    ("SLES-53155/P", "SLES-53155", "PlayStation 2", "PAL"),
    # Game Boy italiano: il trattino prima di ITA letto come spazio o perso
    ("DMG-AAUI-ITA-1", "DMG-AAUI-ITA", "Game Boy", "PAL"),
    ("DMG-AAUI ITA-1", "DMG-AAUI-ITA", "Game Boy", "PAL"),
    ("DMG-AAUIITA-1", "DMG-AAUI-ITA", "Game Boy", "PAL"),
    # Cartuccia Switch, anche senza "LA-H" letto
    ("LA-H-A6WJA-EUR", "LA-H-A6WJA-EUR", "Nintendo Switch", "PAL"),
    ("~A6WJA-EUR", "LA-H-A6WJA-EUR", "Nintendo Switch", "PAL"),
    ("LA-H-AAACA-USA", "LA-H-AAACA-USA", "Nintendo Switch", "USA"),
    # 3DS: LNA-CTR-..., e la lineetta lunga letta al posto del trattino
    ("LNA-CTR-AEQP—-EUR", "CTR-AEQP-EUR", "Nintendo 3DS", "PAL"),
    ("LNA-CTR-AEQP-EUR", "CTR-AEQP-EUR", "Nintendo 3DS", "PAL"),
    # GameCube: separatori sporchi dell'OCR sul testo curvo del disco
    ("DL-DOL-GDKP-EUR", "DOL-GDKP-EUR", "GameCube", "PAL"),
    ("RVL-SKYZ-EUZ-B0", "RVL-SKYZ-EUZ", "Wii", "PAL"),
    ("RVL-SSPP-EUR-B1", "RVL-SSPP-EUR", "Wii", "PAL"),
    ("DOL- -GDKP- EUR", "DOL-GDKP-EUR", "GameCube", "PAL"),
    ("L-DOL. GDKP EUR", "DOL-GDKP-EUR", "GameCube", "PAL"),
])
def test_codici_dal_testo(testo, codice, piattaforma, regione):
    trovato = vg.codici_dal_testo(testo)[0]
    assert trovato == {"codice": codice, "piattaforma": piattaforma, "regione": regione}


def test_nessun_codice():
    assert vg.codici_dal_testo("Spedizione rapida, testato e funzionante") == []


def test_switch_senza_prefisso_vuole_una_cifra():
    assert vg.codici_dal_testo("Spedizione rapida HOUSE-ITA") == []


@pytest.mark.parametrize("testo, regione", [
    ("Racing Damashii Game Boy JPN", "JPN"),
    ("Cartuccia Made in Japan", None),
    ("Pokemon Oro, fabbricato in Giappone", None),
    ("Pokemon Rosso USA", "USA"),
    ("si usa con il cavo", None),
    ("Zelda PAL ITA", "PAL"),
])
def test_regione_dal_testo(testo, regione):
    assert vg.regione_dal_testo(testo) == regione


@pytest.mark.parametrize("testo, completezza", [
    ("Gioco completo di scatola e manuale", "completo"),
    ("Pokemon Giallo solo cartuccia", "sciolto"),
    ("Con custodia, senza manuale", "senza-manuale"),
    ("Nuovo sigillato", "sigillato"),
    ("Testato e funzionante", None),
])
def test_completezza_dal_testo(testo, completezza):
    assert vg.completezza_dal_testo(testo) == completezza


@pytest.mark.parametrize("titolo, nome", [
    ("Tom e Jerry Mousehunt Game Boy Color", "Tom e Jerry Mousehunt"),
    ("Racing Damashii Game Boy JPN", "Racing Damashii"),
    ("Uncharted the Nathan drake collection ps4", "Uncharted the Nathan drake collection"),
    ("Ralph spaccatutto nintendo ds", "Ralph spaccatutto"),
    ("zelda gioco originale nintendo 64", "Zelda"),
    ("Il gioco della vita", "Il gioco della vita"),
])
def test_nome_dal_titolo(titolo, nome):
    assert vg.nome_dal_titolo(titolo) == nome


def test_proposta_da_annuncio_vinted():
    p = vg.proposta_dal_testo(
        "Tom e Jerry Mousehunt Game Boy Color",
        "Cartuccia originale\nPiattaforma: Game Boy Color\nCodice: CGB-BTJP-EUR\nSpedizione rapida",
    )
    assert p == {"nome": "Tom e Jerry Mousehunt", "tipo": None, "piattaforma": "Game Boy Color", "regione": "PAL",
                 "completezza": None, "codice": "CGB-BTJP-EUR"}


def test_titoli():
    assert vg.site_title("Tom e Jerry Mousehunt", "Game Boy Color", "PAL", "sciolto") == \
        "Game Boy Color · Tom e Jerry Mousehunt (PAL, solo cartuccia)"
    assert vg.site_title("Gran Turismo 4", "PlayStation 2", None, "completo") == \
        "PlayStation 2 · Gran Turismo 4 (completo)"
    assert vg.site_title("Nintendo 2DS", "Nintendo 3DS", None, "completo", tipo="console") == \
        "Nintendo 3DS · Nintendo 2DS (in scatola)"
    assert vg.vinted_title("Gran Turismo 4", "PlayStation 2", "PAL", "completo") == \
        "Gran Turismo 4 playstation 2 pal completo"


def test_descrizione():
    d = vg.site_description("Racing Damashii", "Game Boy", "JPN", "sciolto", "DMG-RDJ")
    assert "Piattaforma: Game Boy" in d
    assert "Regione: NTSC-J (giapponese)" in d
    assert "Confezione: Solo cartuccia" in d
    assert "Codice: DMG-RDJ" in d


def _v(title, price, date="2026-12-01"):
    return {"title": title, "price": price, "date": date, "url": None}


def test_venduti_solo_comparabili():
    vendite = [
        _v("Pokemon Giallo Game Boy solo cartuccia", 30),
        _v("Pokemon Giallo Game Boy PAL", 34),
        _v("Pokemon Giallo Game Boy completo scatola manuale", 120),  # confezione diversa
        _v("Lotto Pokemon Giallo Rosso Blu Game Boy", 90),             # lotto
        _v("Pokemon Giallo Game Boy Color", 40),                       # altra piattaforma (non esiste, ma conta)
        _v("Pokemon Yellow Game Boy JAP", 15),                         # regione diversa
        _v("Pokemon Giallo Game Boy sigillato", 900),                  # sigillato
    ]
    r = vg.riepilogo_venduti(vendite, "Game Boy", "PAL", "sciolto")
    assert r["count"] == 2
    assert r["median"] == 32


def test_venduti_completo_esclude_sciolto():
    vendite = [_v("Zelda Ocarina N64 completo", 80), _v("Zelda Ocarina N64 solo cartuccia", 30)]
    r = vg.riepilogo_venduti(vendite, "Nintendo 64", None, "completo")
    assert r["count"] == 1 and r["median"] == 80


def test_venduti_nessuno():
    assert vg.riepilogo_venduti([], "Game Boy", None, None) is None


def test_riepilogo_manuale():
    r = vg.riepilogo_manuale([10, 12, 30])
    assert r["median"] == 12 and r["count"] == 3


def _c(codice):
    return vg.codici_dal_testo(codice)[0]


def test_ordina_codici_toglie_pezzi_e_rumore():
    letti = [_c("DMG-RI"), _c("DMG-RDJ"), _c("DMG-RDJ"), _c("DMG-00"), _c("CGB-BTJP"), _c("CGB-BTJP-EUR")]
    assert [c["codice"] for c in vg.ordina_codici(letti)] == ["CGB-BTJP-EUR", "DMG-RDJ", "DMG-RI"]


def test_ordina_codici_sony_sicuro():
    assert vg._forza(_c("SLES-02965")) == 2
    assert [c["codice"] for c in vg.ordina_codici([_c("NUS-NS"), _c("SLES-02965")])] == ["SLES-02965", "NUS-NS"]


def test_leggi_codici_prima_i_riquadri_col_testo(monkeypatch):
    """Il codice e' nella seconda foto: i riquadri si leggono dal piu'
    dettagliato, a gruppi di uno per core, e ci si ferma al primo codice
    credibile. Lo sfondo uniforme non si legge."""
    import io
    from PIL import Image, ImageDraw
    from utils import card_ocr

    monkeypatch.setattr(card_ocr, "is_available", lambda: True)
    monkeypatch.setattr(vg, "OCR_PARALLELI", 2)
    letture = []

    def finto(img, psm, whitelist=None):
        letture.append(img)
        return "CTR-AEQP-EUR" if vg._dettaglio(img) > 0 else "rumore"
    monkeypatch.setattr(card_ocr, "_tesseract", finto)

    def foto(righe):
        img = Image.new("RGB", (300, 400), "white")
        if righe:  # "testo": righe nere in un angolo
            d = ImageDraw.Draw(img)
            for y in range(10, 80, 6):
                d.line((10, y, 90, y), fill="black", width=2)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    r = vg.leggi_codici([foto(False), foto(True), foto(False)])
    assert r["codici"][0]["codice"] == "CTR-AEQP-EUR"
    assert len(letture) == 2  # un solo gruppo: il riquadro col testo era il primo


def test_leggi_codici_senza_tesseract(monkeypatch):
    from utils import card_ocr
    monkeypatch.setattr(card_ocr, "is_available", lambda: False)
    assert vg.leggi_codici([b"x"])["avviso"]


def test_leggi_codici_tempo_scaduto(monkeypatch):
    import io
    from PIL import Image
    from utils import card_ocr

    monkeypatch.setattr(card_ocr, "is_available", lambda: True)
    monkeypatch.setattr(card_ocr, "_tesseract", lambda img, psm, whitelist=None: "rumore")
    monkeypatch.setattr(vg, "OCR_SECONDI", -1)
    buf = io.BytesIO()
    Image.new("RGB", (300, 400), "white").save(buf, format="JPEG")
    r = vg.leggi_codici([buf.getvalue()])
    assert r["codici"] == [] and "a mano" in r["avviso"]


def test_leggi_codici_il_rumore_non_ferma(monkeypatch):
    """"CTR-005" (una lettura sporca, senza lettere) non e' un codice e non
    deve fermare la lettura prima della foto col codice vero."""
    import io
    from PIL import Image
    from utils import card_ocr

    monkeypatch.setattr(card_ocr, "is_available", lambda: True)
    monkeypatch.setattr(card_ocr, "_tesseract", lambda img, psm, whitelist=None:
                        "CTR-AEQP-EUR" if img.getpixel((0, 0)) < 100 else "CTR-005")

    def foto(colore):
        buf = io.BytesIO()
        Image.new("RGB", (300, 400), colore).save(buf, format="JPEG")
        return buf.getvalue()
    r = vg.leggi_codici([foto("white"), foto("black")])
    assert [c["codice"] for c in r["codici"]] == ["CTR-AEQP-EUR"]


def test_descrizione_vinted():
    assert vg.vinted_description("Horsez la scuderia nella valle", "PlayStation 2", "PAL", "completo") == (
        "Horsez la scuderia nella valle PlayStation 2\nPAL, completo con manuale\nTestato e funzionante")
    d = vg.vinted_description("Racing Damashii", "Game Boy", "JPN", "sciolto", note=["Manca la vite"])
    assert d == "Racing Damashii Game Boy\nJPN, solo cartuccia\nManca la vite\nTestato e funzionante"
    assert "Codice" not in d
    assert vg.vinted_description("Zelda", "Game Boy", None, None) == "Zelda Game Boy\nTestato e funzionante"


def test_numero_di_modello_non_e_il_codice():
    """"MODEL No. DOL-006(EUR)" e' il modello del disco GameCube, uguale per
    tutti i giochi: non conta, nemmeno letto storto ("DOL-ONG")."""
    assert [c["codice"] for c in vg.codici_dal_testo("DL-DOL-GDKP-EUR\nMODEL No. DOL-006(EUR)")] == ["DOL-GDKP-EUR"]
    assert vg.codici_dal_testo("MODEL No. DOL-ONG") == []


def test_console_recenti_codice_di_quattro():
    assert vg.codici_dal_testo("DOL-ONG") == []
    assert vg.codici_dal_testo("CGB-BTJ") == []
    assert [c["codice"] for c in vg.codici_dal_testo("DMG-RDJ")] == ["DMG-RDJ"]  # i Game Boy vecchi si'


def test_punto_nel_testo_non_fa_codici():
    assert vg.codici_dal_testo("Testato. Spedizione rapida") == []


# ── Lotti ─────────────────────────────────────────────────────────

GIOCHI_LOTTO = ["Skylanders Giants", "Skylanders Swap Force", "Skylanders Spyro's Adventure"]


@pytest.mark.parametrize("titolo, nome", [
    ("Tre giochi skylanders nintendo wii", "Skylanders"),
    ("Lotto 5 giochi Pokemon nintendo ds", "Pokemon"),
    ("2 giochi nintendo ds", None),
])
def test_proposta_lotto(titolo, nome):
    p = vg.proposta_dal_testo(titolo)
    assert p["tipo"] == "lotto" and p["nome"] == nome


def test_gioco_singolo_non_e_lotto():
    assert vg.proposta_dal_testo("Mario Kart 7 3DS")["tipo"] is None


def test_testi_lotto():
    assert vg.site_title("Skylanders", "Wii", "PAL", "completo", "lotto", GIOCHI_LOTTO) == \
        "Wii · Lotto 3 giochi Skylanders (PAL, completi)"
    assert vg.site_title("Pokemon", "Nintendo DS", None, "sciolto", "lotto", ["A", "B"]) == \
        "Nintendo DS · Lotto 2 giochi Pokemon (solo cartucce)"
    assert vg.vinted_title("Skylanders", "Wii", "PAL", None, "lotto", GIOCHI_LOTTO) == \
        "lotto 3 giochi skylanders wii pal"
    d = vg.vinted_description("Skylanders", "Wii", "PAL", "completo", "lotto", GIOCHI_LOTTO)
    assert d.startswith("Lotto 3 giochi Skylanders Wii\n- Skylanders Giants\n- Skylanders Swap Force")
    assert "PAL, completi" in d


def test_venduti_lotto_somma_le_mediane(monkeypatch):
    mediane = {"Skylanders Giants": 6.0, "Skylanders Swap Force": 8.0, "Skylanders Spyro's Adventure": None}

    def finto(nome, piattaforma, regione, completezza):
        m = mediane[nome]
        return None if m is None else {"avg": m, "median": m, "count": 3,
                                       "sales": [{"title": nome, "price": m, "date": None, "url": None}]}
    monkeypatch.setattr(vg, "venduti_ebay", finto)
    r = vg.venduti_lotto(GIOCHI_LOTTO, "Wii", None, None)
    assert r["median"] == 14.0
    assert [g["mediana"] for g in r["per_gioco"]] == [6.0, 8.0, None]
    assert r["sales"][0]["gioco"] == "Skylanders Giants"


def test_lotto_giochi_vecchi_solo_nome():
    class A:
        article_metadata = {"videogioco_lotto": ["Zelda", {"nome": "Mario", "codice": "DMG-ML-ITA"}]}
    assert vg.giochi_lotto(A()) == [{"nome": "Zelda", "codice": None}, {"nome": "Mario", "codice": "DMG-ML-ITA"}]


def test_leggi_codici_tutti_non_si_ferma(monkeypatch):
    """Lotto: due dischi in due foto, si leggono tutti e due."""
    import io
    from PIL import Image
    from utils import card_ocr

    monkeypatch.setattr(card_ocr, "is_available", lambda: True)
    monkeypatch.setattr(card_ocr, "_tesseract", lambda img, psm, whitelist=None:
                        "RVL-SSPP-EUR" if img.getpixel((0, 0)) < 100 else "RVL-SVEP-EUR")

    def foto(colore):
        buf = io.BytesIO()
        Image.new("RGB", (300, 400), colore).save(buf, format="PNG")
        return buf.getvalue()
    r = vg.leggi_codici([foto("black"), foto("white")], tutti=True)
    assert sorted(c["codice"] for c in r["codici"]) == ["RVL-SSPP-EUR", "RVL-SVEP-EUR"]
    r = vg.leggi_codici([foto("black"), foto("white")])
    assert len(r["codici"]) == 1


# ── Note dalla descrizione di prima ───────────────────────────────

@pytest.mark.parametrize("titolo, descrizione, note", [
    ("Prince of persia e hook nintendo gameboy",
     "Prince of persia e hook nintendo gameboy - Prince of persia e hook\nNintendo gameboy\n"
     "Testato e funzionante\nOriginale\nManca la vite", ["Originale", "Manca la vite"]),
    ("Watchdogs2 ps4", "Watchdogs2 ps4 - Watchdogs 2 ps4\nSpedizione rapida\nScatola sporca e un po' rovinata",
     ["Scatola sporca e un po' rovinata"]),
    ("Nintendo 2DS console", "Console Nintendo 2DS\nFunzionante, con pennino, caricatore e custodia originale\n"
     "Spedizione rapida", ["Funzionante, con pennino, caricatore e custodia originale"]),
    ("Uncharted ps4", "Uncharted ps4 - Uncharted\nSpedizione rapida\nTestato e funzionante", []),
    ("x", None, []),
])
def test_note_dalla_descrizione(titolo, descrizione, note):
    assert vg.note_dalla_descrizione(descrizione, titolo) == note


def test_note_restano_rigenerando():
    d = vg.site_description("Zelda", "Game Boy", None, None, "DMG-ZL-ITA", note=["Manca la vite"])
    assert d.endswith("Note:\n- Manca la vite")
    assert vg.note_dalla_descrizione(d, "Game Boy · Zelda") == ["Manca la vite"]
    # Le nostre descrizioni senza note: niente note (non le righe generate)
    assert vg.note_dalla_descrizione(vg.site_description("Zelda", "Game Boy", None, None, None), "x") == []


def test_note_con_righe_tipo_scheda_nella_descrizione_vinted():
    """Gli annunci Vinted hanno spesso "Piattaforma:" e "Codice:": non vuol
    dire che la descrizione sia nostra, le altre righe sono note."""
    d = "Cartuccia originale\nPiattaforma: Game Boy Color\nCodice: CGB-BTJP-EUR\nSpedizione rapida"
    assert vg.note_dalla_descrizione(d, "Tom e Jerry Mousehunt Game Boy Color") == ["Cartuccia originale"]


def test_note_di_un_lotto_nostro():
    d = vg.site_description("Skylanders", "Wii", None, None, None, "lotto",
                            [{"nome": "Skylanders Giants", "codice": "RVL-SSPP-EUR"}], note=["Custodie sporche"])
    assert vg.note_dalla_descrizione(d, "Wii · Lotto 1 giochi Skylanders") == ["Custodie sporche"]


def test_passaggi_dischi_sony_prima_le_rotazioni_curve():
    ps4 = vg._passaggi("PlayStation 4")
    assert ps4[:5] == (("L", 0), ("L", -7), ("L", 7), ("L", -30), ("L", 30))
    assert sorted(ps4) == sorted(vg.PASSAGGI)  # gli stessi passaggi, in un altro ordine
    assert vg._passaggi("Game Boy") == vg.PASSAGGI
    assert vg._passaggi(None) == vg.PASSAGGI


# ── Codice a barre EAN ────────────────────────────────────────────

def _foto_con_ean(cifre, lato=(900, 1200)):
    """Una foto bianca col codice a barre in basso, come il retro di una
    custodia."""
    import io
    import numpy as np
    import zxingcpp
    from PIL import Image

    barre = Image.fromarray(np.array(zxingcpp.create_barcode(cifre, zxingcpp.BarcodeFormat.EAN13).to_image(scale=2)))
    foto = Image.new("RGB", lato, "white")
    foto.paste(barre.convert("RGB"), (100, lato[1] - barre.height - 100))
    buf = io.BytesIO()
    foto.save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.parametrize("cifre, valido", [
    ("5051891114920", True), ("3307215941775", True), ("5051891114921", False), ("12345", False),
])
def test_ean_valido(cifre, valido):
    assert vg._ean_valido(cifre) is valido


def test_leggi_ean_dalla_foto():
    from utils import card_ocr
    img = card_ocr.load_image(_foto_con_ean("5051891114920"))
    assert vg.leggi_ean([img, img]) == [{"codice": "EAN 5051891114920", "piattaforma": None, "regione": None}]


def test_leggi_codici_ean_se_manca_il_codice_del_gioco(monkeypatch):
    """Nessun codice di gioco leggibile: resta l'EAN, e la ricerca del codice
    del gioco dura meno."""
    from utils import card_ocr
    monkeypatch.setattr(card_ocr, "is_available", lambda: True)
    monkeypatch.setattr(card_ocr, "_tesseract", lambda img, psm, whitelist=None: "rumore")
    monkeypatch.setattr(vg, "OCR_SECONDI_CON_EAN", 0)
    r = vg.leggi_codici([_foto_con_ean("3307215941775")])
    assert [c["codice"] for c in r["codici"]] == ["EAN 3307215941775"]
    assert not r.get("avviso")


def test_leggi_codici_codice_del_gioco_prima_dell_ean(monkeypatch):
    from utils import card_ocr
    monkeypatch.setattr(card_ocr, "is_available", lambda: True)
    monkeypatch.setattr(card_ocr, "_tesseract", lambda img, psm, whitelist=None: "CUSA-00135")
    r = vg.leggi_codici([_foto_con_ean("5051891114920")])
    assert [c["codice"] for c in r["codici"]] == ["CUSA-00135", "EAN 5051891114920"]


def test_e_un_ean():
    assert vg.e_un_ean("EAN 5051891114920") and not vg.e_un_ean("CUSA-00135") and not vg.e_un_ean(None)


# ── Catalogo ──────────────────────────────────────────────────────

@pytest.mark.parametrize("codice, piattaforma, chiave", [
    ("SLES-54994/ANZ", "PlayStation 2", "SLES54994"),
    ("NTR-ADAP-EUR", "Nintendo DS", "ADAP"),
    ("SKYP52", "Wii", "SKYP"),
    ("DL-DOL-GDKP-EUR", "GameCube", "GDKP"),
    ("LA-H-A6WJA-EUR", "Nintendo Switch", "A6WJA"),
    ("CTR-P-AEQP", "Nintendo 3DS", "AEQP"),
    ("CGB-BTJP-EUR", "Game Boy Color", "BTJP"),
])
def test_chiave_catalogo(codice, piattaforma, chiave):
    assert vg.chiave_catalogo(codice, piattaforma) == chiave


@pytest.mark.parametrize("codice, nome, piattaforma, regione", [
    ("SLES-54994", "Pippa Funnell - Ranch Rescue", "PlayStation 2", "PAL"),
    ("SLES-52908", "The Urbz - Sims in the City", "PlayStation 2", "PAL"),
    ("CGB-BTJP-EUR", "Tom and Jerry - Mousehunt", "Game Boy Color", "PAL"),
    ("CTR-AEQP-EUR", "Ben 10: Omniverse 2", "Nintendo 3DS", "PAL"),
    ("RVL-SKYZ-EUZ", "Skylanders - Giants", "Wii", "PAL"),
])
def test_cerca_nel_catalogo(codice, nome, piattaforma, regione):
    """Il catalogo vero (src/data/catalogo_videogiochi.json.gz)."""
    r = vg.cerca_nel_catalogo(codice)
    assert (r["nome"], r["piattaforma"], r["regione"]) == (nome, piattaforma, regione)


def test_catalogo_non_trova():
    assert vg.cerca_nel_catalogo("CUSA-00135") is None
    assert vg.cerca_nel_catalogo("") is None
