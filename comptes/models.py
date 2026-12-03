

# Create your models here.
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models


class TypeCompte(models.TextChoices):
    PORTEUR = "porteur", "Porteur de projet"
    SPONSOR = "sponsor", "Sponsor"
    ADMIN = "admin", "Administrateur"


class StatutCompte(models.TextChoices):
    EN_ATTENTE = "en_attente", "En attente de validation"
    VALIDE = "valide", "Validé"
    REFUSE = "refuse", "Refusé"
    SUSPENDU = "suspendu", "Suspendu"


class Domaine(models.Model):
    """Référentiel partagé : domaines d'intérêt des sponsors et domaines des projets."""
    nom = models.CharField(max_length=50, unique=True)

    class Meta:
        ordering = ["nom"]

    def __str__(self):
        return self.nom


class UtilisateurManager(BaseUserManager):
    use_in_migrations = True

    def _creer(self, email, type_compte, password, **extra):
        if not email:
            raise ValueError("L'email est obligatoire.")
        utilisateur = self.model(email=email, type_compte=type_compte, **extra)
        utilisateur.set_password(password)
        utilisateur.save(using=self._db)
        return utilisateur

    def create_user(self, email, type_compte, password=None, **extra):
        """Compte porteur ou sponsor : en attente de validation par défaut (RG11)."""
        return self._creer(email, type_compte, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        """Compte administrateur : créé par l'équipe, jamais par l'inscription (RG17)."""
        extra.setdefault("nom_complet", "Administrateur")
        extra.update(is_staff=True, is_superuser=True, statut=StatutCompte.VALIDE)
        return self._creer(email, TypeCompte.ADMIN, password, **extra)


class Utilisateur(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField("email")
    type_compte = models.CharField("type de compte", max_length=10, choices=TypeCompte.choices)
    nom_complet = models.CharField("nom complet", max_length=150)
    langue = models.CharField(max_length=2, default="fr")
    statut = models.CharField(max_length=12, choices=StatutCompte.choices,
                              default=StatutCompte.EN_ATTENTE)
    motif_refus = models.TextField("motif du refus", blank=True)
    is_staff = models.BooleanField(default=False)
    date_inscription = models.DateTimeField(auto_now_add=True)

    # Clé technique unique "type:email" : Django exige un identifiant unique,
    # alors que l'unicité métier porte sur le couple (email, type_compte) (RG12).
    identifiant = models.CharField(max_length=300, unique=True, editable=False)

    USERNAME_FIELD = "identifiant"
    REQUIRED_FIELDS = []

    objects = UtilisateurManager()

    class Meta:
        verbose_name = "utilisateur"
        constraints = [
            models.UniqueConstraint(
                fields=["email", "type_compte"],
                name="email_unique_par_type",
                violation_error_message="Un compte de ce type existe déjà avec cet email.",
            ),
        ]

    @property
    def is_active(self):
        """Seul un compte validé peut se connecter (RG11)."""
        return self.statut == StatutCompte.VALIDE
    
    def get_short_name(self):
        """Affiché par l'interface d'administration à la place de l'identifiant technique."""
        return self.email

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        self.identifiant = f"{self.type_compte}:{self.email}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.email} ({self.get_type_compte_display()})"


class ProfilPorteur(models.Model):
    class TypePorteur(models.TextChoices):
        CLUB = "club_universitaire", "Club universitaire"
        ASSOCIATION = "association", "Association"
        ETUDIANT = "etudiant", "Étudiant"
        STARTUP = "startup", "Startup"
        ARTISTE = "artiste", "Artiste / créateur"
        SPORTIF = "sportif", "Sportif"
        PARTICULIER = "particulier", "Particulier (seul)"

    utilisateur = models.OneToOneField(Utilisateur, on_delete=models.CASCADE,
                                       related_name="profil_porteur")
    type_porteur = models.CharField("type de porteur", max_length=20, choices=TypePorteur.choices)
    nom_organisation = models.CharField("nom de l'organisation", max_length=150, blank=True)
    universite = models.CharField("université", max_length=150, blank=True)
    ville = models.CharField(max_length=100)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.nom_organisation or self.utilisateur.nom_complet


class ProfilSponsor(models.Model):
    class TypeSponsor(models.TextChoices):
        ENTREPRISE = "entreprise", "Entreprise / institution"
        PARTICULIER = "particulier", "Particulier (mécène)"

    utilisateur = models.OneToOneField(Utilisateur, on_delete=models.CASCADE,
                                       related_name="profil_sponsor")
    type_sponsor = models.CharField("type de sponsor", max_length=12, choices=TypeSponsor.choices)
    # Entreprise ou institution
    nom_officiel = models.CharField("nom officiel", max_length=150, blank=True)
    matricule_fiscal = models.CharField("matricule fiscal / registre", max_length=50, blank=True)
    site_web = models.URLField("site web", blank=True)
    # Particulier
    telephone = models.CharField("téléphone", max_length=20, blank=True)
    profession = models.CharField("profession / activité", max_length=100, blank=True)
    # Commun
    linkedin = models.URLField("profil LinkedIn", blank=True)
    secteur = models.CharField(max_length=100, blank=True)
    ville = models.CharField(max_length=100, blank=True)
    domaines = models.ManyToManyField(Domaine, blank=True, related_name="sponsors_interesses")
    budget_min = models.PositiveIntegerField("budget minimum (DT)", null=True, blank=True)
    budget_max = models.PositiveIntegerField("budget maximum (DT)", null=True, blank=True)

    def __str__(self):
        return self.nom_officiel or self.utilisateur.nom_complet
