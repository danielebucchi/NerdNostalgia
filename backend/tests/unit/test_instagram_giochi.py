"""Giochi Instagram: la logica pura (risposte ai commenti, opzioni, ritagli, copioni)."""
from types import SimpleNamespace

from PIL import Image

from utils import instagram_giochi as gi


def _voce(nome="Charizard", set_nome="Set Base", uscita="1999-01-09", cent=55128, numero="4", count=102):
    carta = SimpleNamespace(nome=nome, name_en=nome, name_it=nome, min_price_cents=cent, number=numero, id=1,
                            blueprint_id=10, image_url="https://x/c.webp")
    set_ = SimpleNamespace(nome=set_nome, release_date=uscita, card_count=count, id=7)
    return gi.Voce(carta, set_)


# --- risposte al quiz del prezzo ---------------------------------------------

def test_price_quiz_replies_by_distance():
    sol = {"prezzo": 20.0}
    assert gi.risposta_al_commento("quiz", sol, "20", 0) in gi.GIUSTO_PREZZO
    assert gi.risposta_al_commento("quiz", sol, "secondo me 21,50€", 0) in gi.VICINISSIMO
    assert gi.risposta_al_commento("quiz", sol, "10€", 0) in gi.PIU_ALTO
    assert gi.risposta_al_commento("quiz", sol, "€ 35.5", 0) in gi.PIU_BASSO
    assert gi.risposta_al_commento("quiz", sol, "venti euro", 0) in gi.GIUSTO_PREZZO
    assert gi.risposta_al_commento("quiz", sol, "dieci", 0) in gi.PIU_ALTO


def test_numbers_in_comments():
    assert gi.numero_nel_commento("10") == 10
    assert gi.numero_nel_commento("10,50 €") == 10.5
    assert gi.numero_nel_commento("1.200€") == 1200
    assert gi.numero_nel_commento("trentacinque") == 35
    assert gi.numero_nel_commento("bellissima!") is None


def test_not_an_answer_gets_no_reply():
    for testo in ("LISTA", "lista please", "🔥🔥🔥", "", "   "):
        for rubrica, sol in (("quiz", {"prezzo": 5}), ("pokemon", {"nome": "Pikachu"}), ("anno", {"lettera": "B"})):
            assert gi.risposta_al_commento(rubrica, sol, testo, 0) is None, (rubrica, testo)
    assert gi.risposta_al_commento("quiz", {"prezzo": 5}, "che bella carta", 0) is None


def test_phrases_change_with_the_seed():
    frasi = {gi.risposta_al_commento("quiz", {"prezzo": 20}, "5", s) for s in range(3)}
    assert len(frasi) == 3
    assert gi.risposta_al_commento("quiz", {"prezzo": 20}, "5", 0) != gi.risposta_al_commento(
        "quiz", {"prezzo": 20}, "5", 1)


# --- chi e' quel Pokémon -----------------------------------------------------

def test_pokemon_name_tolerates_case_accents_and_typos():
    sol = {"nome": "Charizard", "nome_it": "Charizard"}
    for giusto in ("charizard", "CHARIZARD!!", "è Charizàrd", "charizar", "charixard 🔥", "secondo me è Charizard"):
        assert gi.risposta_al_commento("pokemon", sol, giusto, 0) in gi.GIUSTO, giusto
    assert gi.risposta_al_commento("chi_e_quel_pokemon", {"nome": "Ho-Oh"}, "ho oh", 0) in gi.GIUSTO
    assert gi.risposta_al_commento("pokemon", sol, "Blastoise", 0) in gi.SBAGLIATO
    assert gi.risposta_al_commento("pokemon", sol, "pikacu", 0) in gi.SBAGLIATO     # un altro Pokémon
    assert gi.risposta_al_commento("pokemon", sol, "Dragone", 0) in gi.SBAGLIATO     # un tentativo
    assert gi.risposta_al_commento("pokemon", sol, "bellissimo", 0) is None          # una reazione
    assert gi.risposta_al_commento("pokemon", sol, "ma quando arrivano le nuove buste?", 0) is None
    # Nomi corti: niente tolleranza ("mew" non e' "mewtwo" ne' "new")
    assert gi.risposta_al_commento("pokemon", {"nome": "Mew"}, "Mew", 0) in gi.GIUSTO
    assert gi.risposta_al_commento("pokemon", {"nome": "Mew"}, "Abra", 0) in gi.SBAGLIATO


def test_species_of_a_card():
    assert gi.specie("Charizard ex") == "Charizard"
    assert gi.specie("Pikachu V (Full Art)") == "Pikachu"
    assert gi.specie("Ho-Oh") == "Ho-Oh"
    assert gi.specie("Dark Charizard") is None
    assert gi.specie("Charizard ex", esatto=True) is None
    assert gi.specie("Charizard", esatto=True) == "Charizard"
    assert gi.specie("Professor Oak") is None


def test_artwork_crop_and_pixelation_on_a_synthetic_card():
    # Una "carta" 600x825: cornice gialla, testo nero in alto e in basso,
    # illustrazione rossa nel riquadro.
    carta = Image.new("RGB", (600, 825), (250, 220, 40))
    for y in range(0, 60):
        for x in range(40, 400):
            carta.putpixel((x, y), (0, 0, 0))            # il nome
    carta.paste((220, 30, 30), (60, 95, 540, 385))       # l'illustrazione
    carta.paste((0, 0, 0), (40, 420, 560, 800))          # attacchi e testo
    arte = gi.illustrazione(carta)
    assert arte.size == (456, 256)
    colori = {c for _, c in arte.getcolors(1_000_000)}
    assert colori == {(220, 30, 30)}                     # solo illustrazione, niente testo
    assert gi.illustrazione(Image.new("RGB", (800, 600))) is None   # non e' una carta
    a_quadretti = Image.new("RGB", (300, 150))
    for x in range(300):
        for y in range(150):
            a_quadretti.putpixel((x, y), (x % 256, y, 0))
    p = gi.pixelata(a_quadretti, 6)
    assert p.size == a_quadretti.size
    assert len({p.getpixel((x, 75)) for x in range(300)}) == 6     # sei quadretti in larghezza


# --- in che anno -------------------------------------------------------------

def test_year_options():
    for seme in range(30):
        opzioni, lettera = gi.opzioni_anno(1999, seme, massimo=2026)
        assert list(opzioni) == ["A", "B", "C", "D"]
        anni = list(opzioni.values())
        assert anni == sorted(anni) and len(set(anni)) == 4
        assert opzioni[lettera] == 1999
        assert all(1996 <= a <= 2026 and abs(a - 1999) <= 6 for a in anni)
    # ai bordi: sempre quattro anni validi
    opzioni, lettera = gi.opzioni_anno(1996, 1, massimo=2026)
    assert opzioni[lettera] == 1996 and min(opzioni.values()) == 1996
    opzioni, lettera = gi.opzioni_anno(2026, 1, massimo=2026)
    assert opzioni[lettera] == 2026 and max(opzioni.values()) == 2026
    assert len({gi.opzioni_anno(2005, s, massimo=2026)[1] for s in range(40)}) > 1   # la giusta non e' sempre la stessa


def test_year_quiz_replies():
    sol = {"lettera": "C", "anno": 1999}
    assert gi.risposta_al_commento("anno", sol, "C", 0) in gi.GIUSTO
    assert gi.risposta_al_commento("anno", sol, "la c!", 1) in gi.GIUSTO
    assert gi.risposta_al_commento("in_che_anno", sol, "1999", 0) in gi.GIUSTO
    assert gi.risposta_al_commento("anno", sol, "B", 0) in gi.SBAGLIATO_ANNO
    assert gi.risposta_al_commento("anno", sol, "secondo me 2002", 0) in gi.SBAGLIATO_ANNO
    assert gi.risposta_al_commento("anno", sol, "a", 0) in gi.SBAGLIATO_ANNO
    assert gi.risposta_al_commento("anno", sol, "a me piace", 0) is None     # "a" preposizione
    assert gi.risposta_al_commento("anno", sol, "bella carta", 0) is None


# --- copioni: solo i dati dati -----------------------------------------------

def test_scripts_use_only_the_given_data():
    a = _voce("Machamp", "Set Base", "1999-01-09", 5064)
    b = _voce("Machamp", "Skyridge", "2003-05-12", 30063)
    frasi = gi.copione_duello(a, b, 0)
    assert frasi[1] == "Numero uno: Machamp, dal Set Base, del 1999. Sul mercato parte da 50,64 €."
    assert frasi[2] == "Numero due: Machamp, dal set Skyridge, del 2003. Sul mercato parte da 300,63 €."
    assert frasi[-1] == "Scrivi 1 o 2 nei commenti!"

    v = _voce("Gengar", "Fossil", "1999-10-10", 3000)
    opzioni = {"A": 1997, "B": 1998, "C": 1999, "D": 2002}
    domanda, risposta, _ = gi.copione_anno(v, opzioni, "C", 0)
    assert domanda == "In che anno è uscita questa carta? Gengar. A: 1997. B: 1998. C: 1999. D: 2002."
    assert risposta == "Risposta C: il 1999! Gengar è uscita con il set Fossil, il 10 ottobre 1999."

    p = _voce("Chansey", "Set Base")
    assert gi.copione_pokemon(p, {"nome": "Chansey"}, 0)[1] == "È Chansey! Dal Set Base. Era il 1999."

    posti = [gi.Posto(f"Carta {i}", "", "", None, f"Carta {i}, sul mercato da {i} €", str(i)) for i in (5, 4, 3, 2, 1)]
    frasi = gi.copione_classifica("le carte più preziose di Jungle", posti, 0)
    assert frasi[0] == "Top 5: le carte più preziose di Jungle!"
    assert frasi[1] == "Numero cinque: Carta 5, sul mercato da 5 €."
    assert frasi[5] == "E al primo posto: Carta 1, sul mercato da 1 €!"


def test_prices_are_read_aloud():
    from utils import voce
    assert gi.euro(300) == "300 €" and gi.euro(12.5) == "12,50 €" and gi.euro(1234.5) == "1234,50 €"
    assert voce.per_voce(f"parte da {gi.euro(1234.5)}") == "parte da milleduecentotrentaquattro euro e cinquanta"


def test_shop_piece_description():
    from models.db import ArticleCondition
    carta = SimpleNamespace(name="Blastoise", name_it="Blastoise", collection="Base Set", collection_it="Set Base",
                            language="IT", condition="Slightly Played", first_edition=False)
    a = SimpleNamespace(title="Blastoise 2/102", price=89.9, card_collection=None, card_condition=None,
                        category=None, condition=ArticleCondition.USED)
    assert gi.descrivi(a, carta) == "Blastoise, dal Set Base, in condizioni Excellent"
    console = SimpleNamespace(title="Game Boy Color viola", price=60, card_collection=None, card_condition=None,
                              category=SimpleNamespace(name="Console"), condition=ArticleCondition.USED)
    assert gi.descrivi(console, None) == "Game Boy Color viola, console, usato"
    frasi = gi.copione_negozio([(a, carta), (console, None)], True, 0)
    assert frasi[0] == "Due pezzi appena arrivati in negozio!"
    assert frasi[2] == "Numero due: Game Boy Color viola, console, usato. Lo porti a casa a 60 €."
