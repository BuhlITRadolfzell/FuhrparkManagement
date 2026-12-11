"""Anmeldung der Mitarbeiter über das gebundene Handy (Geräteschlüssel im Cookie)."""

from django.conf import settings
from django.utils import timezone
from rest_framework import authentication, permissions

from .models import Geraet, hash_wert


class GeraeteBenutzer:
    """Minimaler Benutzer für DRF: der Mitarbeiter hinter dem Gerät."""

    is_authenticated = True

    def __init__(self, geraet):
        self.geraet = geraet
        self.mitarbeiter = geraet.mitarbeiter

    def __str__(self):
        return str(self.mitarbeiter)


def geraet_aus_request(request):
    schluessel = request.COOKIES.get(settings.GERAET_COOKIE_NAME)
    if not schluessel:
        return None
    geraet = (
        Geraet.objects.select_related("mitarbeiter")
        .filter(schluessel_hash=hash_wert(schluessel), gesperrt=False, mitarbeiter__aktiv=True)
        .first()
    )
    if geraet is None:
        return None
    jetzt = timezone.now()
    # Höchstens alle 10 Minuten schreiben, um die Datenbank zu schonen.
    if not geraet.zuletzt_gesehen or (jetzt - geraet.zuletzt_gesehen).total_seconds() > 600:
        geraet.zuletzt_gesehen = jetzt
        geraet.save(update_fields=["zuletzt_gesehen"])
    getattr(request, "_request", request)._fp_geraet_schluessel = schluessel
    return geraet


def geraet_cookie_setzen(response, schluessel):
    response.set_cookie(
        settings.GERAET_COOKIE_NAME,
        schluessel,
        max_age=settings.GERAET_COOKIE_TAGE * 24 * 60 * 60,
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="Strict",
        path="/",
    )
    return response


class GeraetAuthentication(authentication.BaseAuthentication):
    def authenticate(self, request):
        geraet = geraet_aus_request(request)
        if geraet is None:
            return None
        return (GeraeteBenutzer(geraet), geraet)

    def authenticate_header(self, request):
        # Sorgt für 401 statt 403, damit die App die Einrichtung anzeigen kann.
        return "Geraet"


class IstMitarbeiter(permissions.BasePermission):
    def has_permission(self, request, view):
        return isinstance(request.user, GeraeteBenutzer)


class CookieVerlaengernMiddleware:
    """Verlängert den Geräte-Cookie bei jeder Nutzung (gleitende Gültigkeit)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        schluessel = getattr(request, "_fp_geraet_schluessel", None)
        if schluessel and settings.GERAET_COOKIE_NAME not in response.cookies:
            geraet_cookie_setzen(response, schluessel)
        return response
