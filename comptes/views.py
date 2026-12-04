from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordResetConfirmView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from .models import TypeCompte
from .forms import (ConnexionForm, InscriptionForm, MotDePasseOublieForm,
                    NouveauMotDePasseForm)


def inscription(request):
    if request.user.is_authenticated:
        return redirect("comptes:mon_espace")
    # Les boutons de l'accueil ouvrent le formulaire avec le type déjà choisi (?type=sponsor).
    type_propose = request.GET.get("type")
    initial = {"type_compte": type_propose} if type_propose in ("porteur", "sponsor") else {}
    form = InscriptionForm(request.POST or None, initial=initial)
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
    if request.user.type_compte == TypeCompte.PORTEUR:
        return redirect("mes_projets")
    # Page provisoire pour les sponsors : leur espace complet arrive aux étapes 7 et 8.
    return render(request, "comptes/mon_espace.html")


def mot_de_passe_oublie(request):
    form = MotDePasseOublieForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.envoyer_lien(request)
        # Même réponse que le compte existe ou non : on ne révèle rien.
        return redirect("comptes:reinitialisation_envoyee")
    return render(request, "comptes/mot_de_passe_oublie.html", {"form": form})


def reinitialisation_envoyee(request):
    return render(request, "comptes/reinitialisation_envoyee.html")


class ReinitialiserMotDePasseView(PasswordResetConfirmView):
    """Page ouverte depuis le lien reçu par email : l'utilisateur choisit son mot de passe."""
    form_class = NouveauMotDePasseForm
    template_name = "comptes/reinitialiser.html"
    success_url = reverse_lazy("comptes:reinitialisation_terminee")


def reinitialisation_terminee(request):
    return render(request, "comptes/reinitialisation_terminee.html")
