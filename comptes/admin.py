from django import forms
from django.contrib import admin, messages

from .admin_outils import RefusAvecMotifMixin, VueSeuleInline, exiger_motif_si_refus
from .models import (Domaine, ProfilPorteur, ProfilSponsor, StatutCompte,
                     TypeCompte, Utilisateur)

admin.site.site_header = "DSPOS · ADMIN"
admin.site.site_title = "DSPOS · Administration"
admin.site.index_title = "Validation et modération"

CONTROLES_PORTEUR = {
    ProfilPorteur.TypePorteur.CLUB: "Club existant · université cohérente",
    ProfilPorteur.TypePorteur.ASSOCIATION: "Association existante",
    ProfilPorteur.TypePorteur.ETUDIANT: "Étudiant de l'université indiquée",
    ProfilPorteur.TypePorteur.STARTUP: "Startup existante",
}


class UtilisateurAdminForm(forms.ModelForm):
    class Meta:
        model = Utilisateur
        fields = ["statut", "motif_refus"]

    def clean(self):
        donnees = super().clean()
        exiger_motif_si_refus(self, StatutCompte.REFUSE)
        return donnees


class ProfilPorteurInline(VueSeuleInline):
    model = ProfilPorteur


class ProfilSponsorInline(VueSeuleInline):
    model = ProfilSponsor


@admin.register(Utilisateur)
class UtilisateurAdmin(RefusAvecMotifMixin, admin.ModelAdmin):
    form = UtilisateurAdminForm
    list_display = ("email", "type_compte", "nom_complet", "infos", "statut", "date_inscription")
    list_filter = ("statut", "type_compte")
    search_fields = ("email", "nom_complet")
    ordering = ("statut", "-date_inscription")  # « en attente » vient en premier
    actions = ["valider_comptes", "refuser_avec_motif", "suspendre_comptes", "reactiver_comptes"]
    readonly_fields = ("email", "type_compte", "nom_complet", "date_inscription",
                       "last_login", "controles")
    fieldsets = (
        ("Compte", {"fields": ("email", "type_compte", "nom_complet",
                               "date_inscription", "last_login")}),
        ("Validation", {"fields": ("controles", "statut", "motif_refus")}),
    )

    # Les comptes se créent par l'inscription, les administrateurs par la commande creer_admin.
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False  # on suspend ou on refuse, on ne supprime pas

    def get_queryset(self, request):
        return (super().get_queryset(request)
                .exclude(type_compte=TypeCompte.ADMIN)
                .select_related("profil_porteur", "profil_sponsor"))

    def get_inlines(self, request, obj):
        if obj is None:
            return []
        if obj.type_compte == TypeCompte.PORTEUR:
            return [ProfilPorteurInline]
        return [ProfilSponsorInline]

    @admin.display(description="Infos")
    def infos(self, compte):
        porteur = getattr(compte, "profil_porteur", None)
        sponsor = getattr(compte, "profil_sponsor", None)
        if porteur:
            return " · ".join(filter(None, [porteur.get_type_porteur_display(),
                                            porteur.nom_organisation, porteur.ville]))
        if sponsor and sponsor.type_sponsor == ProfilSponsor.TypeSponsor.ENTREPRISE:
            return " · ".join(filter(None, [sponsor.nom_officiel, sponsor.matricule_fiscal]))
        if sponsor:
            return " · ".join(filter(None, [sponsor.telephone, sponsor.profession]))
        return "—"

    @admin.display(description="Contrôles à effectuer")
    def controles(self, compte):
        porteur = getattr(compte, "profil_porteur", None)
        sponsor = getattr(compte, "profil_sponsor", None)
        if porteur:
            return CONTROLES_PORTEUR.get(porteur.type_porteur, "Projet sérieux")
        if sponsor and sponsor.type_sponsor == ProfilSponsor.TypeSponsor.ENTREPRISE:
            return "Matricule fiscal valide · site web ou LinkedIn cohérent"
        if sponsor:
            return "Téléphone joint · activité cohérente"
        return "—"

    @admin.action(description="Valider les comptes sélectionnés")
    def valider_comptes(self, request, queryset):
        nombre = (queryset.filter(statut__in=[StatutCompte.EN_ATTENTE, StatutCompte.REFUSE])
                  .update(statut=StatutCompte.VALIDE, motif_refus=""))
        self.message_user(request, f"{nombre} compte(s) validé(s).", messages.SUCCESS)

    @admin.action(description="Refuser les comptes sélectionnés (avec motif)")
    def refuser_avec_motif(self, request, queryset):
        return self.refuser_en_lot(request, queryset, StatutCompte.EN_ATTENTE,
                                   StatutCompte.REFUSE, "refuser_avec_motif")

    @admin.action(description="Suspendre les comptes sélectionnés")
    def suspendre_comptes(self, request, queryset):
        nombre = queryset.filter(statut=StatutCompte.VALIDE).update(statut=StatutCompte.SUSPENDU)
        self.message_user(request, f"{nombre} compte(s) suspendu(s).", messages.SUCCESS)

    @admin.action(description="Réactiver les comptes suspendus")
    def reactiver_comptes(self, request, queryset):
        nombre = queryset.filter(statut=StatutCompte.SUSPENDU).update(statut=StatutCompte.VALIDE)
        self.message_user(request, f"{nombre} compte(s) réactivé(s).", messages.SUCCESS)


@admin.register(Domaine)
class DomaineAdmin(admin.ModelAdmin):
    search_fields = ("nom",)
