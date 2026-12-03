from django import template

register = template.Library()

ESPACE = "\u00a0"  # espace insécable : « 1 000 DT » ne se coupe jamais en fin de ligne


@register.filter
def tranche_budget(montant):
    """Tranche affichée aux visiteurs à la place du budget exact (RG14)."""
    if montant < 1000:
        return f"Moins de 1{ESPACE}000{ESPACE}DT"
    if montant <= 3000:
        return f"1{ESPACE}000{ESPACE}–{ESPACE}3{ESPACE}000{ESPACE}DT"
    if montant <= 5000:
        return f"3{ESPACE}000{ESPACE}–{ESPACE}5{ESPACE}000{ESPACE}DT"
    return f"Plus de 5{ESPACE}000{ESPACE}DT"
