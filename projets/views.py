from django.shortcuts import render

from .selecteurs import projets_publics


def accueil(request):
    return render(request, "accueil.html", {"projets_recents": projets_publics()[:3]})


def catalogue(request):
    # Version de base : liste des projets publiés. Recherche, filtres et fiche détaillée : étape 7.
    return render(request, "projets/catalogue.html", {"projets": projets_publics()})
