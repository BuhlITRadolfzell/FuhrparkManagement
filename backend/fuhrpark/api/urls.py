from django.urls import path

from . import views

urlpatterns = [
    path("einrichtung/namen", views.namenssuche),
    path("einrichtung/anfordern", views.bindung_anfordern),
    path("ich", views.ich),
    path("abmelden", views.abmelden),
    path("fahrzeuge", views.fahrzeuge),
    path("fahrzeuge/<int:pk>", views.fahrzeug_detail),
    path("fahrzeuge/<int:pk>/zurueckgeben", views.zurueckgeben),
    path("dokumente/<int:pk>", views.dokument, name="api-dokument"),
    path("defektgruppen", views.defektgruppen),
    path("kd-wuensche", views.kd_wuensche),
    path("auftraege", views.auftraege),
    path("nfc/<str:code>/uebernehmen", views.nfc_uebernehmen),
]
