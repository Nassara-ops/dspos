from django import forms
from django.conf import settings
from django.contrib.auth import authenticate, password_validation
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from projets.models import GOUVERNORATS

from .models import (Domaine, ProfilPorteur, ProfilSponsor, StatutCompte,
                     TypeCompte, Utilisateur)

TYPES_AVEC_ORGANISATION = {
    ProfilPorteur.TypePorteur.CLUB,
    ProfilPorteur.TypePorteur.ASSOCIATION,
    ProfilPorteur.TypePorteur.STARTUP,
}
TYPES_AVEC_UNIVERSITE = {
    ProfilPorteur.TypePorteur.CLUB,
    ProfilPorteur.TypePorteur.ETUDIANT,
}

CHOIX_TYPE_COMPTE = [
    (TypeCompte.PORTEUR.value, "Porteur de projet"),
    (TypeCompte.SPONSOR.value, "Sponsor"),
]
OBLIGATOIRE = "Ce champ est obligatoire."


class InscriptionForm(forms.Form):
    # Informations communes
    type_compte = forms.ChoiceField(label="Je suis", choices=CHOIX_TYPE_COMPTE,
                                    widget=forms.RadioSelect)
    nom_complet = forms.CharField(label="Nom complet", max_length=150)
    email = forms.EmailField(label="Email")
    mot_de_passe = forms.CharField(label="Mot de passe", widget=forms.PasswordInput)

    # Porteur
    type_porteur = forms.ChoiceField(
        label="Type de porteur", required=False,
        choices=[("", "Choisir…")] + list(ProfilPorteur.TypePorteur.choices))
    nom_organisation = forms.CharField(label="Nom de l'organisation", max_length=150,
                                       required=False)
    universite = forms.CharField(label="Université", max_length=150, required=False)
    ville = forms.ChoiceField(label="Ville / gouvernorat", required=False,
                              choices=[("", "Choisir…")] + GOUVERNORATS)
    description = forms.CharField(label="Description / présentation", required=False,
                                  widget=forms.Textarea(attrs={"rows": 4}))

    # Sponsor
    type_sponsor = forms.ChoiceField(label="Type de sponsor", required=False,
                                     choices=ProfilSponsor.TypeSponsor.choices,
                                     widget=forms.RadioSelect)
    nom_officiel = forms.CharField(label="Nom officiel", max_length=150, required=False)
    matricule_fiscal = forms.CharField(label="Matricule fiscal / n° de registre",
                                       max_length=50, required=False)
    site_web = forms.URLField(label="Site web", required=False)
    telephone = forms.CharField(label="Téléphone", max_length=20, required=False)
    profession = forms.CharField(label="Profession / activité", max_length=100,
                                 required=False)
    linkedin = forms.URLField(label="Profil LinkedIn (facultatif)", required=False)
    domaines = forms.ModelMultipleChoiceField(
        label="Domaines d'intérêt", queryset=Domaine.objects.all(), required=False,
        widget=forms.CheckboxSelectMultiple)
    budget_min = forms.IntegerField(label="Budget minimum (DT)", min_value=0, required=False)
    budget_max = forms.IntegerField(label="Budget maximum (DT)", min_value=0, required=False)

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def clean(self):
        donnees = super().clean()
        type_compte = donnees.get("type_compte")
        email = donnees.get("email")

        # F1.1 : même email possible pour deux types, jamais deux fois le même type
        if type_compte and email and Utilisateur.objects.filter(
                email=email, type_compte=type_compte).exists():
            self.add_error("email", "Un compte de ce type existe déjà avec cet email.")

        mot_de_passe = donnees.get("mot_de_passe")
        if mot_de_passe:
            try:
                password_validation.validate_password(
                    mot_de_passe,
                    Utilisateur(email=email or "", nom_complet=donnees.get("nom_complet", "")))
            except ValidationError as erreur:
                self.add_error("mot_de_passe", erreur)

        if type_compte == TypeCompte.PORTEUR:
            self._verifier_porteur(donnees)
        elif type_compte == TypeCompte.SPONSOR:
            self._verifier_sponsor(donnees)
        return donnees

    def _exiger(self, donnees, champs):
        for champ in champs:
            if not donnees.get(champ) and champ not in self.errors:
                self.add_error(champ, OBLIGATOIRE)

    def _verifier_porteur(self, donnees):
        requis = ["type_porteur", "ville"]
        type_porteur = donnees.get("type_porteur")
        if type_porteur in TYPES_AVEC_ORGANISATION:
            requis.append("nom_organisation")
        if type_porteur in TYPES_AVEC_UNIVERSITE:
            requis.append("universite")
        self._exiger(donnees, requis)

    def _verifier_sponsor(self, donnees):
        type_sponsor = donnees.get("type_sponsor")
        if not type_sponsor:
            self._exiger(donnees, ["type_sponsor"])
        elif type_sponsor == ProfilSponsor.TypeSponsor.ENTREPRISE:
            self._exiger(donnees, ["nom_officiel", "matricule_fiscal"])
        else:
            self._exiger(donnees, ["telephone", "profession"])

        budget_min, budget_max = donnees.get("budget_min"), donnees.get("budget_max")
        if budget_min is not None and budget_max is not None and budget_min > budget_max:
            self.add_error("budget_max", "Le budget maximum doit être supérieur ou égal au minimum.")

    @transaction.atomic
    def save(self):
        d = self.cleaned_data
        utilisateur = Utilisateur.objects.create_user(
            d["email"], d["type_compte"], d["mot_de_passe"], nom_complet=d["nom_complet"])

        if d["type_compte"] == TypeCompte.PORTEUR:
            ProfilPorteur.objects.create(
                utilisateur=utilisateur, type_porteur=d["type_porteur"],
                nom_organisation=d["nom_organisation"], universite=d["universite"],
                ville=d["ville"], description=d["description"])
        else:
            entreprise = d["type_sponsor"] == ProfilSponsor.TypeSponsor.ENTREPRISE
            profil = ProfilSponsor.objects.create(
                utilisateur=utilisateur, type_sponsor=d["type_sponsor"],
                nom_officiel=d["nom_officiel"] if entreprise else "",
                matricule_fiscal=d["matricule_fiscal"] if entreprise else "",
                site_web=d["site_web"] if entreprise else "",
                telephone="" if entreprise else d["telephone"],
                profession="" if entreprise else d["profession"],
                linkedin=d["linkedin"], budget_min=d["budget_min"], budget_max=d["budget_max"])
            profil.domaines.set(d["domaines"])
        return utilisateur


class ConnexionForm(forms.Form):
    email = forms.EmailField(label="Email")
    type_compte = forms.ChoiceField(label="Type de compte", choices=CHOIX_TYPE_COMPTE)
    mot_de_passe = forms.CharField(label="Mot de passe", widget=forms.PasswordInput)

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request
        self.utilisateur = None

    def clean(self):
        donnees = super().clean()
        if self.errors:
            return donnees
        utilisateur = authenticate(
            self.request, email=donnees["email"], type_compte=donnees["type_compte"],
            password=donnees["mot_de_passe"])
        if utilisateur is None:
            raise ValidationError("Email, type de compte ou mot de passe incorrect.")
        # Le message explicite n'est donné qu'après un mot de passe correct (F1.2, F6.2).
        if utilisateur.statut == StatutCompte.EN_ATTENTE:
            raise ValidationError("Votre compte est en attente de validation par un "
                                  "administrateur. Vous pourrez vous connecter dès qu'il sera validé.")
        if utilisateur.statut == StatutCompte.REFUSE:
            motif = f" Motif : {utilisateur.motif_refus}" if utilisateur.motif_refus else ""
            raise ValidationError("Votre compte a été refusé." + motif)
        if utilisateur.statut == StatutCompte.SUSPENDU:
            raise ValidationError("Votre compte est suspendu.")
        self.utilisateur = utilisateur
        return donnees


class MotDePasseOublieForm(forms.Form):
    """Demande de lien de réinitialisation : email + type de compte, comme à la connexion (RG13)."""
    email = forms.EmailField(label="Email")
    type_compte = forms.ChoiceField(label="Type de compte", choices=CHOIX_TYPE_COMPTE)

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def envoyer_lien(self, request):
        """Envoie le lien si le compte existe. Ne révèle jamais si le compte existe ou non."""
        try:
            utilisateur = Utilisateur.objects.get(
                email=self.cleaned_data["email"], type_compte=self.cleaned_data["type_compte"])
        except Utilisateur.DoesNotExist:
            return
        uid = urlsafe_base64_encode(force_bytes(utilisateur.pk))
        jeton = default_token_generator.make_token(utilisateur)
        lien = request.build_absolute_uri(reverse("comptes:reinitialiser", args=[uid, jeton]))
        corps = render_to_string("comptes/email_reinitialisation.txt", {
            "utilisateur": utilisateur, "lien": lien,
            "duree": settings.PASSWORD_RESET_TIMEOUT // 60})
        send_mail("DSPOS · Réinitialisation de votre mot de passe", corps, None,
                  [utilisateur.email])


class NouveauMotDePasseForm(forms.Form):
    """Choix du nouveau mot de passe par l'utilisateur lui-même (un seul champ + bouton œil)."""
    mot_de_passe = forms.CharField(label="Nouveau mot de passe", widget=forms.PasswordInput)

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_mot_de_passe(self):
        mot_de_passe = self.cleaned_data["mot_de_passe"]
        password_validation.validate_password(mot_de_passe, self.user)
        return mot_de_passe

    def save(self, commit=True):
        self.user.set_password(self.cleaned_data["mot_de_passe"])
        if commit:
            self.user.save()
        return self.user
