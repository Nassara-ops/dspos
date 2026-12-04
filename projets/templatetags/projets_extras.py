from django import template

from projets.budget import tranche_budget as _tranche_budget

register = template.Library()


@register.filter
def tranche_budget(montant):
    """Tranche affichée aux visiteurs à la place du budget exact (RG14)."""
    return _tranche_budget(montant)
