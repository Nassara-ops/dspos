from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse

from .admin import UtilisateurAdminForm
from .models import StatutCompte, TypeCompte, Utilisateur
from .tests import MOT_DE_PASSE, creer_compte


class AdministrationTests(TestCase):
    def setUp(self):
        self.admin = Utilisateur.objects.create_superuser("admin@dspos.tn", MOT_DE_PASSE)
        self.attente = creer_compte("attente@x.tn", "porteur", statut=StatutCompte.EN_ATTENTE)
        self.valide = creer_compte("valide@x.tn", "sponsor")
        self.liste = reverse("admin:comptes_utilisateur_changelist")

    def action(self, nom, comptes, **extra):
        donnees = {"action": nom, "_selected_action": [c.pk for c in comptes]}
        donnees.update(extra)
        return self.client.post(self.liste, donnees)

    def connecter_admin(self):
        self.client.force_login(self.admin)

    # --- accès : adresse dédiée, réservée à l'administrateur (RG17)
    def test_l_ancienne_adresse_admin_n_existe_plus(self):
        self.assertEqual(self.client.get("/admin/").status_code, 404)

    def test_l_admin_exige_une_connexion(self):
        reponse = self.client.get(self.liste)
        self.assertEqual(reponse.status_code, 302)
        self.assertIn("login", reponse.url)

    def test_l_admin_se_connecte_avec_son_email(self):
        reponse = self.client.post(reverse("admin:login"), {
            "username": "admin@dspos.tn", "password": MOT_DE_PASSE, "next": self.liste})
        self.assertRedirects(reponse, self.liste)

    def test_un_porteur_ou_un_sponsor_ne_peut_pas_entrer_dans_l_admin(self):
        for email in ["valide@x.tn", "attente@x.tn"]:
            reponse = self.client.post(reverse("admin:login"), {
                "username": email, "password": MOT_DE_PASSE, "next": self.liste})
            self.assertEqual(reponse.status_code, 200)
            self.assertNotIn("_auth_user_id", self.client.session)

    def test_un_porteur_valide_connecte_sur_le_site_n_a_pas_acces_a_l_admin(self):
        self.client.force_login(self.valide)
        reponse = self.client.get(self.liste)
        self.assertNotEqual(reponse.status_code, 200)

    def test_la_liste_ne_montre_ni_les_admins_ni_n_offre_de_creation(self):
        self.connecter_admin()
        reponse = self.client.get(self.liste)
        self.assertContains(reponse, "attente@x.tn")
        self.assertContains(reponse, "2 utilisateurs")  # ni l'admin, ni personne d'autre
        self.assertNotContains(reponse, reverse("admin:comptes_utilisateur_change", args=[self.admin.pk]))
        self.assertNotContains(reponse, "admin:admin@dspos.tn")  # pas d'identifiant technique affiché
        self.assertEqual(self.client.get(reverse("admin:comptes_utilisateur_add")).status_code, 403)

    # --- actions de validation
    def test_valider_un_compte_permet_la_connexion(self):
        self.connecter_admin()
        self.action("valider_comptes", [self.attente])
        self.attente.refresh_from_db()
        self.assertEqual(self.attente.statut, StatutCompte.VALIDE)
        self.client.logout()
        reponse = self.client.post(reverse("comptes:connexion"), {
            "email": "attente@x.tn", "type_compte": "porteur", "mot_de_passe": MOT_DE_PASSE})
        self.assertRedirects(reponse, reverse("comptes:mon_espace"), fetch_redirect_response=False)

    def test_refuser_demande_d_abord_un_motif(self):
        self.connecter_admin()
        reponse = self.action("refuser_avec_motif", [self.attente])
        self.assertContains(reponse, "Motif du refus")
        self.attente.refresh_from_db()
        self.assertEqual(self.attente.statut, StatutCompte.EN_ATTENTE)

    def test_refus_sans_motif_n_est_pas_applique(self):
        self.connecter_admin()
        reponse = self.action("refuser_avec_motif", [self.attente], appliquer="1", motif=" ")
        self.assertEqual(reponse.status_code, 200)
        self.attente.refresh_from_db()
        self.assertEqual(self.attente.statut, StatutCompte.EN_ATTENTE)

    def test_refus_avec_motif_est_applique_et_visible_par_le_titulaire(self):  # F6.2
        self.connecter_admin()
        self.action("refuser_avec_motif", [self.attente], appliquer="1", motif="Club introuvable")
        self.attente.refresh_from_db()
        self.assertEqual((self.attente.statut, self.attente.motif_refus),
                         (StatutCompte.REFUSE, "Club introuvable"))
        self.client.logout()
        reponse = self.client.post(reverse("comptes:connexion"), {
            "email": "attente@x.tn", "type_compte": "porteur", "mot_de_passe": MOT_DE_PASSE})
        self.assertContains(reponse, "Club introuvable")

    def test_suspendre_puis_reactiver(self):
        self.connecter_admin()
        self.action("suspendre_comptes", [self.valide, self.attente])
        self.valide.refresh_from_db()
        self.attente.refresh_from_db()
        self.assertEqual(self.valide.statut, StatutCompte.SUSPENDU)
        self.assertEqual(self.attente.statut, StatutCompte.EN_ATTENTE)  # seuls les validés
        self.action("reactiver_comptes", [self.valide])
        self.valide.refresh_from_db()
        self.assertEqual(self.valide.statut, StatutCompte.VALIDE)

    def test_formulaire_de_fiche_exige_un_motif_pour_un_refus(self):
        sans_motif = UtilisateurAdminForm({"statut": "refuse", "motif_refus": ""},
                                          instance=self.attente)
        self.assertFalse(sans_motif.is_valid())
        avec_motif = UtilisateurAdminForm({"statut": "refuse", "motif_refus": "Doublon"},
                                          instance=self.attente)
        self.assertTrue(avec_motif.is_valid())

    def test_la_fiche_d_un_compte_s_affiche_avec_son_profil_et_ses_controles(self):
        from .models import ProfilPorteur
        ProfilPorteur.objects.create(utilisateur=self.attente, type_porteur="club_universitaire",
                                     nom_organisation="Club Robotique", ville="Tunis")
        self.connecter_admin()
        reponse = self.client.get(reverse("admin:comptes_utilisateur_change", args=[self.attente.pk]))
        self.assertContains(reponse, "Club Robotique")
        self.assertContains(reponse, "Club existant")


class CommandeCreerAdminTests(TestCase):
    def lancer(self, mots_de_passe, email="chef@dspos.tn"):
        with patch("comptes.management.commands.creer_admin.getpass", side_effect=mots_de_passe):
            call_command("creer_admin", email, stdout=StringIO())

    def test_cree_un_administrateur_qui_peut_se_connecter(self):
        self.lancer([MOT_DE_PASSE, MOT_DE_PASSE])
        admin = Utilisateur.objects.get(email="chef@dspos.tn")
        self.assertEqual(admin.type_compte, TypeCompte.ADMIN)
        self.assertTrue(admin.is_staff and admin.is_superuser and admin.is_active)
        self.assertTrue(admin.check_password(MOT_DE_PASSE))

    def test_refuse_des_mots_de_passe_differents_ou_faibles(self):
        with self.assertRaises(CommandError):
            self.lancer([MOT_DE_PASSE, "autre"])
        with self.assertRaises(CommandError):
            self.lancer(["12345678", "12345678"])
        self.assertFalse(Utilisateur.objects.exists())

    def test_refuse_un_doublon(self):
        self.lancer([MOT_DE_PASSE, MOT_DE_PASSE])
        with self.assertRaises(CommandError):
            self.lancer([MOT_DE_PASSE, MOT_DE_PASSE])
