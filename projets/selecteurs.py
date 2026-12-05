import unicodedata

from comptes.models import StatutCompte

from .budget import bornes
from .models import Projet, StatutProjet


def projets_publics():
    """Projets montrés en aperçu à tout le monde : publiés, et dont le porteur n'est
    ni suspendu ni refusé (RG1, RG7, RG9)."""
    return (Projet.objects
            .filter(statut=StatutProjet.PUBLIE, porteur__statut=StatutCompte.VALIDE)
            .select_related("porteur__profil_porteur")
            .prefetch_related("domaines", "contreparties", "images"))


def normaliser(texte):
    """Minuscules sans accents : « École » et « ecole » se trouvent mutuellement."""
    decompose = unicodedata.normalize("NFKD", texte.casefold())
    return "".join(c for c in decompose if not unicodedata.combining(c))


def _texte_recherchable(projet):
    """Seuls les champs de l'aperçu public sont cherchés : chercher dans la description
    permettrait à un visiteur de deviner son contenu mot par mot (RG14)."""
    profil = getattr(projet.porteur, "profil_porteur", None)
    morceaux = [projet.titre, projet.ville, *(domaine.nom for domaine in projet.domaines.all())]
    if profil:
        morceaux += [profil.nom_organisation, profil.get_type_porteur_display()]
    return normaliser(" ".join(morceaux))


def rechercher_projets(*, termes="", domaines=(), tranche="", region="", types_porteur=(),
                       tri="recents"):
    """Catalogue filtré : un seul critère par type (ET), plusieurs valeurs d'un même type (OU)."""
    projets = projets_publics()
    if domaines:
        projets = projets.filter(domaines__in=domaines).distinct()
    if tranche and bornes(tranche):
        minimum, maximum = bornes(tranche)
        if minimum is not None:
            projets = projets.filter(budget_demande__gte=minimum)
        if maximum is not None:
            projets = projets.filter(budget_demande__lte=maximum)
    if region:
        projets = projets.filter(ville=region)
    if types_porteur:
        projets = projets.filter(porteur__profil_porteur__type_porteur__in=types_porteur)

    projets = projets.order_by("date_creation" if tri == "anciens" else "-date_creation", "-pk")
    resultats = list(projets)

    mots = normaliser(termes).split()
    if mots:
        resultats = [p for p in resultats
                     if all(mot in (texte := _texte_recherchable(p)) for mot in mots)]
    if tri == "titre":
        resultats.sort(key=lambda p: normaliser(p.titre))
    return resultats
