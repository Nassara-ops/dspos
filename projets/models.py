from django.db import models

# Create your models here.
from django.conf import settings


from comptes.models import Domaine

GOUVERNORATS = [(nom, nom) for nom in [
    "Ariana", "Béja", "Ben Arous", "Bizerte", "Gabès", "Gafsa", "Jendouba",
    "Kairouan", "Kasserine", "Kébili", "Le Kef", "Mahdia", "La Manouba",
    "Médenine", "Monastir", "Nabeul", "Sfax", "Sidi Bouzid", "Siliana",
    "Sousse", "Tataouine", "Tozeur", "Tunis", "Zaghouan",
]]


class StatutProjet(models.TextChoices):
    BROUILLON = "brouillon", "Brouillon"
    EN_ATTENTE = "en_attente", "En attente de validation"
    PUBLIE = "publie", "Publié"
    REFUSE = "refuse", "Refusé"


class Projet(models.Model):
    porteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="projets")
    titre = models.CharField(max_length=200)
    description = models.TextField()
    domaines = models.ManyToManyField(Domaine, related_name="projets")
    budget_demande = models.PositiveIntegerField("budget demandé (DT)")
    ville = models.CharField("ville / gouvernorat", max_length=30, choices=GOUVERNORATS)
    date_evenement = models.DateField("date de l'événement", null=True, blank=True)
    statut = models.CharField(max_length=12, choices=StatutProjet.choices,
                              default=StatutProjet.BROUILLON)
    motif_refus = models.TextField("motif du refus", blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    date_modification = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date_creation"]

    def __str__(self):
        return self.titre
    
    @property
    def image_principale(self):
        """Première image ajoutée (affichée sur les cartes du catalogue), ou None."""
        return self.images.first()


class ImageProjet(models.Model):
    """Un projet peut avoir autant d'images que son porteur le souhaite."""
    projet = models.ForeignKey(Projet, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="projets/")
    date_ajout = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"Image de {self.projet}"


class Contrepartie(models.Model):
    projet = models.ForeignKey(Projet, on_delete=models.CASCADE, related_name="contreparties")
    titre = models.CharField(max_length=100)
    description = models.TextField()
    montant = models.PositiveIntegerField("montant (DT)")

    class Meta:
        ordering = ["montant"]

    def __str__(self):
        return f"{self.titre} ({self.montant} DT)"


class Interet(models.Model):
    """Manifestation d'intérêt d'un sponsor pour un projet (RG5 : une seule fois)."""
    sponsor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="interets")
    projet = models.ForeignKey(Projet, on_delete=models.CASCADE, related_name="interets")
    palier = models.ForeignKey(Contrepartie, on_delete=models.SET_NULL, null=True, blank=True)
    message = models.TextField()
    date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date"]
        verbose_name = "manifestation d'intérêt"
        constraints = [
            models.UniqueConstraint(fields=["sponsor", "projet"], name="un_interet_par_projet"),
        ]

    def __str__(self):
        return f"{self.sponsor} → {self.projet}"