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
                 "completezza": None}


def test_proposta_regione_pal_se_nessuno_dice_altro():
    assert vg.proposta_dal_testo("Gran Turismo 4 PlayStation 2")["regione"] == "PAL"
    assert vg.proposta_dal_testo("Racing Damashii Game Boy JPN")["regione"] == "JPN"


def test_titoli():
    assert vg.site_title("Tom e Jerry Mousehunt", "Game Boy Color", "PAL", "sciolto") == \
        "Game Boy Color · Tom e Jerry Mousehunt (PAL, solo cartuccia)"
    assert vg.site_title("Gran Turismo 4", "PlayStation 2", None, "completo") == \
        "PlayStation 2 · Gran Turismo 4 (completo)"
    assert vg.site_title("Nintendo 2DS", "Nintendo 3DS", None, "completo", tipo="console") == \
        "Nintendo 3DS · Nintendo 2DS (in scatola)"
    assert vg.vinted_title("Gran Turismo 4", "PlayStation 2", "PAL", "completo") == \
        "Gran Turismo 4 PlayStation 2"  # niente regione ne' confezione


def test_descrizione():
    d = vg.site_description("Racing Damashii", "Game Boy", "JPN", "sciolto")
    assert "Piattaforma: Game Boy" in d
    assert "Regione: NTSC-J (giapponese)" in d
    assert "Confezione: Solo cartuccia" in d
    assert "Codice" not in d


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


def test_descrizione_vinted():
    assert vg.vinted_description("Horsez la scuderia nella valle", "PlayStation 2", "PAL", "completo") == (
        "Horsez la scuderia nella valle PlayStation 2\nPAL, completo con manuale\nTestato e funzionante")
    d = vg.vinted_description("Racing Damashii", "Game Boy", "JPN", "sciolto", note=["Manca la vite"])
    assert d == "Racing Damashii Game Boy\nJPN, solo cartuccia\nManca la vite\nTestato e funzionante"
    assert "Codice" not in d
    assert vg.vinted_description("Zelda", "Game Boy", None, None) == "Zelda Game Boy\nTestato e funzionante"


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
        "Lotto 3 giochi Skylanders Wii"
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
    assert vg.giochi_lotto(A()) == [{"nome": "Zelda"}, {"nome": "Mario"}]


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
    d = vg.site_description("Zelda", "Game Boy", None, None, note=["Manca la vite"])
    assert d.endswith("Note:\n- Manca la vite")
    assert vg.note_dalla_descrizione(d, "Game Boy · Zelda") == ["Manca la vite"]
    # Le nostre descrizioni senza note: niente note (non le righe generate)
    assert vg.note_dalla_descrizione(vg.site_description("Zelda", "Game Boy", None, None), "x") == []


def test_note_con_righe_tipo_scheda_nella_descrizione_vinted():
    """Gli annunci Vinted hanno spesso "Piattaforma:" e "Codice:": non vuol
    dire che la descrizione sia nostra, le altre righe sono note."""
    d = "Cartuccia originale\nPiattaforma: Game Boy Color\nCodice: CGB-BTJP-EUR\nSpedizione rapida"
    assert vg.note_dalla_descrizione(d, "Tom e Jerry Mousehunt Game Boy Color") == ["Cartuccia originale"]


def test_note_di_un_lotto_nostro():
    d = vg.site_description("Skylanders", "Wii", None, None, "lotto",
                            [{"nome": "Skylanders Giants"}], note=["Custodie sporche"])
    assert vg.note_dalla_descrizione(d, "Wii · Lotto 1 giochi Skylanders") == ["Custodie sporche"]