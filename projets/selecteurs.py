from comptes.models import StatutCompte

from .models import Projet, StatutProjet


def projets_publics():
    """Projets montrés en aperçu à tout le monde : publiés, et dont le porteur n'est
    ni suspendu ni refusé (RG9)."""
    return (Projet.objects
            .filter(statut=StatutProjet.PUBLIE, porteur__statut=StatutCompte.VALIDE)
            .select_related("porteur__profil_porteur")
            .prefetch_related("domaines", "contreparties"))
