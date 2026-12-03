from getpass import getpass

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from comptes.models import TypeCompte, Utilisateur


class Command(BaseCommand):
    help = "Crée un compte administrateur (jamais par l'inscription publique)."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--nom", default="Administrateur")

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        if Utilisateur.objects.filter(email=email, type_compte=TypeCompte.ADMIN).exists():
            raise CommandError(f"Un administrateur existe déjà avec l'email {email}.")

        mot_de_passe = getpass("Mot de passe : ")
        if mot_de_passe != getpass("Mot de passe (confirmation) : "):
            raise CommandError("Les deux mots de passe ne correspondent pas.")
        try:
            password_validation.validate_password(mot_de_passe)
        except ValidationError as erreur:
            raise CommandError(" ".join(erreur.messages))

        Utilisateur.objects.create_superuser(email, mot_de_passe, nom_complet=options["nom"])
        self.stdout.write(self.style.SUCCESS(f"Administrateur {email} créé."))
