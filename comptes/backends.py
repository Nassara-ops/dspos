from django.contrib.auth.backends import ModelBackend

from .models import TypeCompte, Utilisateur


class EmailTypeBackend(ModelBackend):
    """Authentifie avec (email, type de compte, mot de passe) : RG13.

    Pour l'interface d'administration, Django n'envoie qu'un champ « username » :
    on le lit comme l'email d'un compte de type administrateur.

    Ce backend renvoie le compte même s'il n'est pas validé : c'est le formulaire de
    connexion qui refuse alors la connexion avec un message explicite. Les pages, elles,
    sont protégées par ModelBackend.get_user, qui ignore tout compte non validé.
    """

    def authenticate(self, request, username=None, password=None,
                     email=None, type_compte=None, **kwargs):
        if email is None:
            email, type_compte = username, TypeCompte.ADMIN
        if not email or not type_compte or password is None:
            return None
        try:
            utilisateur = Utilisateur.objects.get(
                email=email.strip().lower(), type_compte=type_compte)
        except Utilisateur.DoesNotExist:
            Utilisateur().set_password(password)  # même temps de calcul : on ne révèle rien
            return None
        return utilisateur if utilisateur.check_password(password) else None
