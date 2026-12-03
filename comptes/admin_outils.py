"""Outils communs aux interfaces d'administration des comptes et des projets."""
from django import forms
from django.contrib import admin, messages
from django.template.response import TemplateResponse

MOTIF_OBLIGATOIRE = "Le motif du refus est obligatoire."


class MotifRefusForm(forms.Form):
    motif = forms.CharField(label="Motif du refus", max_length=1000,
                            widget=forms.Textarea(attrs={"rows": 4}))


def exiger_motif_si_refus(formulaire, statut_refuse):
    """À appeler dans clean() d'un formulaire d'admin : un refus doit toujours avoir un motif."""
    donnees = formulaire.cleaned_data
    if donnees.get("statut") == statut_refuse and not (donnees.get("motif_refus") or "").strip():
        formulaire.add_error("motif_refus", MOTIF_OBLIGATOIRE)


class RefusAvecMotifMixin:
    """Ajoute l'étape « motif du refus » devant une action de refus en lot.

    Première requête : on affiche une page qui demande le motif (rien n'est modifié).
    Deuxième requête (« appliquer ») : si le motif est rempli, le refus est enregistré.
    """

    def refuser_en_lot(self, request, queryset, statut_attente, statut_refuse, nom_action):
        cibles = queryset.filter(statut=statut_attente)
        if not cibles.exists():
            self.message_user(request, "Aucun élément en attente dans la sélection.",
                              messages.WARNING)
            return None

        if "appliquer" in request.POST:
            formulaire = MotifRefusForm(request.POST)
            if formulaire.is_valid():
                nombre = cibles.update(statut=statut_refuse,
                                       motif_refus=formulaire.cleaned_data["motif"])
                self.message_user(request, f"{nombre} élément(s) refusé(s).", messages.SUCCESS)
                return None
        else:
            formulaire = MotifRefusForm()

        contexte = {
            **self.admin_site.each_context(request),
            "title": "Refuser avec motif",
            "opts": self.model._meta,
            "form": formulaire,
            "objets": cibles,
            "cles": [objet.pk for objet in cibles],
            "action": nom_action,
            "retour": request.get_full_path(),
        }
        return TemplateResponse(request, "admin/refuser_avec_motif.html", contexte)


class VueSeuleInline(admin.StackedInline):
    """Inline en lecture seule : l'administrateur consulte, il ne modifie pas."""
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False
