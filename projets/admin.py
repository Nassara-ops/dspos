from django import forms
from django.contrib import admin, messages

from comptes.admin_outils import RefusAvecMotifMixin, VueSeuleInline, exiger_motif_si_refus

from .models import Contrepartie, ImageProjet, Projet, StatutProjet


class ProjetAdminForm(forms.ModelForm):
    class Meta:
        model = Projet
        fields = ["statut", "motif_refus"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # L'administrateur tranche : publié, refusé ou encore en attente (jamais brouillon).
        self.fields["statut"].choices = [
            (StatutProjet.EN_ATTENTE, StatutProjet.EN_ATTENTE.label),
            (StatutProjet.PUBLIE, StatutProjet.PUBLIE.label),
            (StatutProjet.REFUSE, StatutProjet.REFUSE.label),
        ]

    def clean(self):
        donnees = super().clean()
        exiger_motif_si_refus(self, StatutProjet.REFUSE)
        return donnees


class ContrepartieInline(VueSeuleInline):
    model = Contrepartie


class ImageProjetInline(VueSeuleInline):
    model = ImageProjet


@admin.register(Projet)
class ProjetAdmin(RefusAvecMotifMixin, admin.ModelAdmin):
    form = ProjetAdminForm
    list_display = ("titre", "porteur", "statut", "budget_demande", "ville", "date_creation")
    list_filter = ("statut", "ville", "domaines")
    search_fields = ("titre", "porteur__email", "porteur__nom_complet")
    ordering = ("statut", "-date_creation")  # « en attente » vient avant « publié » et « refusé »
    actions = ["publier_projets", "refuser_avec_motif"]
    readonly_fields = ("porteur", "titre", "description", "domaines", "budget_demande",
                       "ville", "date_evenement", "date_creation", "date_modification")
    fieldsets = (
        ("Projet", {"fields": ("porteur", "titre", "description", "domaines", "budget_demande",
                               "ville", "date_evenement", "date_creation", "date_modification")}),
        ("Validation", {"fields": ("statut", "motif_refus")}),
    )
    inlines = [ContrepartieInline, ImageProjetInline]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        # Les brouillons restent privés : l'administrateur ne voit que les projets soumis.
        return (super().get_queryset(request)
                .exclude(statut=StatutProjet.BROUILLON)
                .select_related("porteur"))

    @admin.action(description="Publier les projets sélectionnés")
    def publier_projets(self, request, queryset):
        nombre = (queryset.filter(statut__in=[StatutProjet.EN_ATTENTE, StatutProjet.REFUSE])
                  .update(statut=StatutProjet.PUBLIE, motif_refus=""))
        self.message_user(request, f"{nombre} projet(s) publié(s).", messages.SUCCESS)

    @admin.action(description="Refuser les projets sélectionnés (avec motif)")
    def refuser_avec_motif(self, request, queryset):
        return self.refuser_en_lot(request, queryset, StatutProjet.EN_ATTENTE,
                                   StatutProjet.REFUSE, "refuser_avec_motif")
