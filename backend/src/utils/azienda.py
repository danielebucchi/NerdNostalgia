"""
Dati del venditore in fondo alle email (art. 7 e 8 D.Lgs. 70/2003: chi
manda comunicazioni commerciali deve essere identificabile).

SEGNAPOSTO da compilare: gli stessi di frontend/src/lib/azienda.ts, che li
mostra nel footer del sito. Cambiandone uno, va cambiato in entrambi.
"""
RAGIONE_SOCIALE = "[RAGIONE SOCIALE]"
SEDE = "[INDIRIZZO DELLA SEDE]"
PIVA = "[PARTITA IVA]"


def firma() -> str:
    """Una riga: "Mario Rossi, ditta individuale · Via … · P.IVA …"."""
    return f"{RAGIONE_SOCIALE} · {SEDE} · P.IVA {PIVA}"
