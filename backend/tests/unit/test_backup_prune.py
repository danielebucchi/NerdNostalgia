"""Pulizia dei backup: il DB si tiene 30 giorni, gli archivi delle foto 7
(ognuno e' una copia completa: trenta riempivano il disco)."""
import os
import time

from utils import backup


def test_photo_archives_kept_for_a_week_database_for_a_month(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path)
    monkeypatch.setattr(backup, "RETENTION_DAYS", 30)
    monkeypatch.setattr(backup, "UPLOADS_RETENTION_DAYS", 7)

    def file(nome, giorni_fa):
        p = tmp_path / nome
        p.write_bytes(b"x")
        quando = time.time() - giorni_fa * 86400
        os.utime(p, (quando, quando))
    file("uploads-recente.tar.gz", 3)
    file("uploads-vecchio.tar.gz", 10)
    file("nerdnostalgia-10gg.db", 10)
    file("nerdnostalgia-40gg.db", 40)
    backup._prune_old()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["nerdnostalgia-10gg.db", "uploads-recente.tar.gz"]
