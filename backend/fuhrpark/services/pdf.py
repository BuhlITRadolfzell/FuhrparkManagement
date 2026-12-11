"""PDF-Bericht eines Auftrags erzeugen."""

import base64
import mimetypes

from django.core.files.base import ContentFile
from django.template.loader import render_to_string
from django.utils import timezone

from ..models import Auftrag, Einstellungen


def _data_uri(feld):
    if not feld:
        return ""
    with feld.open("rb") as f:
        inhalt = f.read()
    typ = mimetypes.guess_type(feld.name)[0] or "image/jpeg"
    return f"data:{typ};base64,{base64.b64encode(inhalt).decode()}"


def bericht_pdf(auftrag: Auftrag) -> bytes:
    from weasyprint import HTML

    kontext = {
        "a": auftrag,
        "einstellungen": Einstellungen.laden(),
        "fotos": [_data_uri(f.datei) for f in auftrag.fotos.all()],
        "erstellt": timezone.localtime(),
    }
    html = render_to_string("fuhrpark/bericht.html", kontext)
    return HTML(string=html).write_pdf()


def bericht_speichern(auftrag: Auftrag) -> bytes:
    inhalt = bericht_pdf(auftrag)
    if auftrag.bericht:
        auftrag.bericht.delete(save=False)
    auftrag.bericht.save(f"{auftrag.nummer}.pdf", ContentFile(inhalt), save=True)
    return inhalt
