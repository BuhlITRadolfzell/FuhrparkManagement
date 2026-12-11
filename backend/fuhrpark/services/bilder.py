"""Fotos prüfen, verkleinern und ohne Metadaten (z. B. GPS) als JPEG speichern."""

import io

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_KANTE = 2000
MAX_BYTES = 15 * 1024 * 1024


class BildFehler(ValueError):
    pass


def bild_aufbereiten(upload) -> ContentFile:
    if upload.size > MAX_BYTES:
        raise BildFehler("Das Foto ist zu groß (max. 15 MB).")
    try:
        bild = Image.open(upload)
        bild.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise BildFehler("Die Datei ist kein lesbares Foto.") from exc
    bild = ImageOps.exif_transpose(bild)
    if bild.mode not in ("RGB", "L"):
        bild = bild.convert("RGB")
    bild.thumbnail((MAX_KANTE, MAX_KANTE))
    puffer = io.BytesIO()
    bild.save(puffer, format="JPEG", quality=82, optimize=True)
    return ContentFile(puffer.getvalue(), name="foto.jpg")
