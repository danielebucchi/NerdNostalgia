"""Le foto dei venduti da piu' di 90 giorni si cancellano (tranne quelle
che usa ancora qualcuno in vendita)."""
from datetime import date, datetime

from models.db import Article, ArticleCondition, ArticleStatus, PersonalCard
from utils import foto_vendute, storage


def test_photos_of_items_sold_over_90_days_ago_are_deleted(db_session, admin_user, tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "UPLOADS_DIR", tmp_path)
    monkeypatch.setitem(storage._SCOPES, "articles", tmp_path / "articles")
    monkeypatch.setitem(storage._SCOPES, "scans", tmp_path / "scans")
    cancellati = []
    monkeypatch.setattr(storage, "delete_file_for_url", lambda u: cancellati.append(u) or True)

    def art(titolo, stato, venduto, immagini):
        a = Article(user_id=admin_user.id, title=titolo, price=5, condition=ArticleCondition.USED, quantity=1,
                    status=stato, sold_at=venduto, images=immagini)
        db_session.add(a)
        db_session.commit()
        return a
    vecchio = art("Vecchio", ArticleStatus.SOLD, datetime(2026, 8, 1), ["/static/articles/1/a.webp"])
    recente = art("Recente", ArticleStatus.SOLD, datetime(2026, 11, 1), ["/static/articles/2/b.webp"])
    in_vendita = art("In vendita", ArticleStatus.PUBLISHED, None, ["/static/scans/9/condivisa.webp"])
    # Copia venduta di una carta da piu' copie: la foto e' anche della carta in vendita
    db_session.add(PersonalCard(name="Pikachu", status="SOLD", sold_date=date(2026, 7, 1),
                                images=["/static/scans/9/condivisa.webp", "/static/scans/9/solo-sua.webp"]))
    db_session.add(PersonalCard(name="Pikachu", status="IN_STOCK", images=["/static/scans/9/condivisa.webp"]))
    db_session.commit()

    esito = foto_vendute.esegui(db_session, oggi=date(2026, 12, 15))
    assert (esito["articoli"], esito["carte"]) == (1, 1)
    assert sorted(cancellati) == ["/static/articles/1/a.webp", "/static/scans/9/solo-sua.webp"]
    db_session.expire_all()
    assert db_session.get(Article, vecchio.id).images == []
    assert db_session.get(Article, recente.id).images == ["/static/articles/2/b.webp"]
    assert db_session.get(Article, in_vendita.id).images == ["/static/scans/9/condivisa.webp"]
    assert foto_vendute.esegui(db_session, oggi=date(2026, 12, 15))["file"] == 0     # gia' fatto
