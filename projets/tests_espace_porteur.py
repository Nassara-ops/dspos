import io
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from comptes.models import Domaine, StatutCompte, Utilisateur
from comptes.tests import MOT_DE_PASSE, creer_compte

from .models import Contrepartie, ImageProjet, Projet, StatutProjet

MEDIA_TEST = tempfile.mkdtemp(prefix="dspos_media_")


def image_png(nom="photo.png", couleur="purple"):
    tampon = io.BytesIO()
    Image.new("RGB", (20, 20), couleur).save(tampon, "PNG")
    return SimpleUploadedFile(nom, tampon.getvalue(), content_type="image/png")


def donnees(action="soumettre", paliers=None, **champs):
    """Données POST d'un formulaire de projet. Un palier existant porte ses clés « id » et « projet »."""
    donnees = {
        "titre": "Forum de robotique", "description": "Trois jours de conférences.",
        "domaines": [Domaine.objects.get(nom="Tech").pk], "budget_demande": "2000",
        "ville": "Tunis", "date_evenement": "", "action": action,
    }
    donnees.update(champs)
    if paliers is None:
        paliers = [{"titre": "Palier Bronze", "description": "Logo sur affiche", "montant": "500"}]
    donnees.update({
        "paliers-TOTAL_FORMS": len(paliers),
        "paliers-INITIAL_FORMS": sum(1 for p in paliers if "id" in p),
        "paliers-MIN_NUM_FORMS": 0, "paliers-MAX_NUM_FORMS": 1000,
    })
    for i, palier in enumerate(paliers):
        for cle, valeur in palier.items():
            donnees[f"paliers-{i}-{cle}"] = valeur
    return donnees


@override_settings(MEDIA_ROOT=MEDIA_TEST)
class EspacePorteurTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TEST, ignore_errors=True)

    def setUp(self):
        self.porteur = creer_compte("p@x.tn", "porteur")
        self.client.force_login(self.porteur)
        self.nouveau = reverse("creer_projet")

    def creer(self, action="soumettre", **kw):
        return self.client.post(self.nouveau, donnees(action, **kw))

    def projet_existant(self, statut=StatutProjet.BROUILLON, porteur=None, **champs):
        projet = Projet.objects.create(
            porteur=porteur or self.porteur, titre="Forum de robotique", description="Trois jours de conférences.",
            budget_demande=2000, ville="Tunis", statut=statut, **champs)
        projet.domaines.add(Domaine.objects.get(nom="Tech"))
        Contrepartie.objects.create(projet=projet, titre="Palier Bronze",
                                    description="Logo sur affiche", montant=500)
        return projet

    def donnees_modification(self, projet, action="enregistrer", **champs):
        palier = projet.contreparties.get()
        return donnees(action, paliers=[{
            "id": palier.pk, "projet": projet.pk, "titre": palier.titre,
            "description": palier.description, "montant": str(palier.montant)}], **champs)

    def modifier(self, projet, action="enregistrer", **champs):
        return self.client.post(reverse("modifier_projet", args=[projet.pk]),
                                self.donnees_modification(projet, action, **champs))


class AccesTests(EspacePorteurTestCase):
    def test_les_pages_exigent_un_compte_porteur(self):
        projet = self.projet_existant()
        adresses = [reverse("mes_projets"), self.nouveau, reverse("modifier_projet", args=[projet.pk]),
                    reverse("supprimer_projet", args=[projet.pk])]
        self.client.logout()
        for adresse in adresses:
            self.assertRedirects(self.client.get(adresse), reverse("comptes:connexion") + "?next=" + adresse,
                                 fetch_redirect_response=False)
        self.client.force_login(creer_compte("s@x.tn", "sponsor"))
        for adresse in adresses:
            self.assertEqual(self.client.get(adresse).status_code, 403, adresse)

    def test_un_porteur_ne_voit_ni_ne_modifie_les_projets_des_autres(self):  # RG2
        autre = creer_compte("autre@x.tn", "porteur")
        projet = self.projet_existant(porteur=autre)
        self.assertNotContains(self.client.get(reverse("mes_projets")), "Forum de robotique")
        for nom in ["modifier_projet", "supprimer_projet"]:
            adresse = reverse(nom, args=[projet.pk])
            self.assertEqual(self.client.get(adresse).status_code, 404)
            self.assertEqual(self.client.post(adresse, donnees()).status_code, 404)
        self.assertTrue(Projet.objects.filter(pk=projet.pk).exists())

    def test_mon_espace_et_le_menu_menent_les_porteurs_vers_mes_projets(self):
        self.assertRedirects(self.client.get(reverse("comptes:mon_espace")), reverse("mes_projets"))
        self.assertContains(self.client.get(reverse("accueil")), "Mes projets")
        self.client.force_login(creer_compte("s@x.tn", "sponsor"))
        self.assertNotContains(self.client.get(reverse("accueil")), "Mes projets")
        self.assertEqual(self.client.get(reverse("comptes:mon_espace")).status_code, 200)

    def test_etat_vide(self):
        self.assertContains(self.client.get(reverse("mes_projets")), "pas encore de projet")


class CreationTests(EspacePorteurTestCase):
    def test_soumettre_un_projet_complet(self):  # F2.1
        reponse = self.creer("soumettre")
        self.assertRedirects(reponse, reverse("mes_projets"))
        projet = Projet.objects.get()
        self.assertEqual((projet.porteur, projet.statut), (self.porteur, StatutProjet.EN_ATTENTE))
        self.assertEqual([d.nom for d in projet.domaines.all()], ["Tech"])
        self.assertEqual(projet.contreparties.get().montant, 500)
        page = self.client.get(reverse("mes_projets"))
        self.assertContains(page, "En attente de validation")
        self.assertContains(page, "Forum de robotique")

    def test_un_projet_en_attente_n_apparait_pas_dans_le_catalogue(self):  # F2.1
        self.creer("soumettre")
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("catalogue")), "Forum de robotique")

    def test_enregistrer_un_brouillon_incomplet(self):  # RG4 : domaines et paliers exigés à la soumission seulement
        reponse = self.creer("brouillon", domaines=[], paliers=[{"titre": "", "description": "", "montant": ""}])
        self.assertRedirects(reponse, reverse("mes_projets"))
        projet = Projet.objects.get()
        self.assertEqual(projet.statut, StatutProjet.BROUILLON)
        self.assertEqual((projet.domaines.count(), projet.contreparties.count()), (0, 0))
        self.assertContains(self.client.get(reverse("mes_projets")), "Brouillon")

    def test_soumettre_sans_palier_ou_sans_domaine_est_refuse(self):  # RG4
        sans_palier = self.creer("soumettre", paliers=[])
        self.assertContains(sans_palier, "au moins un palier")
        sans_domaine = self.creer("soumettre", domaines=[])
        self.assertContains(sans_domaine, "au moins un domaine")
        palier_vide = self.creer("soumettre", paliers=[{"titre": "", "description": "", "montant": ""}])
        self.assertContains(palier_vide, "Ce champ est obligatoire")
        self.assertFalse(Projet.objects.exists())

    def test_champs_invalides_refuses(self):
        for champs in [{"titre": ""}, {"description": ""}, {"budget_demande": "0"},
                       {"budget_demande": "-5"}, {"ville": "Paris"}, {"ville": ""}]:
            self.assertEqual(self.creer("brouillon", **champs).status_code, 200, champs)
        palier_invalide = self.creer("soumettre", paliers=[{"titre": "Or", "description": "x", "montant": "0"}])
        self.assertEqual(palier_invalide.status_code, 200)
        self.assertFalse(Projet.objects.exists())

    def test_la_date_de_l_evenement_ne_peut_pas_etre_passee(self):
        hier = (timezone.localdate() - timedelta(days=1)).isoformat()
        demain = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.assertContains(self.creer("brouillon", date_evenement=hier), "dans le passé")
        self.creer("brouillon", date_evenement=demain)
        self.assertEqual(Projet.objects.get().date_evenement.isoformat(), demain)

    def test_plusieurs_paliers(self):  # F2.3
        self.creer("soumettre", paliers=[
            {"titre": "Bronze", "description": "Logo", "montant": "500"},
            {"titre": "Argent", "description": "Logo et stand", "montant": "1500"},
            {"titre": "Or", "description": "Logo, stand, intervention", "montant": "3000"}])
        self.assertEqual([p.titre for p in Projet.objects.get().contreparties.all()],
                         ["Bronze", "Argent", "Or"])

    def test_la_touche_entree_n_envoie_pas_le_projet(self):
        html = self.client.get(self.nouveau).content.decode()
        premier_bouton = html.index('name="action" value=')
        self.assertEqual(html[premier_bouton:premier_bouton + 30], 'name="action" value="brouillon')


class ImagesTests(EspacePorteurTestCase):
    def test_une_seule_image(self):
        self.creer("soumettre", images=[image_png()])
        self.assertEqual(ImageProjet.objects.count(), 1)
        self.assertTrue(Path(MEDIA_TEST, ImageProjet.objects.get().image.name).exists())

    def test_plusieurs_images_sans_limite_de_nombre(self):
        self.creer("soumettre", images=[image_png(f"p{i}.png") for i in range(7)])
        self.assertEqual(Projet.objects.get().images.count(), 7)

    def test_un_projet_peut_n_avoir_aucune_image(self):
        self.creer("soumettre")
        self.assertEqual(ImageProjet.objects.count(), 0)

    def test_un_fichier_qui_n_est_pas_une_image_est_refuse(self):
        faux = SimpleUploadedFile("virus.png", b"<script>alert(1)</script>", content_type="image/png")
        self.assertContains(self.creer("soumettre", images=[faux]), "image valide")
        svg = SimpleUploadedFile("logo.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>",
                                 content_type="image/svg+xml")
        self.assertEqual(self.creer("soumettre", images=[svg]).status_code, 200)
        self.assertFalse(Projet.objects.exists())

    def test_une_image_trop_lourde_est_refusee(self):
        with patch("projets.forms.TAILLE_MAX_IMAGE", 10):
            reponse = self.creer("soumettre", images=[image_png("grosse.png")])
        self.assertContains(reponse, "dépasse 5 Mo")
        self.assertFalse(Projet.objects.exists())

    def test_retirer_une_image_supprime_aussi_le_fichier(self):
        projet = self.projet_existant(StatutProjet.BROUILLON)
        image = ImageProjet.objects.create(projet=projet, image=image_png("a.png"))
        chemin = Path(MEDIA_TEST, image.image.name)
        self.assertTrue(chemin.exists())
        self.modifier(projet, "brouillon", images_a_retirer=[image.pk])
        self.assertFalse(ImageProjet.objects.exists())
        self.assertFalse(chemin.exists())

    def test_ajouter_des_images_en_modifiant(self):
        projet = self.projet_existant(StatutProjet.BROUILLON)
        self.modifier(projet, "brouillon", images=[image_png("a.png"), image_png("b.png")])
        self.assertEqual(projet.images.count(), 2)
        page = self.client.get(reverse("modifier_projet", args=[projet.pk]))
        self.assertContains(page, "Image 1 du projet")
        self.assertContains(page, "Image 2 du projet")

    def test_on_ne_peut_pas_retirer_l_image_d_un_autre_projet(self):
        autre = self.projet_existant(StatutProjet.BROUILLON, porteur=creer_compte("o@x.tn", "porteur"))
        image = ImageProjet.objects.create(projet=autre, image=image_png("a.png"))
        mien = self.projet_existant(StatutProjet.BROUILLON)
        self.modifier(mien, "brouillon", images_a_retirer=[image.pk])
        self.assertTrue(ImageProjet.objects.filter(pk=image.pk).exists())


class ModificationTests(EspacePorteurTestCase):
    def test_soumettre_un_brouillon_existant(self):
        projet = self.projet_existant(StatutProjet.BROUILLON)
        self.assertRedirects(self.modifier(projet, "soumettre"), reverse("mes_projets"))
        projet.refresh_from_db()
        self.assertEqual(projet.statut, StatutProjet.EN_ATTENTE)

    def test_retirer_un_palier(self):
        projet = self.projet_existant(StatutProjet.BROUILLON)
        palier = projet.contreparties.get()
        self.client.post(reverse("modifier_projet", args=[projet.pk]), donnees("brouillon", paliers=[{
            "id": palier.pk, "projet": projet.pk, "titre": palier.titre,
            "description": palier.description, "montant": "500", "DELETE": "on"}]))
        self.assertEqual(projet.contreparties.count(), 0)

    def test_modification_importante_d_un_projet_publie_le_renvoie_en_validation(self):  # RG3
        for champ, valeur in [("titre", "Nouveau titre"), ("description", "Autre description"),
                              ("budget_demande", "2500")]:
            projet = self.projet_existant(StatutProjet.PUBLIE)
            reponse = self.modifier(projet, **{champ: valeur})
            self.assertRedirects(reponse, reverse("mes_projets"))
            projet.refresh_from_db()
            self.assertEqual(projet.statut, StatutProjet.EN_ATTENTE, champ)
            self.client.logout()
            self.assertNotContains(self.client.get(reverse("catalogue")), valeur)
            self.client.force_login(self.porteur)
            Projet.objects.all().delete()

    def test_modification_mineure_d_un_projet_publie_le_laisse_publie(self):  # RG3
        projet = self.projet_existant(StatutProjet.PUBLIE)
        self.modifier(projet, ville="Sfax", date_evenement=(timezone.localdate() + timedelta(days=30)).isoformat())
        projet.refresh_from_db()
        self.assertEqual((projet.statut, projet.ville), (StatutProjet.PUBLIE, "Sfax"))

    def test_enregistrer_sans_rien_changer_ne_change_pas_le_statut(self):
        projet = self.projet_existant(StatutProjet.PUBLIE)
        self.modifier(projet)
        projet.refresh_from_db()
        self.assertEqual(projet.statut, StatutProjet.PUBLIE)

    def test_un_projet_en_attente_reste_en_attente_apres_modification(self):
        projet = self.projet_existant(StatutProjet.EN_ATTENTE)
        self.modifier(projet, titre="Titre corrigé")
        projet.refresh_from_db()
        self.assertEqual((projet.statut, projet.titre), (StatutProjet.EN_ATTENTE, "Titre corrigé"))

    def test_projet_refuse_motif_visible_puis_correction_et_nouvelle_soumission(self):  # RG7, F2.4
        projet = self.projet_existant(StatutProjet.REFUSE, motif_refus="Budget irréaliste")
        self.assertContains(self.client.get(reverse("mes_projets")), "Budget irréaliste")
        page = self.client.get(reverse("modifier_projet", args=[projet.pk]))
        self.assertContains(page, "Budget irréaliste")
        self.assertContains(page, "Corriger et soumettre à nouveau")
        self.modifier(projet, "soumettre", budget_demande="1500")
        projet.refresh_from_db()
        self.assertEqual((projet.statut, projet.budget_demande, projet.motif_refus),
                         (StatutProjet.EN_ATTENTE, 1500, ""))

    def test_un_porteur_ne_peut_pas_se_publier_lui_meme(self):
        projet = self.projet_existant(StatutProjet.BROUILLON)
        for action in ["publier", "publie", "soumettre", "brouillon", "enregistrer", ""]:
            self.modifier(projet, action)
            projet.refresh_from_db()
            self.assertNotEqual(projet.statut, StatutProjet.PUBLIE, action)
        pirate = donnees("soumettre", statut="publie")
        self.client.post(reverse("modifier_projet", args=[projet.pk]), pirate)
        projet.refresh_from_db()
        self.assertNotEqual(projet.statut, StatutProjet.PUBLIE)

    def test_un_brouillon_ne_peut_pas_etre_force_en_publie_ni_un_publie_en_brouillon(self):
        publie = self.projet_existant(StatutProjet.PUBLIE)
        self.modifier(publie, "brouillon")
        publie.refresh_from_db()
        self.assertEqual(publie.statut, StatutProjet.PUBLIE)  # l'action « brouillon » est ignorée


class SuppressionTests(EspacePorteurTestCase):
    def test_supprimer_un_projet_avec_confirmation(self):  # F2.2
        projet = self.projet_existant(StatutProjet.PUBLIE)
        adresse = reverse("supprimer_projet", args=[projet.pk])
        self.assertContains(self.client.get(adresse), "Voulez-vous vraiment supprimer")
        self.assertTrue(Projet.objects.exists())  # un simple affichage ne supprime rien
        self.assertRedirects(self.client.post(adresse), reverse("mes_projets"))
        self.assertFalse(Projet.objects.exists())
        self.assertFalse(Contrepartie.objects.exists())

    def test_supprimer_efface_aussi_les_fichiers_images(self):
        projet = self.projet_existant(StatutProjet.BROUILLON)
        image = ImageProjet.objects.create(projet=projet, image=image_png("a.png"))
        chemin = Path(MEDIA_TEST, image.image.name)
        self.assertTrue(chemin.exists())
        self.client.post(reverse("supprimer_projet", args=[projet.pk]))
        self.assertFalse(chemin.exists())


class ParcoursCompletTests(EspacePorteurTestCase):
    def test_du_formulaire_au_catalogue_apres_validation_de_l_admin(self):
        self.creer("soumettre", images=[image_png()])
        projet = Projet.objects.get()
        admin = Utilisateur.objects.create_superuser("admin@dspos.tn", MOT_DE_PASSE)
        self.client.force_login(admin)
        self.client.post(reverse("admin:projets_projet_changelist"), {
            "action": "publier_projets", "_selected_action": [projet.pk]})
        self.client.logout()
        catalogue = self.client.get(reverse("catalogue"))
        self.assertContains(catalogue, "Forum de robotique")
        self.assertContains(catalogue, "1 palier de contreparties")
        self.client.force_login(self.porteur)
        self.assertContains(self.client.get(reverse("mes_projets")), "Publié")

    def test_les_messages_de_confirmation_s_affichent(self):
        reponse = self.client.post(self.nouveau, donnees("soumettre"), follow=True)
        self.assertContains(reponse, "en attente de validation par un administrateur")
