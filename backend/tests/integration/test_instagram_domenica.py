"""La domenica: la notizia approvata su Telegram, o l'attualita' dal calendario."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from utils import instagram_domenica as dom
from utils import telegram_admin

RSS = b"""<?xml version="1.0"?><rss><channel>
<item><title>Nuovo set del GCC Pokemon: ecco Machamp</title><link>https://x.it/1</link>
<description>Il set Colpi Danzanti arriva il 23 gennaio con 120 carte.</description>
<pubDate>Wed, 16 Dec 2026 10:00:00 +0100</pubDate></item>
<item><title>Il monitor gaming al minimo storico su Amazon</title><link>https://x.it/2</link>
<description>Offerta Amazon.</description><pubDate>Wed, 16 Dec 2026 11:00:00 +0100</pubDate></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Zelda compie 40 anni</title><link href="https://y.it/z"/><summary>Anniversario.</summary>
<published>2026-12-15T09:00:00Z</published></entry></feed>"""


def test_feed_rss_e_atom_e_filtro_dei_temi():
    rss = dom.leggi_feed("Multiplayer.it", RSS)
    assert [n["titolo"] for n in rss][0] == "Nuovo set del GCC Pokemon: ecco Machamp"
    assert [dom.pertinente(n) for n in rss] == [True, False]      # niente offerte
    atom = dom.leggi_feed("SpazioGames", ATOM)
    assert atom[0]["link"] == "https://y.it/z" and dom.pertinente(atom[0])


def test_il_copione_non_puo_inventare_numeri():
    notizia = dom.leggi_feed("Multiplayer.it", RSS)[0]
    buono = {"titolo": "Arriva Colpi Danzanti", "domanda": "Lo prenderai?",
             "frasi": ["Il nuovo set esce il 23 gennaio.", "Avrà 120 carte.", "C'è anche Machamp!"]}
    assert dom.controlla(buono, notizia) is None
    inventato = dict(buono, frasi=["Il nuovo set costa 4,99 euro a busta.", "Avrà 120 carte.", "Wow."])
    assert "4.99" in dom.controlla(inventato, notizia)
    assert dom.controlla(dict(buono, frasi=[]), notizia) == "copione incompleto"


def test_copione_con_llm(monkeypatch):
    notizia = dom.leggi_feed("Multiplayer.it", RSS)[0]
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    risposta = {"indice": 0, "titolo": "Arriva Colpi Danzanti", "domanda": "Lo prenderai?",
                "frasi": ["Esce il 23 gennaio.", "Con 120 carte.", "E c'è Machamp!"]}
    monkeypatch.setattr(dom, "_chiama_llm", lambda elenco: "Ecco: " + json.dumps(risposta))
    c = dom.copione([notizia])
    assert c["notizia"]["link"] == "https://x.it/1" and c["frasi"][1] == "Con 120 carte."
    monkeypatch.setattr(dom, "_chiama_llm", lambda elenco: '{"indice": null}')
    assert dom.copione([notizia]) is None
    monkeypatch.delenv("GROQ_API_KEY")
    assert dom.copione([notizia]) is None


@pytest.fixture
def telegram(monkeypatch, db_session):
    """Bot finto: registra le chiamate, e getUpdates restituisce `coda`."""
    from helpers.setting import SettingHelper
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    SettingHelper(db=db_session).upsert("telegram_admin_chat_id", "42")
    chiamate, coda = [], []
    monkeypatch.setattr(telegram_admin, "_api", lambda metodo, **d: chiamate.append((metodo, d)) or {})

    class Risposta:
        def __init__(self, dati):
            self.dati = dati

        def json(self):
            return self.dati
    monkeypatch.setattr(telegram_admin.requests, "get",
                        lambda *a, **k: Risposta({"ok": True, "result": list(coda)}))
    return chiamate, coda


def _tasto(update_id, dato, chat=42):
    return {"update_id": update_id, "callback_query": {
        "id": f"cb{update_id}", "data": dato, "from": {"id": chat},
        "message": {"message_id": 7, "chat": {"id": chat}}}}


def test_proposta_approvata_esce_domenica(monkeypatch, db_session, telegram):
    chiamate, coda = telegram
    sabato = date(2026, 12, 19)
    c = {"notizia": dom.leggi_feed("Multiplayer.it", RSS)[0], "titolo": "Arriva Colpi Danzanti",
         "frasi": ["Esce il 23 gennaio."], "domanda": "Lo prenderai?"}
    monkeypatch.setattr(dom, "notizie", lambda: [c["notizia"]])
    monkeypatch.setattr(dom, "copione", lambda elenco: c)
    monkeypatch.setattr(dom, "video_notizia", lambda c, seme, parlato: b"mp4")
    monkeypatch.setattr(dom.instagram_reel, "salva", lambda dati, nome: f"https://api/static/social/{nome}.mp4")
    proposta = dom.proponi(db_session, oggi=sabato)
    assert proposta["domenica"] == "2026-12-20" and proposta["stato"] == "in_attesa"
    metodo, dati = chiamate[0]
    assert metodo == "sendVideo" and dati["chat_id"] == "42"          # in privato, non nel gruppo
    assert dati["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "dom:ok:20261220"

    # Un estraneo preme il tasto: non conta.
    coda.append(_tasto(1, "dom:ok:20261220", chat=99))
    monkeypatch.setattr(dom, "date", type("D", (date,), {"today": staticmethod(lambda: sabato)}))
    assert telegram_admin.leggi_risposte(db_session) == 0
    assert dom._proposta(db_session)["stato"] == "in_attesa"
    coda[:] = [_tasto(2, "dom:ok:20261220")]
    assert telegram_admin.leggi_risposte(db_session) == 1
    assert dom._proposta(db_session)["stato"] == "approvata"
    assert ("sendMessage", {"chat_id": "42", "text": "✅ Perfetto: esce domenica."}) in chiamate

    contenuto = dom.notizia_approvata(db_session, oggi=date(2026, 12, 20))
    assert contenuto[0] == "notizia" and contenuto[3] == ("reel", "https://api/static/social/notizia-20261220.mp4")
    assert dom.notizia_approvata(db_session, oggi=date(2026, 12, 20)) is None     # una volta sola


def test_scartata_o_senza_risposta_esce_il_calendario(monkeypatch, db_session, telegram):
    dom._salva_proposta(db_session, {"domenica": "2026-12-20", "stato": "in_attesa", "url": "u", "didascalia": "d"})
    assert dom.notizia_approvata(db_session, oggi=date(2026, 12, 20)) is None
    monkeypatch.setattr(dom, "set_in_uscita", lambda db: ("uscita", [], "t", ("reel", "v")))
    assert dom.domenica(db_session)[0] == "uscita"


def test_set_in_uscita_dalla_guida_prezzi(monkeypatch, db_session):
    from models.db import PriceGuideSet
    db_session.add(PriceGuideSet(id=1, slug="colpi", name_en="Dancing Strikes", name_it="Colpi Danzanti",
                                 release_date="2026-12-23", updated_at=datetime.now(timezone.utc).replace(tzinfo=None)))
    db_session.commit()
    monkeypatch.setattr(dom.instagram_reel, "monta", lambda slide, seme: b"mp4")
    monkeypatch.setattr(dom.instagram_reel, "salva", lambda dati, nome: nome)
    nome, articoli, testo, media = dom.set_in_uscita(db_session, oggi=date(2026, 12, 20))
    assert nome == "uscita" and "Colpi Danzanti esce il 23/12" in testo and media == ("reel", "uscita-20261220")
    assert dom.set_in_uscita(db_session, oggi=date(2026, 12, 1)) is None
