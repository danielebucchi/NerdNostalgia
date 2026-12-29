"""
Costruisce il catalogo dei videogiochi: codice stampato → titolo, regione,
lingue. Lo usa utils/videogiochi.cerca_nel_catalogo per compilare la scheda
dal codice letto nelle foto (o scritto a mano).

Le fonti sono gli elenchi di libretro-database (GitHub), che raccolgono
Redump (dischi Sony, Sega, Xbox), GameTDB (DS, 3DS, Switch, Wii, Wii U,
GameCube) e No-Intro (cartucce). Si scaricano una volta, se ne tiene solo
quello che serve e si salva compresso in src/dati/catalogo_videogiochi.json.gz,
che sta nel repository: il sito non scarica niente.

Uso (dalla cartella backend):
    python scripts/catalogo_videogiochi.py
Da rifare ogni tanto per i giochi nuovi.
"""
import gzip
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from utils.videogiochi import chiave_catalogo  # noqa: E402

BASE = "https://raw.githubusercontent.com/libretro/libretro-database/master/metadat/"
USCITA = Path(__file__).resolve().parents[1] / "src" / "dati" / "catalogo_videogiochi.json.gz"

# (file nell'archivio, piattaforma come la scrive utils/videogiochi)
FONTI = [
    ("redump/Sony - PlayStation.dat", "PlayStation"),
    ("redump/Sony - PlayStation 2.dat", "PlayStation 2"),
    ("redump/Sony - PlayStation 3.dat", "PlayStation 3"),
    ("redump/Sony - PlayStation Portable.dat", "PSP"),
    ("redump/Microsoft - Xbox.dat", "Xbox"),
    ("redump/Microsoft - Xbox 360.dat", "Xbox 360"),
    ("redump/Sega - Dreamcast.dat", "Dreamcast"),
    ("redump/Sega - Saturn.dat", "Sega Saturn"),
    ("gametdb/Nintendo - GameCube.dat", "GameCube"),
    ("gametdb/Nintendo - Wii.dat", "Wii"),
    ("gametdb/Nintendo - Wii U.dat", "Wii U"),
    ("gametdb/Nintendo - Nintendo DS.dat", "Nintendo DS"),
    ("gametdb/Nintendo - Nintendo 3DS.dat", "Nintendo 3DS"),
    ("gametdb/Nintendo - Nintendo Switch.dat", "Nintendo Switch"),
    ("serial/Nintendo - Game Boy.dat", "Game Boy"),
    ("serial/Nintendo - Game Boy Color.dat", "Game Boy Color"),
    ("serial/Nintendo - Game Boy Advance.dat", "Game Boy Advance"),
    ("serial/Nintendo - Nintendo 64.dat", "Nintendo 64"),
    ("serial/Nintendo - Super Nintendo Entertainment System.dat", "Super Nintendo"),
    ("serial/Nintendo - Nintendo Entertainment System.dat", "NES"),
    ("serial/Sega - Mega Drive - Genesis.dat", "Mega Drive"),
    ("serial/Sega - Master System - Mark III.dat", "Master System"),
    ("serial/Sega - Game Gear.dat", "Game Gear"),
]

RE_GIOCO = re.compile(r"^game \($(.*?)^\)$", re.M | re.S)
RE_CAMPO = {k: re.compile(rf'^\s*{k} "([^"]*)"', re.M) for k in ("name", "comment", "region", "language", "serial")}


def _scarica(nome: str) -> str:
    url = BASE + urllib.parse.quote(nome)
    with urllib.request.urlopen(url, timeout=120) as r:  # noqa: S310 — URL fisso, GitHub
        return r.read().decode("utf-8", errors="replace")


def _campo(blocco: str, chiave: str) -> str:
    m = RE_CAMPO[chiave].search(blocco)
    return m.group(1).strip() if m else ""


def voci(testo: str, piattaforma: str):
    """(chiave, voce) per ogni codice di ogni gioco dell'elenco."""
    for m in RE_GIOCO.finditer(testo):
        blocco = m.group(1)
        titolo = _campo(blocco, "name") or _campo(blocco, "comment")
        seriali = _campo(blocco, "serial")
        if not titolo or not seriali:
            continue
        voce = {"t": titolo}
        regione, lingue = _campo(blocco, "region"), _campo(blocco, "language")
        if regione:
            voce["r"] = regione
        if lingue:
            voce["l"] = lingue
        for seriale in re.split(r"\s*[,;]\s*", seriali):
            chiave = chiave_catalogo(seriale, piattaforma)
            if chiave:
                yield chiave, voce


def main() -> None:
    catalogo: dict = {}
    for nome, piattaforma in FONTI:
        testo = _scarica(nome)
        prima = sum(len(v) for v in catalogo.values())
        per_piattaforma = catalogo.setdefault(piattaforma, {})
        for chiave, voce in voci(testo, piattaforma):
            # La prima voce per codice: negli elenchi le edizioni base vengono
            # prima delle revisioni.
            per_piattaforma.setdefault(chiave, voce)
        print(f"{piattaforma:18} {sum(len(v) for v in catalogo.values()) - prima:6} codici  ({nome})")
    USCITA.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(USCITA, "wt", encoding="utf-8") as f:
        json.dump(catalogo, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Scritto {USCITA} ({USCITA.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
