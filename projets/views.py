from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from comptes.decorateurs import porteur_requis, sponsor_requis
from comptes.models import StatutCompte, TypeCompte, Utilisateur

from .forms import MESSAGES_PALIERS, FiltresCatalogueForm, ProjetForm, fabrique_paliers
from .images import reduire_image
from .models import ImageProjet, Projet, StatutProjet
from .selecteurs import projets_publics, rechercher_projets


# ---------- Pages publiques ----------
def accueil(request):
    comptes_valides = Utilisateur.objects.filter(statut=StatutCompte.VALIDE)
    statistiques = {
        "projets": projets_publics().count(),
        "porteurs": comptes_valides.filter(type_compte=TypeCompte.PORTEUR).count(),
        "sponsors": comptes_valides.filter(type_compte=TypeCompte.SPONSOR).count(),
    }
    return render(request, "accueil.html", {
        "projets_recents": projets_publics()[:3], "statistiques": statistiques})


def catalogue(request):
    filtres = FiltresCatalogueForm(request.GET)
    filtres.is_valid()  # une valeur invalide dans l'adresse est simplement ignorée
    choix = filtres.cleaned_data
    projets = rechercher_projets(
        termes=choix.get("q", ""), domaines=choix.get("domaines") or (),
        tranche=choix.get("budget", ""), region=choix.get("region", ""),
        types_porteur=choix.get("types_porteur") or (), tri=choix.get("tri") or "recents")
    nombre_filtres = sum(1 for cle in ("q", "domaines", "budget", "region", "types_porteur")
                         if choix.get(cle))
    return render(request, "projets/catalogue.html", {
        "projets": projets, "filtres": filtres, "nombre_filtres": nombre_filtres})


@sponsor_requis
def fiche_projet(request, pk):
    """Fiche détaillée avec les contreparties : réservée aux sponsors validés (RG5, RG14)."""
    projet = get_object_or_404(projets_publics().prefetch_related("images"), pk=pk)
    return render(request, "projets/fiche_projet.html", {"projet": projet})


# ---------- Espace porteur (RG2 : un porteur ne voit et ne modifie que ses propres projets) ----------
@porteur_requis
def mes_projets(request):
    projets = request.user.projets.prefetch_related("contreparties", "images")
    return render(request, "projets/mes_projets.html", {"projets": projets})


@porteur_requis
def creer_projet(request):
    return _formulaire_projet(request, None)


@porteur_requis
def modifier_projet(request, pk):
    projet = get_object_or_404(Projet, pk=pk, porteur=request.user)  # 404 : on ne révèle rien
    return _formulaire_projet(request, projet)


@porteur_requis
@require_http_methods(["GET", "POST"])
def supprimer_projet(request, pk):
    projet = get_object_or_404(Projet, pk=pk, porteur=request.user)
    if request.method == "POST":
        for image in projet.images.all():
            image.image.delete(save=False)  # supprime aussi le fichier sur le disque
        titre = projet.titre
        projet.delete()
        messages.success(request, f"Le projet « {titre} » a été supprimé.")
        return redirect("mes_projets")
    return render(request, "projets/projet_supprimer.html", {"projet": projet})


def _action_demandee(request, statut_avant):
    """brouillon, soumettre ou enregistrer : ce que permet le statut actuel du projet."""
    action = request.POST.get("action", "")
    brouillon = statut_avant in (None, StatutProjet.BROUILLON)
    if action == "brouillon" and brouillon:
        return "brouillon"
    if action == "soumettre" and statut_avant in (None, StatutProjet.BROUILLON, StatutProjet.REFUSE):
        return "soumettre"
    return "brouillon" if brouillon else "enregistrer"


def _formulaire_projet(request, projet):
    nouveau = projet is None
    statut_avant = None if nouveau else projet.statut

    if request.method == "POST":
        action = _action_demandee(request, statut_avant)
        complet = action != "brouillon"
        form = ProjetForm(request.POST, request.FILES, instance=projet, complet=complet)
        paliers = fabrique_paliers(complet=complet)(
            request.POST, instance=form.instance, prefix="paliers",
            error_messages=MESSAGES_PALIERS)
        if form.is_valid() and paliers.is_valid():
            _enregistrer(request, form, paliers, action, statut_avant)
            return redirect("mes_projets")
    else:
        form = ProjetForm(instance=projet, complet=False)
        paliers = fabrique_paliers(complet=False)(
            instance=projet or Projet(), prefix="paliers")

    return render(request, "projets/projet_formulaire.html", {
        "projet": projet, "nouveau": nouveau, "form": form, "paliers": paliers})


@transaction.atomic
def _enregistrer(request, form, paliers, action, statut_avant):
    renvoye_en_validation = False
    if action == "brouillon":
        statut = StatutProjet.BROUILLON
    elif action == "soumettre":
        statut = StatutProjet.EN_ATTENTE
    elif statut_avant == StatutProjet.PUBLIE and form.a_change_un_champ_important():
        statut = StatutProjet.EN_ATTENTE  # RG3
        renvoye_en_validation = True
    else:
        statut = statut_avant

    projet = form.save(commit=False)
    projet.porteur = request.user
    projet.statut = statut
    if statut != StatutProjet.REFUSE:
        projet.motif_refus = ""
    projet.save()
    form.save_m2m()
    paliers.instance = projet
    paliers.save()

    for image in form.cleaned_data["images"]:
        ImageProjet.objects.create(projet=projet, image=reduire_image(image))
    for image in form.cleaned_data.get("images_a_retirer", []):
        image.image.delete(save=False)
        image.delete()

    if action == "brouillon":
        messages.success(request, "Brouillon enregistré.")
    elif action == "soumettre":
        messages.success(request, "Projet soumis : il est en attente de validation par un administrateur.")
    else:
        messages.success(request, "Modifications enregistrées.")
    if renvoye_en_validation:
        messages.warning(request, "Cette modification importante renvoie le projet en validation : "
                                  "il n'apparaît plus dans le catalogue jusqu'à sa nouvelle validation.")
