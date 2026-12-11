import ipaddress

from django.conf import settings
from django.http import HttpResponseForbidden


def client_ip(request):
    """Echte Client-IP. Caddy hängt die IP des Clients an X-Forwarded-For an."""
    if settings.VERTRAUTE_PROXIES > 0:
        weitergeleitet = request.META.get("HTTP_X_FORWARDED_FOR", "")
        teile = [t.strip() for t in weitergeleitet.split(",") if t.strip()]
        if len(teile) >= settings.VERTRAUTE_PROXIES:
            return teile[-settings.VERTRAUTE_PROXIES]
    return request.META.get("REMOTE_ADDR", "")


class ClientIpMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.client_ip = client_ip(request)
        # DRF-Throttling liest REMOTE_ADDR bzw. X-Forwarded-For; wir setzen die geprüfte IP.
        if request.client_ip:
            request.META["REMOTE_ADDR"] = request.client_ip
            request.META.pop("HTTP_X_FORWARDED_FOR", None)
        return self.get_response(request)


def ist_intern(ip):
    try:
        adresse = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(adresse in netz for netz in settings.VERWALTUNG_NETZE)


class VerwaltungNurIntern:
    """Die Verwaltung (/verwaltung/) ist nur aus den konfigurierten Netzen erreichbar."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/verwaltung") and not ist_intern(request.client_ip):
            return HttpResponseForbidden(
                "Die Verwaltung ist nur aus dem Firmennetz oder per VPN erreichbar."
            )
        return self.get_response(request)
