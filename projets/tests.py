from django.test import TestCase
from django.urls import reverse

from comptes.models import Domaine, Utilisateur
from comptes.tests import MOT_DE_PASSE, creer_compte

from .admin import ProjetAdminForm
from .models import Contrepartie, Projet, StatutProjet


class ModerationProjetsTests(TestCase):
    def setUp(self):
        self.admin = Utilisateur.objects.create_superuser("admin@dspos.tn", MOT_DE_PASSE)
        self.porteur = creer_compte("p@x.tn", "porteur")
        self.attente = self.creer("Forum de robotique", StatutProjet.EN_ATTENTE)
        self.brouillon = self.creer("Idée secrète", StatutProjet.BROUILLON)
        self.liste = reverse("admin:projets_projet_changelist")
        self.client.force_login(self.admin)

    def creer(self, titre, statut):
        projet = Projet.objects.create(porteur=self.porteur, titre=titre, description="...",
                                       budget_demande=2000, ville="Tunis", statut=statut)
        projet.domaines.add(Domaine.objects.get(nom="Tech"))
        Contrepartie.objects.create(projet=projet, titre="Palier Bronze",
                                    description="Logo sur affiche", montant=500)
        return projet

    def action(self, nom, projets, **extra):
        donnees = {"action": nom, "_selected_action": [p.pk for p in projets]}
        donnees.update(extra)
        return self.client.post(self.liste, donnees)

    def test_les_brouillons_restent_prives(self):
        reponse = self.client.get(self.liste)
        self.assertContains(reponse, "Forum de robotique")
        self.assertNotContains(reponse, "Idée secrète")
        fiche = reverse("admin:projets_projet_change", args=[self.brouillon.pk])
        self.assertNotEqual(self.client.get(fiche).status_code, 200)

    def test_la_fiche_montre_le_projet_et_ses_contreparties(self):
        reponse = self.client.get(reverse("admin:projets_projet_change", args=[self.attente.pk]))
        self.assertContains(reponse, "Palier Bronze")
        self.assertContains(reponse, "Tech")

    def test_publier_un_projet(self):
        self.action("publier_projets", [self.attente, self.brouillon])
        self.attente.refresh_from_db()
        self.brouillon.refresh_from_db()
        self.assertEqual(self.attente.statut, StatutProjet.PUBLIE)
        self.assertEqual(self.brouillon.statut, StatutProjet.BROUILLON)

    def test_refuser_un_projet_exige_un_motif(self):
        self.assertContains(self.action("refuser_avec_motif", [self.attente]), "Motif du refus")
        self.action("refuser_avec_motif", [self.attente], appliquer="1", motif="")
        self.attente.refresh_from_db()
        self.assertEqual(self.attente.statut, StatutProjet.EN_ATTENTE)
        self.action("refuser_avec_motif", [self.attente], appliquer="1", motif="Budget irréaliste")
        self.attente.refresh_from_db()
        self.assertEqual((self.attente.statut, self.attente.motif_refus),
                         (StatutProjet.REFUSE, "Budget irréaliste"))

    def test_formulaire_de_fiche_exige_un_motif_pour_un_refus(self):
        self.assertFalse(ProjetAdminForm({"statut": "refuse", "motif_refus": ""},
                                         instance=self.attente).is_valid())
        self.assertTrue(ProjetAdminForm({"statut": "refuse", "motif_refus": "Hors sujet"},
                                        instance=self.attente).is_valid())
        self.assertFalse(ProjetAdminForm({"statut": "brouillon", "motif_refus": ""},
                                         instance=self.attente).is_valid())
