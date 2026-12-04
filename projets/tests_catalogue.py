import html
import re

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from comptes.models import Domaine, ProfilPorteur, StatutCompte
from comptes.tests import creer_compte

from .budget import TRANCHES, tranche_budget
from .models import Contrepartie, ImageProjet, Projet, StatutProjet


class CatalogueTestCase(TestCase):
    def nouveau_porteur(self, email, type_porteur="club_universitaire", organisation="Club Robotique",
                        statut=StatutCompte.VALIDE):
        porteur = creer_compte(email, "porteur", statut=statut)
        porteur.nom_complet = "Amine Ben Salah"
        porteur.save()
        ProfilPorteur.objects.create(utilisateur=porteur, type_porteur=type_porteur,
                                     nom_organisation=organisation, ville="Tunis")
        return porteur

    def projet(self, titre, domaines=("Tech",), budget=2000, ville="Tunis", porteur=None,
               statut=StatutProjet.PUBLIE, description="Description détaillée."):
        projet = Projet.objects.create(
            porteur=porteur or self.porteur, titre=titre, description=description,
            budget_demande=budget, ville=ville, statut=statut)
        for nom in domaines:
            projet.domaines.add(Domaine.objects.get(nom=nom))
        Contrepartie.objects.create(projet=projet, titre="Bronze", description="Logo", montant=500)
        return projet

    def titres(self, **parametres):
        """Titres affichés dans le catalogue, dans l'ordre, pour une recherche donnée."""
        page = self.client.get(reverse("catalogue"), parametres).content.decode()
        return [html.unescape(titre) for titre in re.findall(r"<h3>(.*?)</h3>", page)]

    def setUp(self):
        self.porteur = self.nouveau_porteur("p@x.tn")


class RechercheTests(CatalogueTestCase):
    def setUp(self):
        super().setUp()
        self.projet("Forum de robotique", ville="Tunis")
        self.projet("Journée de nettoyage des plages", domaines=("Environnement",), ville="Sousse",
                    porteur=self.nouveau_porteur("a@x.tn", "association", "Association Océan"))
        self.projet("Enregistrement d'un album", domaines=("Culture",), ville="Tunis",
                    porteur=self.nouveau_porteur("b@x.tn", "artiste", ""))

    def test_sans_critere_tous_les_projets_publies(self):
        self.assertEqual(len(self.titres()), 3)

    def test_recherche_par_mot_cle_dans_le_titre(self):
        self.assertEqual(self.titres(q="robotique"), ["Forum de robotique"])

    def test_recherche_par_club_et_par_ville_et_par_domaine(self):  # wireframe 2
        self.assertEqual(self.titres(q="océan"), ["Journée de nettoyage des plages"])
        self.assertEqual(sorted(self.titres(q="tunis")), ["Enregistrement d'un album", "Forum de robotique"])
        self.assertEqual(self.titres(q="environnement"), ["Journée de nettoyage des plages"])

    def test_recherche_insensible_aux_accents_et_aux_majuscules(self):
        self.assertEqual(self.titres(q="JOURNEE"), ["Journée de nettoyage des plages"])
        self.assertEqual(self.titres(q="journée"), ["Journée de nettoyage des plages"])
        self.assertEqual(self.titres(q="oceane"), [])  # ce n'est pas un mot du projet

    def test_plusieurs_mots_doivent_tous_correspondre(self):
        self.assertEqual(self.titres(q="forum tunis"), ["Forum de robotique"])
        self.assertEqual(self.titres(q="forum sousse"), [])

    def test_la_recherche_ne_regarde_pas_la_description(self):  # RG14 : sinon on devine le contenu mot par mot
        self.projet("Projet discret", description="MOTSECRET dans la description")
        self.assertEqual(self.titres(q="motsecret"), [])
        self.assertEqual(self.titres(q="discret"), ["Projet discret"])

    def test_la_recherche_ne_montre_que_les_projets_publies(self):
        self.projet("Forum caché", statut=StatutProjet.EN_ATTENTE)
        self.projet("Forum refusé", statut=StatutProjet.REFUSE)
        self.projet("Forum brouillon", statut=StatutProjet.BROUILLON)
        suspendu = self.nouveau_porteur("s@x.tn", statut=StatutCompte.SUSPENDU)
        self.projet("Forum suspendu", porteur=suspendu)
        self.assertEqual(self.titres(q="forum"), ["Forum de robotique"])

    def test_aucun_resultat(self):
        reponse = self.client.get(reverse("catalogue"), {"q": "zzz"})
        self.assertContains(reponse, "Aucun projet ne correspond")
        self.assertContains(reponse, reverse("catalogue"))  # lien pour réinitialiser


class FiltresTests(CatalogueTestCase):
    def setUp(self):
        super().setUp()
        self.club = self.projet("Forum de robotique", ("Tech",), 2000, "Tunis")
        self.sport = self.projet("Championnat d'athlétisme", ("Sport",), 4500, "Monastir",
                                 porteur=self.nouveau_porteur("a@x.tn", "sportif", ""))
        self.mixte = self.projet("Hackathon santé", ("Tech", "Santé"), 800, "Sfax",
                                 porteur=self.nouveau_porteur("b@x.tn", "startup", "Startup X"))
        self.gros = self.projet("Festival", ("Culture",), 9000, "Tunis",
                                porteur=self.nouveau_porteur("c@x.tn", "association", "Association Y"))
        self.tech = Domaine.objects.get(nom="Tech").pk
        self.sante = Domaine.objects.get(nom="Santé").pk

    def test_filtre_par_domaine_un_projet_a_plusieurs_domaines_sans_doublon(self):
        self.assertEqual(sorted(self.titres(domaines=[self.tech])), ["Forum de robotique", "Hackathon santé"])
        self.assertEqual(self.titres(domaines=[self.tech, self.sante]).count("Hackathon santé"), 1)

    def test_plusieurs_domaines_cochés_donnent_leur_union(self):
        sport = Domaine.objects.get(nom="Sport").pk
        self.assertEqual(len(self.titres(domaines=[self.tech, sport])), 3)

    def test_filtre_par_tranche_de_budget(self):
        attendu = {"moins-1000": ["Hackathon santé"], "1000-3000": ["Forum de robotique"],
                   "3000-5000": ["Championnat d'athlétisme"], "plus-5000": ["Festival"]}
        for code, titres in attendu.items():
            self.assertEqual(self.titres(budget=code), titres, code)

    def test_les_bornes_des_tranches_sont_coherentes_avec_l_apercu(self):
        for code, libelle, _min, _max in TRANCHES:
            for projet in Projet.objects.all():
                dans_la_tranche = projet.titre in self.titres(budget=code)
                self.assertEqual(dans_la_tranche, tranche_budget(projet.budget_demande) == libelle)

    def test_bornes_exactes(self):
        for montant, code in [(999, "moins-1000"), (1000, "1000-3000"), (3000, "1000-3000"),
                              (3001, "3000-5000"), (5000, "3000-5000"), (5001, "plus-5000")]:
            Projet.objects.all().delete()
            self.projet("Pile", budget=montant)
            self.assertEqual(self.titres(budget=code), ["Pile"], montant)
            autres = [c for c, *_ in TRANCHES if c != code]
            self.assertTrue(all(self.titres(budget=a) == [] for a in autres), montant)

    def test_filtre_par_region(self):
        self.assertEqual(sorted(self.titres(region="Tunis")), ["Festival", "Forum de robotique"])
        self.assertEqual(self.titres(region="Sfax"), ["Hackathon santé"])

    def test_filtre_par_type_de_porteur(self):
        self.assertEqual(self.titres(types_porteur=["sportif"]), ["Championnat d'athlétisme"])
        self.assertEqual(sorted(self.titres(types_porteur=["startup", "association"])),
                         ["Festival", "Hackathon santé"])

    def test_domaine_et_budget_ensemble(self):  # F3.3 : les deux critères à la fois
        self.assertEqual(self.titres(domaines=[self.tech], budget="1000-3000"), ["Forum de robotique"])
        self.assertEqual(self.titres(domaines=[self.tech], budget="plus-5000"), [])

    def test_tous_les_filtres_et_la_recherche_ensemble(self):
        self.assertEqual(
            self.titres(q="forum", domaines=[self.tech], budget="1000-3000", region="Tunis",
                        types_porteur=["club_universitaire"]), ["Forum de robotique"])
        self.assertEqual(self.titres(q="festival", domaines=[self.tech]), [])

    def test_les_filtres_ne_montrent_jamais_un_projet_non_publie(self):
        self.projet("Tech en attente", ("Tech",), 2000, "Tunis", statut=StatutProjet.EN_ATTENTE)
        self.projet("Tech refusé", ("Tech",), 2000, "Tunis", statut=StatutProjet.REFUSE)  # RG7
        self.assertNotIn("Tech en attente", self.titres(domaines=[self.tech]))
        self.assertNotIn("Tech refusé", self.titres(domaines=[self.tech]))

    def test_valeurs_invalides_ignorees_sans_erreur(self):
        reponse = self.client.get(reverse("catalogue"), {
            "region": "Paris", "budget": "gratuit", "domaines": ["abc", "99999"],
            "types_porteur": ["pirate"], "tri": "sql", "q": "x" * 500})
        self.assertEqual(reponse.status_code, 200)
        injection = self.client.get(reverse("catalogue"), {"q": "'; DROP TABLE projets_projet; --"})
        self.assertEqual(injection.status_code, 200)
        self.assertEqual(Projet.objects.count(), 4)

    def test_tri(self):
        self.assertEqual(self.titres(tri="recents")[0], "Festival")
        self.assertEqual(self.titres(tri="anciens")[0], "Forum de robotique")
        self.assertEqual(self.titres(tri="titre"),
                         ["Championnat d'athlétisme", "Festival", "Forum de robotique", "Hackathon santé"])

    def test_le_tri_ne_permet_pas_de_classer_par_budget(self):  # RG14 : l'ordre révélerait le budget exact
        self.assertNotContains(self.client.get(reverse("catalogue")), "budget_demande")
        self.assertEqual(self.titres(tri="budget"), self.titres())  # valeur inconnue : tri par défaut

    def test_compteur_et_filtres_conserves_dans_le_formulaire(self):
        reponse = self.client.get(reverse("catalogue"), {"region": "Tunis", "q": "festival"})
        self.assertContains(reponse, "1 projet trouvé")
        self.assertContains(reponse, 'value="festival"')
        self.assertRegex(reponse.content.decode(), r'<option value="Tunis" selected>')
        self.assertContains(reponse, "Filtres (2)")
        self.assertContains(self.client.get(reverse("catalogue")), "4 projets trouvés")

    def test_l_apercu_reste_protege_sous_les_filtres(self):
        html = self.client.get(reverse("catalogue"), {"budget": "plus-5000"}).content.decode()
        self.assertNotIn("9000", html)
        self.assertNotIn("Description détaillée", html)


class PerformanceTests(CatalogueTestCase):
    def test_le_nombre_de_requetes_ne_depend_pas_du_nombre_de_projets(self):  # NF4
        def requetes(**parametres):
            with CaptureQueriesContext(connection) as capture:
                self.client.get(reverse("catalogue"), parametres)
            return len(capture)

        for n in range(5):
            self.projet(f"Projet {n}", ("Tech", "Sport"))
        peu = requetes(), requetes(q="projet", budget="1000-3000", region="Tunis")
        for n in range(5, 100):
            self.projet(f"Projet {n}", ("Tech", "Sport"))
        beaucoup = requetes(), requetes(q="projet", budget="1000-3000", region="Tunis")
        self.assertEqual(peu, beaucoup)
        self.assertLessEqual(max(beaucoup), 6)
        self.assertEqual(len(self.titres()), 100)


class FicheDetailleeTests(CatalogueTestCase):
    def setUp(self):
        super().setUp()
        self.projet_publie = self.projet("Forum de robotique", ("Tech", "Éducation"), 2345,
                                         description="Trois jours.\nAvec des ateliers.")
        Contrepartie.objects.create(projet=self.projet_publie, titre="Or", description="Logo et stand", montant=3000)
        ImageProjet.objects.create(projet=self.projet_publie, image="projets/a.png")
        ImageProjet.objects.create(projet=self.projet_publie, image="projets/b.png")
        self.adresse = reverse("fiche_projet", args=[self.projet_publie.pk])
        self.sponsor = creer_compte("s@x.tn", "sponsor")

    def test_un_sponsor_valide_voit_la_fiche_complete(self):  # F3.4, F2.3
        self.client.force_login(self.sponsor)
        reponse = self.client.get(self.adresse)
        self.assertEqual(reponse.status_code, 200)
        for texte in ["Forum de robotique", "Trois jours.<br>Avec des ateliers.", "2345 DT",
                      "Bronze", "500 DT", "Or", "3000 DT", "Logo et stand", "Tech", "Éducation",
                      "Club Robotique", "Compte validé", "Retour au catalogue",
                      "Image 1 du projet Forum de robotique", "Image 2 du projet Forum de robotique"]:
            self.assertContains(reponse, texte)

    def test_les_paliers_sont_classes_par_montant(self):
        self.client.force_login(self.sponsor)
        html = self.client.get(self.adresse).content.decode()
        self.assertLess(html.index("Bronze"), html.index(">Or<"))

    def test_un_visiteur_est_redirige_vers_la_connexion(self):  # F3.4
        self.assertRedirects(self.client.get(self.adresse),
                             reverse("comptes:connexion") + "?next=" + self.adresse,
                             fetch_redirect_response=False)

    def test_un_porteur_est_refuse(self):  # F3.4
        self.client.force_login(self.porteur)
        self.assertEqual(self.client.get(self.adresse).status_code, 403)

    def test_la_fiche_n_expose_pas_les_coordonnees_du_porteur(self):  # RG8
        self.client.force_login(self.sponsor)
        self.assertNotContains(self.client.get(self.adresse), "p@x.tn")

    def test_seuls_les_projets_publies_ont_une_fiche(self):  # RG1, RG7, RG9
        self.client.force_login(self.sponsor)
        suspendu = self.nouveau_porteur("susp@x.tn", statut=StatutCompte.SUSPENDU)
        for statut in [StatutProjet.BROUILLON, StatutProjet.EN_ATTENTE, StatutProjet.REFUSE]:
            projet = self.projet("Caché", statut=statut)
            self.assertEqual(self.client.get(reverse("fiche_projet", args=[projet.pk])).status_code, 404, statut)
        masque = self.projet("Porteur suspendu", porteur=suspendu)
        self.assertEqual(self.client.get(reverse("fiche_projet", args=[masque.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("fiche_projet", args=[99999])).status_code, 404)

    def test_un_sponsor_suspendu_perd_l_acces(self):
        self.client.force_login(self.sponsor)
        self.sponsor.statut = StatutCompte.SUSPENDU
        self.sponsor.save()
        self.assertRedirects(self.client.get(self.adresse),
                             reverse("comptes:connexion") + "?next=" + self.adresse,
                             fetch_redirect_response=False)

    def test_les_boutons_des_cartes_dependent_du_role(self):
        visiteur = self.client.get(reverse("catalogue")).content.decode()
        self.assertIn("Se connecter pour voir le détail", visiteur)
        self.assertNotIn(self.adresse, visiteur)  # aucun lien vers la fiche
        self.client.force_login(self.porteur)
        porteur = self.client.get(reverse("catalogue")).content.decode()
        self.assertNotIn(self.adresse, porteur)
        self.assertNotIn("Se connecter pour voir le détail", porteur)
        self.client.force_login(self.sponsor)
        sponsor = self.client.get(reverse("catalogue")).content.decode()
        self.assertIn(f'href="{self.adresse}"', sponsor)
        self.assertIn("Voir le projet", sponsor)
        self.assertIn(f'href="{self.adresse}"', self.client.get(reverse("accueil")).content.decode())

    def test_parcours_sponsor_en_3_clics(self):  # objectif : recherche en moins de 3 clics
        self.client.force_login(self.sponsor)
        catalogue = self.client.get(reverse("catalogue"), {"q": "robotique"})   # clic 1 : catalogue + recherche
        lien = re.search(r'href="(/projets/\d+/)"', catalogue.content.decode()).group(1)  # clic 2 : fiche
        self.assertEqual(self.client.get(lien).status_code, 200)

    def test_un_seul_titre_h1(self):
        self.client.force_login(self.sponsor)
        self.assertEqual(self.client.get(self.adresse).content.decode().count("<h1"), 1)
        self.assertEqual(self.client.get(reverse("catalogue")).content.decode().count("<h1"), 1)
