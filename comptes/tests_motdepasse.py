import re
from datetime import datetime, timedelta
from unittest.mock import patch

from django.core import mail
from django.test import TestCase
from django.urls import reverse

from .models import Utilisateur
from .tests import MOT_DE_PASSE, creer_compte

NOUVEAU = "Nouveau-2027!zz"


class MotDePasseOublieTests(TestCase):
    def demander(self, email="a@x.tn", type_compte="porteur"):
        return self.client.post(reverse("comptes:mot_de_passe_oublie"),
                                {"email": email, "type_compte": type_compte})

    def lien_recu(self):
        self.assertEqual(len(mail.outbox), 1)
        return re.search(r"http://testserver/\S+", mail.outbox[0].body).group(0)

    def choisir(self, lien, mot_de_passe=NOUVEAU):
        reponse = self.client.get(lien, follow=True)  # Django garde le jeton en session
        adresse = reponse.redirect_chain[-1][0]
        return reponse, self.client.post(adresse, {"mot_de_passe": mot_de_passe})

    def connecter(self, mot_de_passe, email="a@x.tn", type_compte="porteur"):
        return self.client.post(reverse("comptes:connexion"), {
            "email": email, "type_compte": type_compte, "mot_de_passe": mot_de_passe})

    def test_la_page_de_connexion_propose_le_lien(self):
        self.assertContains(self.client.get(reverse("comptes:connexion")),
                            reverse("comptes:mot_de_passe_oublie"))

    def test_l_utilisateur_choisit_lui_meme_son_nouveau_mot_de_passe(self):
        creer_compte("a@x.tn", "porteur")
        self.assertRedirects(self.demander(), reverse("comptes:reinitialisation_envoyee"))
        self.assertEqual(mail.outbox[0].to, ["a@x.tn"])
        page, envoi = self.choisir(self.lien_recu())
        self.assertEqual(page.status_code, 200)
        self.assertRedirects(envoi, reverse("comptes:reinitialisation_terminee"))
        self.assertContains(self.connecter(MOT_DE_PASSE), "incorrect")  # l'ancien ne marche plus
        self.assertRedirects(self.connecter(NOUVEAU), reverse("comptes:mon_espace"),
                             fetch_redirect_response=False)

    def test_compte_inexistant_meme_reponse_et_aucun_email(self):
        self.assertRedirects(self.demander("inconnu@x.tn"),
                             reverse("comptes:reinitialisation_envoyee"))
        self.assertEqual(len(mail.outbox), 0)

    def test_seul_le_compte_du_type_demande_change(self):  # RG13
        creer_compte("a@x.tn", "porteur")
        creer_compte("a@x.tn", "sponsor")
        self.demander(type_compte="sponsor")
        self.choisir(self.lien_recu())
        self.client.logout()
        self.assertRedirects(self.connecter(NOUVEAU, type_compte="sponsor"),
                             reverse("comptes:mon_espace"))
        self.client.logout()
        self.assertRedirects(self.connecter(MOT_DE_PASSE, type_compte="porteur"),
                             reverse("comptes:mon_espace"), fetch_redirect_response=False)

    def test_le_lien_ne_sert_qu_une_fois(self):
        creer_compte("a@x.tn", "porteur")
        self.demander()
        lien = self.lien_recu()
        self.choisir(lien)
        reponse = self.client.get(lien)
        self.assertContains(reponse, "Lien invalide ou expiré")

    def test_lien_falsifie_refuse(self):
        creer_compte("a@x.tn", "porteur")
        reponse = self.client.get(reverse("comptes:reinitialiser", args=["MQ", "abc-123"]))
        self.assertContains(reponse, "Lien invalide ou expiré")

    def test_mot_de_passe_trop_faible_refuse(self):
        compte = creer_compte("a@x.tn", "porteur")
        self.demander()
        _, envoi = self.choisir(self.lien_recu(), mot_de_passe="12345678")
        self.assertEqual(envoi.status_code, 200)
        compte.refresh_from_db()
        self.assertTrue(compte.check_password(MOT_DE_PASSE))

    def test_un_compte_administrateur_ne_peut_pas_etre_reinitialise_ici(self):
        Utilisateur.objects.create_superuser("chef@dspos.tn", MOT_DE_PASSE)
        reponse = self.demander("chef@dspos.tn", "admin")
        self.assertEqual(reponse.status_code, 200)  # formulaire refusé : type non proposé
        self.assertEqual(len(mail.outbox), 0)

    def test_le_lien_expire_apres_une_heure(self):
        creer_compte("a@x.tn", "porteur")
        self.demander()
        lien = self.lien_recu()
        with patch("django.contrib.auth.tokens.PasswordResetTokenGenerator._now",
                   return_value=datetime.now() + timedelta(hours=2)):
            self.assertContains(self.client.get(lien), "Lien invalide ou expiré")
