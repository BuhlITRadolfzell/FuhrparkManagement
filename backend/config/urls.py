from django.contrib import admin
from django.urls import include, path

from fuhrpark import views

admin.site.site_header = "Fuhrpark-Verwaltung"
admin.site.site_title = "Fuhrpark"
admin.site.index_title = "Übersicht"

urlpatterns = [
    path("verwaltung/datei/<str:art>/<int:pk>", views.verwaltung_datei, name="verwaltung-datei"),
    path("verwaltung/nfc-qr/<int:pk>.svg", views.nfc_qr, name="nfc-qr"),
    path("verwaltung/", admin.site.urls),
    path("api/", include("fuhrpark.api.urls")),
    path("e/<str:token>", views.bindung_bestaetigen, name="bindung-bestaetigen"),
    path("status/<str:token>", views.statusseite, name="statusseite"),
]
