from django.contrib.auth import authenticate
from django.test import TestCase
from django.urls import reverse

from .models import Domaine, ProfilPorteur, ProfilSponsor, StatutCompte, Utilisateur

MOT_DE_PASSE = "Robot-2027!x"


def donnees_porteur(**extra):
    donnees = {
        "type_compte": "porteur", "nom_complet": "Club Robotique",
        "email": "club@univ.tn", "mot_de_passe": MOT_DE_PASSE,
        "type_porteur": "club_universitaire", "nom_organisation": "Club Robotique",
        "universite": "Sup'Com", "ville": "Tunis", "description": "",
    }
    donnees.update(extra)
    return donnees


def donnees_sponsor_entreprise(**extra):
    donnees = {
        "type_compte": "sponsor", "nom_complet": "Responsable achats",
        "email": "contact@entreprise.tn", "mot_de_passe": MOT_DE_PASSE,
        "type_sponsor": "entreprise",
        "nom_officiel": "Entreprise X", "matricule_fiscal": "1234567/A",
        "domaines": [Domaine.objects.get(nom="Tech").pk],
        "budget_min": 500, "budget_max": 5000,
    }
    donnees.update(extra)
    return donnees


def creer_compte(email, type_compte, statut=StatutCompte.VALIDE, **extra):
    return Utilisateur.objects.create_user(
        email, type_compte, MOT_DE_PASSE, nom_complet="Test", statut=statut, **extra)


class InscriptionTests(TestCase):
    def test_pages_publiques_s_affichent(self):
        for nom in ["accueil", "comptes:inscription", "comptes:connexion"]:
            self.assertEqual(self.client.get(reverse(nom)).status_code, 200)

    def test_porteur_est_cree_en_attente_avec_son_profil(self):
        reponse = self.client.post(reverse("comptes:inscription"), donnees_porteur())
        self.assertRedirects(reponse, reverse("comptes:inscription_envoyee"))
        compte = Utilisateur.objects.get(email="club@univ.tn")
        self.assertEqual(compte.statut, StatutCompte.EN_ATTENTE)
        self.assertTrue(ProfilPorteur.objects.filter(utilisateur=compte, ville="Tunis").exists())
        self.assertTrue(compte.check_password(MOT_DE_PASSE))  # haché, jamais en clair
        self.assertNotEqual(compte.password, MOT_DE_PASSE)

    def test_sponsor_entreprise_est_cree_avec_ses_domaines(self):
        self.client.post(reverse("comptes:inscription"), donnees_sponsor_entreprise())
        profil = ProfilSponsor.objects.get(utilisateur__email="contact@entreprise.tn")
        self.assertEqual([d.nom for d in profil.domaines.all()], ["Tech"])
        self.assertEqual(profil.budget_max, 5000)

    def test_meme_email_pour_deux_types_ok_mais_pas_deux_fois_le_meme_type(self):  # F1.1
        self.client.post(reverse("comptes:inscription"), donnees_porteur(email="a@x.tn"))
        self.client.post(reverse("comptes:inscription"),
                         donnees_sponsor_entreprise(email="a@x.tn"))
        self.assertEqual(Utilisateur.objects.filter(email="a@x.tn").count(), 2)
        reponse = self.client.post(reverse("comptes:inscription"),
                                   donnees_porteur(email="A@x.tn"))
        self.assertContains(reponse, "existe déjà")
        self.assertEqual(Utilisateur.objects.filter(email="a@x.tn").count(), 2)

    def test_un_email_gmail_est_accepte_pour_tous_les_types(self):  # RG16 assouplie
        self.client.post(reverse("comptes:inscription"), donnees_porteur(email="p@gmail.com"))
        self.client.post(reverse("comptes:inscription"),
                         donnees_sponsor_entreprise(email="s@gmail.com"))
        self.assertEqual(Utilisateur.objects.filter(email__endswith="@gmail.com").count(), 2)

    def test_champs_obligatoires_selon_le_type(self):
        reponse = self.client.post(reverse("comptes:inscription"),
                                   donnees_sponsor_entreprise(matricule_fiscal=""))
        self.assertContains(reponse, "Ce champ est obligatoire")
        reponse = self.client.post(reverse("comptes:inscription"),
                                   donnees_porteur(universite=""))
        self.assertContains(reponse, "Ce champ est obligatoire")
        self.assertFalse(Utilisateur.objects.exists())

    def test_mot_de_passe_trop_faible_refuse(self):
        reponse = self.client.post(reverse("comptes:inscription"),
                                   donnees_porteur(mot_de_passe="12345678"))
        self.assertEqual(reponse.status_code, 200)
        self.assertFalse(Utilisateur.objects.exists())

    def test_bouton_afficher_le_mot_de_passe_present(self):
        for nom in ["comptes:inscription", "comptes:connexion"]:
            self.assertContains(self.client.get(reverse(nom)), 'class="oeil"')

    def test_budget_min_superieur_au_max_refuse(self):
        reponse = self.client.post(reverse("comptes:inscription"),
                                   donnees_sponsor_entreprise(budget_min=9000, budget_max=100))
        self.assertContains(reponse, "supérieur ou égal")


class ConnexionTests(TestCase):
    def assertDeconnecte(self):
        """Une page réservée renvoie vers la connexion : l'utilisateur n'est pas connecté."""
        adresse = reverse("comptes:mon_espace")
        self.assertRedirects(self.client.get(adresse),
                             reverse("comptes:connexion") + "?next=" + adresse)

    def connecter(self, email="a@x.tn", type_compte="porteur", mot_de_passe=MOT_DE_PASSE):
        return self.client.post(reverse("comptes:connexion"), {
            "email": email, "type_compte": type_compte, "mot_de_passe": mot_de_passe})

    def test_compte_valide_se_connecte(self):  # F6.2
        creer_compte("a@x.tn", "porteur")
        self.assertRedirects(self.connecter(), reverse("comptes:mon_espace"),
                             fetch_redirect_response=False)
        # Un porteur connecté est dirigé vers « Mes projets ».
        self.assertRedirects(self.client.get(reverse("comptes:mon_espace")), reverse("mes_projets"))

    def test_compte_en_attente_ne_se_connecte_pas_avec_message_explicite(self):  # F1.2
        creer_compte("a@x.tn", "porteur", statut=StatutCompte.EN_ATTENTE)
        reponse = self.connecter()
        self.assertContains(reponse, "en attente de validation")
        self.assertRedirects(self.client.get(reverse("comptes:mon_espace")),
                             reverse("comptes:connexion") + "?next=" + reverse("comptes:mon_espace"))

    def test_mauvais_mot_de_passe_reste_deconnecte_sans_rien_reveler(self):  # F1.2
        creer_compte("a@x.tn", "porteur", statut=StatutCompte.EN_ATTENTE)
        reponse = self.connecter(mot_de_passe="faux")
        self.assertContains(reponse, "incorrect")
        self.assertNotContains(reponse, "en attente")
        self.assertDeconnecte()

    def test_compte_refuse_voit_le_motif(self):  # F6.2
        creer_compte("a@x.tn", "porteur", statut=StatutCompte.REFUSE,
                     motif_refus="Club introuvable")
        self.assertContains(self.connecter(), "Club introuvable")

    def test_le_type_de_compte_compte_dans_la_connexion(self):  # RG13
        creer_compte("a@x.tn", "porteur")
        self.assertContains(self.connecter(type_compte="sponsor"), "incorrect")
        creer_compte("a@x.tn", "sponsor")
        self.assertRedirects(self.connecter(type_compte="sponsor"), reverse("comptes:mon_espace"))

    def test_compte_suspendu_en_cours_de_session_est_deconnecte(self):  # RG9
        compte = creer_compte("a@x.tn", "porteur")
        self.connecter()
        compte.statut = StatutCompte.SUSPENDU
        compte.save()
        self.assertDeconnecte()

    def test_deconnexion(self):
        creer_compte("a@x.tn", "porteur")
        self.connecter()
        self.client.post(reverse("comptes:deconnexion"))
        self.assertDeconnecte()

    def test_l_admin_se_connecte_avec_son_email_seul(self):  # RG17
        admin = Utilisateur.objects.create_superuser("admin@dspos.tn", MOT_DE_PASSE)
        self.assertEqual(authenticate(username="admin@dspos.tn", password=MOT_DE_PASSE), admin)
        creer_compte("admin@dspos.tn", "porteur")  # un porteur de même email n'est pas l'admin
        self.assertEqual(authenticate(username="admin@dspos.tn", password=MOT_DE_PASSE), admin)
