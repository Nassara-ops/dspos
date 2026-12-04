from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .models import TypeCompte


def _type_requis(type_compte):
    def decorateur(vue):
        @login_required
        @wraps(vue)
        def enveloppe(request, *args, **kwargs):
            if request.user.type_compte != type_compte:
                raise PermissionDenied  # page 403 : réservé à l'autre type de compte
            return vue(request, *args, **kwargs)
        return enveloppe
    return decorateur


porteur_requis = _type_requis(TypeCompte.PORTEUR)
sponsor_requis = _type_requis(TypeCompte.SPONSOR)
