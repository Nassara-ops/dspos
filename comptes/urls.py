from django.urls import path

from . import views

app_name = "comptes"

urlpatterns = [
    path("inscription/", views.inscription, name="inscription"),
    path("inscription/envoyee/", views.inscription_envoyee, name="inscription_envoyee"),
    path("connexion/", views.connexion, name="connexion"),
    path("deconnexion/", views.deconnexion, name="deconnexion"),
    path("mon-espace/", views.mon_espace, name="mon_espace"),
    path("mot-de-passe-oublie/", views.mot_de_passe_oublie, name="mot_de_passe_oublie"),
    path("mot-de-passe-oublie/envoye/", views.reinitialisation_envoyee,
         name="reinitialisation_envoyee"),
    path("reinitialiser/<uidb64>/<token>/", views.ReinitialiserMotDePasseView.as_view(),
         name="reinitialiser"),
    path("reinitialiser/termine/", views.reinitialisation_terminee,
         name="reinitialisation_terminee"),
]
