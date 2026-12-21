"""Controllo condizioni: le carte lontane dalla misura, e "va bene cosi'"."""
from models.db import PersonalCard


def _carta(db, nome, condizione, stimata):
    c = PersonalCard(name=nome, game_id=5, language="it", condition=condizione, collection="Base Set",
                     misure_condizione={"epoca": "vintage", "immagini": ["/static/f.webp", "/static/r.webp"],
                                        "retro": {"affidabile": True, "angoli": {"alto_sx": 1.0, "basso_dx": 9.5}},
                                        "stima": {"condizione": stimata, "motivo": "angolo peggiore basso dx 9.5%"}})
    db.add(c)
    db.commit()
    return c


def test_lista_e_va_bene_cosi(client, admin_headers, db_session):
    lontana = _carta(db_session, "Charizard", "Near Mint", "Played")
    _carta(db_session, "Pikachu", "Near Mint", "Slightly Played")     # un grado: solo a richiesta
    _carta(db_session, "Gengar", "Poor", "Played")                     # Played e Poor: stesso grado
    righe = client.get("/api/card-scanner/controllo-condizioni", headers=admin_headers).json()
    assert [r["nome"] for r in righe] == ["Charizard"]
    assert righe[0]["distanza"] == 3 and righe[0]["angolo_peggiore"] == "basso_dx" and righe[0]["retro"] == "/static/r.webp"
    tutte = client.get("/api/card-scanner/controllo-condizioni?min_distanza=1", headers=admin_headers).json()
    assert {r["nome"] for r in tutte} == {"Charizard", "Pikachu"}

    r = client.post(f"/api/card-scanner/cards/{lontana.id}/condizione-ok", headers=admin_headers)
    assert r.status_code == 204
    assert client.get("/api/card-scanner/controllo-condizioni", headers=admin_headers).json() == []
    # Cambiata la condizione, la conferma vecchia non vale piu'.
    db_session.refresh(lontana)
    lontana.condition = "Slightly Played"
    db_session.commit()
    tutte = client.get("/api/card-scanner/controllo-condizioni?min_distanza=1", headers=admin_headers).json()
    assert "Charizard" in {r["nome"] for r in tutte}
