import re
from pathlib import Path

from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from comptes.models import ProfilPorteur, StatutCompte
from comptes.tests import MOT_DE_PASSE, creer_compte

from .models import Contrepartie, Domaine, Projet, StatutProjet
from .templatetags.projets_extras import tranche_budget

NBSP = "\u00a0"


class PagesPubliquesTests(TestCase):
    def setUp(self):
        self.porteur = self.nouveau_porteur("p@x.tn")

    def nouveau_porteur(self, email, statut=StatutCompte.VALIDE):
        porteur = creer_compte(email, "porteur", statut=statut)
        porteur.nom_complet = "Amine Ben Salah"
        porteur.save()
        ProfilPorteur.objects.create(utilisateur=porteur, type_porteur="club_universitaire",
                                     nom_organisation="Club Robotique", ville="Tunis")
        return porteur

    def projet(self, titre, statut=StatutProjet.PUBLIE, porteur=None, budget=2345):
        projet = Projet.objects.create(
            porteur=porteur or self.porteur, titre=titre, description="TEXTE SECRET DU DETAIL",
            budget_demande=budget, ville="Tunis", statut=statut)
        projet.domaines.add(Domaine.objects.get(nom="Tech"))
        Contrepartie.objects.create(projet=projet, titre="Bronze", description="Logo", montant=500)
        Contrepartie.objects.create(projet=projet, titre="Or", description="Stand", montant=3000)
        return projet

    # --- structure et accessibilité (NF7)
    def test_les_pages_s_affichent_avec_un_seul_titre_h1(self):
        for nom in ["accueil", "catalogue", "comment_ca_marche", "espace_sponsors",
                    "comptes:connexion", "comptes:inscription", "comptes:mot_de_passe_oublie"]:
            reponse = self.client.get(reverse(nom))
            self.assertEqual(reponse.status_code, 200, nom)
            self.assertEqual(reponse.content.decode().count("<h1"), 1, nom)

    def test_gabarit_de_base_accessible_et_adaptatif(self):
        html = self.client.get(reverse("accueil")).content.decode()
        self.assertIn('<html lang="fr">', html)
        self.assertIn('name="viewport"', html)            # responsive
        self.assertIn('href="#contenu"', html)            # lien d'évitement clavier
        self.assertIn('<main id="contenu">', html)
        self.assertIn('aria-controls="menu-principal"', html)  # menu burger

    def test_les_fichiers_statiques_de_la_charte_existent(self):
        for chemin in ["css/dspos.css", "js/menu.js", "js/mot_de_passe.js", "js/inscription.js",
                       "fonts/inter-latin-400-normal.woff2", "fonts/inter-latin-700-normal.woff2"]:
            self.assertIsNotNone(finders.find(chemin), chemin)

    def test_la_regle_hidden_protege_les_composants_flex(self):
        css = Path(finders.find("css/dspos.css")).read_text(encoding="utf-8")
        self.assertIn("[hidden] { display: none !important; }", css)
        for couleur in ["#5B2A9E", "#F4F0FA", "#14111A", "#C62828", "#1E7B4A", "#B45309"]:
            self.assertIn(couleur, css)

    # --- navigation
    def test_menu_visiteur_puis_menu_connecte(self):
        visiteur = self.client.get(reverse("accueil"))
        self.assertContains(visiteur, "Se connecter")
        self.assertContains(visiteur, "S'inscrire")
        self.assertNotContains(visiteur, "Se déconnecter")
        self.client.force_login(self.porteur)
        connecte = self.client.get(reverse("accueil"))
        self.assertContains(connecte, "Se déconnecter")
        self.assertContains(connecte, "Mon espace")
        self.assertNotContains(connecte, "S'inscrire")

    def test_la_page_courante_est_signalee_dans_le_menu(self):
        html = self.client.get(reverse("comment_ca_marche")).content.decode()
        self.assertRegex(html, r'<a href="/comment-ca-marche/" aria-current="page">')

    def test_les_boutons_de_l_accueil_preselectionnent_le_type_de_compte(self):
        accueil = self.client.get(reverse("accueil"))
        self.assertContains(accueil, "/comptes/inscription/?type=porteur")
        self.assertContains(accueil, "/comptes/inscription/?type=sponsor")
        page = self.client.get(reverse("comptes:inscription") + "?type=sponsor").content.decode()
        self.assertRegex(page, r'value="sponsor"[^>]*\bchecked\b')
        self.assertNotRegex(page, r'value="porteur"[^>]*\bchecked\b')
        inconnu = self.client.get(reverse("comptes:inscription") + "?type=admin").content.decode()
        self.assertNotRegex(inconnu, r'value="(porteur|sponsor|admin)"[^>]*\bchecked\b')

    # --- aperçu public des projets (RG9, RG14)
    def test_l_accueil_montre_les_3_derniers_projets_publies_seulement(self):
        for n in range(1, 5):
            self.projet(f"Projet publié {n}")
        self.projet("Projet en attente", StatutProjet.EN_ATTENTE)
        self.projet("Projet brouillon", StatutProjet.BROUILLON)
        self.projet("Projet refusé", StatutProjet.REFUSE)
        suspendu = self.nouveau_porteur("s@x.tn", StatutCompte.SUSPENDU)
        self.projet("Projet d'un porteur suspendu", porteur=suspendu)
        html = self.client.get(reverse("accueil")).content.decode()
        self.assertEqual(html.count('class="carte carte-projet"'), 3)
        for titre in ["Projet publié 4", "Projet publié 3", "Projet publié 2"]:
            self.assertIn(titre, html)
        for titre in ["Projet publié 1", "en attente", "brouillon", "refusé", "suspendu"]:
            self.assertNotIn(titre, html)

    def test_le_catalogue_liste_tous_les_projets_publies(self):
        for n in range(1, 5):
            self.projet(f"Projet publié {n}")
        self.projet("Projet en attente", StatutProjet.EN_ATTENTE)
        html = self.client.get(reverse("catalogue")).content.decode()
        self.assertEqual(html.count('class="carte carte-projet"'), 4)
        self.assertNotIn("Projet en attente", html)

    def test_le_visiteur_ne_voit_qu_un_apercu(self):
        self.projet("Forum de robotique", budget=2345)
        html = self.client.get(reverse("catalogue")).content.decode()
        self.assertIn("Forum de robotique", html)
        self.assertIn(f"1{NBSP}000{NBSP}–{NBSP}3{NBSP}000{NBSP}DT", html)  # tranche, pas le montant
        self.assertIn("Club universitaire · Tunis", html)
        self.assertIn("2 paliers de contreparties", html)
        self.assertIn("Se connecter pour voir le détail", html)
        self.assertNotIn("2345", html)                  # budget exact
        self.assertNotIn("TEXTE SECRET", html)          # description
        self.assertNotIn("Amine Ben Salah", html)       # identité du porteur
        self.assertNotIn("p@x.tn", html)

    def test_etat_vide_sur_l_accueil_et_le_catalogue(self):
        self.assertContains(self.client.get(reverse("accueil")), "Aucun projet publié")
        self.assertContains(self.client.get(reverse("catalogue")), "Aucun projet publié")

    def test_tranches_de_budget(self):
        mille, trois, cinq = (f"{n}{NBSP}000{NBSP}" for n in (1, 3, 5))
        attendu = {
            999: f"Moins de {mille}DT",
            1000: f"{mille}–{NBSP}3{NBSP}000{NBSP}DT",
            3000: f"{mille}–{NBSP}3{NBSP}000{NBSP}DT",
            3001: f"{trois}–{NBSP}5{NBSP}000{NBSP}DT",
            5000: f"{trois}–{NBSP}5{NBSP}000{NBSP}DT",
            5001: f"Plus de {cinq}DT",
        }
        for montant, texte in attendu.items():
            self.assertEqual(tranche_budget(montant), texte, montant)
