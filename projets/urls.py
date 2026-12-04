from django.urls import path

from . import views

urlpatterns = [
    path("catalogue/", views.catalogue, name="catalogue"),
    path("projets/<int:pk>/", views.fiche_projet, name="fiche_projet"),
    path("mes-projets/", views.mes_projets, name="mes_projets"),
    path("mes-projets/nouveau/", views.creer_projet, name="creer_projet"),
    path("mes-projets/<int:pk>/modifier/", views.modifier_projet, name="modifier_projet"),
    path("mes-projets/<int:pk>/supprimer/", views.supprimer_projet, name="supprimer_projet"),
]
