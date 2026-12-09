"""
Foto in JPEG per scaricarle: sul server sono WebP, che molti posti
(Vinted da computer, Foto di Windows) non aprono, e convertirle sul
telefono era il passaggio lento di "Scarica foto".
"""
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from utils import storage

router = APIRouter(prefix="/api/media", tags=["media"])


@router.get("/jpeg")
def jpeg(url: str = Query(..., max_length=500)):
    """La foto interna `url` in JPEG. Le foto sono pubbliche (stanno gia'
    su /static), quindi nemmeno questo chiede l'accesso."""
    try:
        path = storage.jpeg_for_url(url)
    except Exception as exc:  # noqa: BLE001 — immagine rovinata
        raise HTTPException(422, f"Foto non convertibile: {exc}") from exc
    if path is None:
        raise HTTPException(404, "Foto non trovata")
    return FileResponse(path, media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=86400"})
