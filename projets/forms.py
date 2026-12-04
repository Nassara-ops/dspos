from django import forms
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory
from django.utils import timezone

from comptes.models import Domaine, ProfilPorteur

from .budget import TRANCHES
from .models import GOUVERNORATS, Contrepartie, ImageProjet, Projet

TAILLE_MAX_IMAGE = 5 * 1024 * 1024  # 5 Mo par image ; le nombre d'images n'est pas limité
CHAMPS_IMPORTANTS = {"titre", "description", "budget_demande"}  # RG3


class SelectionMultipleFichiers(forms.ClearableFileInput):
    allow_multiple_selected = True


class ImagesMultiples(forms.FileField):
    """Champ qui accepte une ou plusieurs images ; chacune est vérifiée avec Pillow."""
    widget = SelectionMultipleFichiers

    def clean(self, data, initial=None):
        fichiers = data if isinstance(data, (list, tuple)) else [data]
        verificateur = forms.ImageField()
        images = []
        for fichier in fichiers:
            if not fichier:
                continue
            if fichier.size > TAILLE_MAX_IMAGE:
                raise ValidationError(f"« {fichier.name} » dépasse 5 Mo.")
            images.append(verificateur.clean(fichier))
        return images


class ProjetForm(forms.ModelForm):
    budget_demande = forms.IntegerField(label="Budget demandé (DT)", min_value=1)
    images = ImagesMultiples(
        label="Images", required=False,
        help_text="Une ou plusieurs images, 5 Mo maximum chacune (JPG, PNG, GIF, WebP).")
    images_a_retirer = forms.ModelMultipleChoiceField(
        queryset=ImageProjet.objects.none(), required=False,
        widget=forms.CheckboxSelectMultiple, label="Images à retirer")

    class Meta:
        model = Projet
        fields = ["titre", "description", "domaines", "budget_demande", "ville", "date_evenement"]
        labels = {
            "titre": "Titre du projet", "description": "Description", "domaines": "Domaines",
            "ville": "Ville / gouvernorat",
            "date_evenement": "Date de l'événement (facultatif)",
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 6}),
            "domaines": forms.CheckboxSelectMultiple,
            "date_evenement": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, complet=True, **kwargs):
        """complet=False pour un brouillon : domaines et paliers ne sont exigés qu'à la soumission (RG4)."""
        super().__init__(*args, **kwargs)
        self.fields["domaines"].required = complet
        self.fields["domaines"].error_messages["required"] = "Choisissez au moins un domaine."
        self.fields["ville"].choices = [("", "Choisir…")] + GOUVERNORATS
        if self.instance.pk:
            self.fields["images_a_retirer"].queryset = self.instance.images.all()
        else:
            del self.fields["images_a_retirer"]

    def clean_date_evenement(self):
        date = self.cleaned_data.get("date_evenement")
        if date and "date_evenement" in self.changed_data and date < timezone.localdate():
            raise ValidationError("La date de l'événement ne peut pas être dans le passé.")
        return date

    def a_change_un_champ_important(self):
        return bool(CHAMPS_IMPORTANTS & set(self.changed_data))


class PalierForm(forms.ModelForm):
    montant = forms.IntegerField(label="Montant (DT)", min_value=1)

    class Meta:
        model = Contrepartie
        fields = ["titre", "description", "montant"]
        labels = {"titre": "Titre du palier", "description": "Ce que reçoit le sponsor"}
        widgets = {
            "titre": forms.TextInput(attrs={"placeholder": "Palier Bronze"}),
            "description": forms.Textarea(attrs={"rows": 3, "placeholder": "Logo sur l'affiche"}),
        }


def fabrique_paliers(*, complet):
    """Formulaire de paliers : au moins un palier est exigé à la soumission seulement (RG4)."""
    return inlineformset_factory(
        Projet, Contrepartie, form=PalierForm, extra=1, can_delete=True,
        min_num=1 if complet else 0, validate_min=complet)


MESSAGES_PALIERS = {"too_few_forms": "Ajoutez au moins un palier de contreparties."}


class FiltresCatalogueForm(forms.Form):
    """Recherche et filtres du catalogue (F3.2, F3.3), lus dans l'adresse (méthode GET)."""
    q = forms.CharField(label="Rechercher un projet, un club, une ville", max_length=100,
                        required=False)
    domaines = forms.ModelMultipleChoiceField(
        label="Domaine", queryset=Domaine.objects.all(), required=False,
        widget=forms.CheckboxSelectMultiple)
    budget = forms.ChoiceField(
        label="Budget (tranche)", required=False,
        choices=[("", "Toutes les tranches")] + [(code, libelle) for code, libelle, _, _ in TRANCHES])
    region = forms.ChoiceField(
        label="Région", required=False,
        choices=[("", "Toutes les régions")] + GOUVERNORATS)
    types_porteur = forms.MultipleChoiceField(
        label="Type de porteur", required=False, choices=ProfilPorteur.TypePorteur.choices,
        widget=forms.CheckboxSelectMultiple)
    tri = forms.ChoiceField(
        label="Trier par", required=False,
        choices=[("recents", "Plus récents"), ("anciens", "Plus anciens"), ("titre", "Titre (A → Z)")])
