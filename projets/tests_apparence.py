import io
import shutil
import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from comptes.models import Domaine, ProfilPorteur, StatutCompte
from comptes.tests import creer_compte

from .images import COTE_MAX
from .models import Contrepartie, ImageProjet, Projet, StatutProjet
from .tests_espace_porteur import donnees

MEDIA_APPARENCE = tempfile.mkdtemp(prefix="dspos_apparence_")


def televersement(nom, image, format_, **options):
    tampon = io.BytesIO()
    image.save(tampon, format_, **options)
    return SimpleUploadedFile(nom, tampon.getvalue(), content_type=f"image/{format_.lower()}")


@override_settings(MEDIA_ROOT=MEDIA_APPARENCE)
class ImagesTeleversees(TestCase):
    """Les photos sont réduites et nettoyées : plus légères, et sans la position GPS de l'auteur."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_APPARENCE, ignore_errors=True)

    def setUp(self):
        self.porteur = creer_compte("p@x.tn", "porteur")
        self.client.force_login(self.porteur)

    def envoyer(self, fichier):
        self.client.post(reverse("creer_projet"), donnees("soumettre", images=[fichier]))
        stockee = ImageProjet.objects.get().image
        return Image.open(Path(MEDIA_APPARENCE, stockee.name))

    def test_une_grande_photo_est_reduite_en_gardant_ses_proportions(self):
        photo = Image.new("RGB", (3200, 2000), "purple")
        fichier = televersement("grande.jpg", photo, "JPEG", quality=100)
        poids_origine = fichier.size
        resultat = self.envoyer(fichier)
        self.assertEqual(resultat.size, (COTE_MAX, COTE_MAX * 2000 // 3200))
        self.assertEqual(resultat.format, "JPEG")
        stockee = Path(MEDIA_APPARENCE, ImageProjet.objects.get().image.name)
        self.assertLess(stockee.stat().st_size, poids_origine)

    def test_une_petite_image_n_est_pas_agrandie(self):
        self.assertEqual(self.envoyer(televersement("p.png", Image.new("RGB", (20, 20)), "PNG")).size, (20, 20))

    def test_les_metadonnees_exif_sont_supprimees(self):  # vie privée : position GPS, appareil, date
        exif = Image.Exif()
        exif[0x010F] = "AppareilSecret"
        exif[0x8825] = {1: "N", 2: (36.0, 49.0, 0.0), 3: "E", 4: (10.0, 11.0, 0.0)}  # coordonnées GPS
        fichier = televersement("gps.jpg", Image.new("RGB", (100, 100), "green"), "JPEG", exif=exif)
        self.assertIn(b"AppareilSecret", fichier.read())
        fichier.seek(0)
        resultat = self.envoyer(fichier)
        self.assertEqual(len(resultat.getexif()), 0)
        stockee = Path(MEDIA_APPARENCE, ImageProjet.objects.get().image.name)
        self.assertNotIn(b"AppareilSecret", stockee.read_bytes())

    def test_l_orientation_de_la_photo_est_appliquee(self):
        exif = Image.Exif()
        exif[0x0112] = 6  # photo prise à l'horizontale, à tourner d'un quart de tour
        fichier = televersement("tourne.jpg", Image.new("RGB", (100, 40), "red"), "JPEG", exif=exif)
        self.assertEqual(self.envoyer(fichier).size, (40, 100))

    def test_un_png_transparent_reste_un_png_transparent(self):
        logo = Image.new("RGBA", (60, 60), (91, 42, 158, 0))
        resultat = self.envoyer(televersement("logo.png", logo, "PNG"))
        self.assertEqual((resultat.format, resultat.mode), ("PNG", "RGBA"))


class CouverturesEtAccueil(TestCase):
    def setUp(self):
        self.porteur = creer_compte("p@x.tn", "porteur")
        ProfilPorteur.objects.create(utilisateur=self.porteur, type_porteur="club_universitaire",
                                     nom_organisation="Club Robotique", ville="Tunis")
        self.projet = Projet.objects.create(
            porteur=self.porteur, titre="Forum de robotique", description="Secret.", budget_demande=2000,
            ville="Tunis", statut=StatutProjet.PUBLIE)
        self.projet.domaines.add(Domaine.objects.get(nom="Tech"))
        Contrepartie.objects.create(projet=self.projet, titre="Bronze", description="Logo", montant=500)
        ImageProjet.objects.create(projet=self.projet, image="projets/couverture.jpg")
        self.sponsor = creer_compte("s@x.tn", "sponsor")

    def test_l_image_de_couverture_n_est_montree_qu_aux_sponsors(self):  # RG14 : l'aperçu public n'a pas d'image
        for page in ["catalogue", "accueil"]:
            adresse = reverse(page)
            self.assertNotContains(self.client.get(adresse), "couverture.jpg")  # visiteur
            self.client.force_login(self.porteur)
            self.assertNotContains(self.client.get(adresse), "couverture.jpg")
            self.client.force_login(self.sponsor)
            self.assertContains(self.client.get(adresse), "/media/projets/couverture.jpg")
            self.client.logout()

    def test_sans_image_une_couverture_en_degrade_est_utilisee(self):
        self.projet.images.all().delete()
        self.client.force_login(self.sponsor)
        html = self.client.get(reverse("catalogue")).content.decode()
        self.assertRegex(html, r'class="couverture couv-\d"')
        self.assertNotIn("<img", html.split('class="carte carte-projet"')[1].split("</article>")[0])

    def test_les_statistiques_de_l_accueil(self):
        creer_compte("autre@x.tn", "sponsor")
        creer_compte("attente@x.tn", "porteur", statut=StatutCompte.EN_ATTENTE)  # non comptée
        html = self.client.get(reverse("accueil")).content.decode()
        self.assertRegex(html, r"<strong>1</strong><span>projet publié</span>")
        self.assertRegex(html, r"<strong>1</strong><span>porteur de projet</span>")
        self.assertRegex(html, r"<strong>2</strong><span>sponsors</span>")

    def test_pas_de_statistiques_tant_qu_aucun_projet_n_est_publie(self):
        Projet.objects.all().delete()
        self.assertNotContains(self.client.get(reverse("accueil")), 'class="stats"')

    def test_les_boutons_de_l_accueil_dependent_du_role(self):
        visiteur = self.client.get(reverse("accueil")).content.decode()
        self.assertIn("Je porte un projet", visiteur)
        self.assertIn("Prêt à passer à l'action", visiteur)
        self.client.force_login(self.porteur)
        porteur = self.client.get(reverse("accueil")).content.decode()
        self.assertIn(reverse("creer_projet"), porteur)
        self.assertNotIn("Je porte un projet", porteur)
        self.assertNotIn("Prêt à passer à l'action", porteur)
        self.client.force_login(self.sponsor)
        sponsor = self.client.get(reverse("accueil")).content.decode()
        self.assertIn("Parcourir le catalogue", sponsor)
        self.assertNotIn("Je suis sponsor", sponsor)

    def test_les_pages_d_information_s_affichent(self):
        for nom in ["comment_ca_marche", "espace_sponsors"]:
            reponse = self.client.get(reverse(nom))
            self.assertEqual(reponse.status_code, 200)
            self.assertContains(reponse, "<svg")  # icônes
