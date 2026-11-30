from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .forms import ConnexionForm, InscriptionForm


def inscription(request):
    if request.user.is_authenticated:
        return redirect("comptes:mon_espace")
    form = InscriptionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("comptes:inscription_envoyee")
    return render(request, "comptes/inscription.html", {"form": form})


def inscription_envoyee(request):
    return render(request, "comptes/inscription_envoyee.html")


def connexion(request):
    if request.user.is_authenticated:
        return redirect("comptes:mon_espace")
    form = ConnexionForm(request.POST or None, request=request)
    if request.method == "POST" and form.is_valid():
        login(request, form.utilisateur)
        return redirect("comptes:mon_espace")
    return render(request, "comptes/connexion.html", {"form": form})


@require_POST
def deconnexion(request):
    logout(request)
    return redirect("accueil")


@login_required
def mon_espace(request):
    # Page provisoire : remplacée par l'espace porteur (étape 6) et sponsor (étape 7).
    return render(request, "comptes/mon_espace.html")
