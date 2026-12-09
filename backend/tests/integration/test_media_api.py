"""Integration: le foto in JPEG per scaricarle (sul server sono WebP)."""
import io

from PIL import Image


def test_photo_comes_as_jpeg_and_the_copy_is_reused(client, monkeypatch, tmp_path):
    from utils import storage
    monkeypatch.setattr(storage, "UPLOADS_DIR", tmp_path)
    monkeypatch.setitem(storage._SCOPES, "articles", tmp_path / "articles")
    buf = io.BytesIO()
    Image.new("RGBA", (800, 600), (200, 30, 30, 255)).save(buf, format="PNG")
    buf.seek(0)
    url = storage.save_upload("articles", 7, buf, "image/png")[0]

    r = client.get("/api/media/jpeg", params={"url": url})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(r.content)).format == "JPEG"
    copia = storage.path_from_internal_url(url).with_suffix(".jpg")
    assert copia.exists()
    # Cancellando la foto se ne va anche la copia JPEG
    storage.delete_file_for_url(url)
    assert not copia.exists()


def test_only_internal_photos(client):
    r = client.get("/api/media/jpeg", params={"url": "https://example.com/a.webp"})
    assert r.status_code == 404
