"""Tranches de budget : une seule définition pour l'aperçu public (RG14) et le filtre du catalogue."""

ESPACE = "\u00a0"  # espace insécable : « 1 000 DT » ne se coupe jamais en fin de ligne
E = ESPACE

# (code dans l'adresse, libellé, minimum inclus, maximum inclus)
TRANCHES = [
    ("moins-1000", f"Moins de 1{E}000{E}DT", None, 999),
    ("1000-3000", f"1{E}000{E}–{E}3{E}000{E}DT", 1000, 3000),
    ("3000-5000", f"3{E}000{E}–{E}5{E}000{E}DT", 3001, 5000),
    ("plus-5000", f"Plus de 5{E}000{E}DT", 5001, None),
]


def tranche_budget(montant):
    """Libellé de la tranche d'un montant, affiché aux visiteurs à la place du budget exact."""
    for _code, libelle, minimum, maximum in TRANCHES:
        if (minimum is None or montant >= minimum) and (maximum is None or montant <= maximum):
            return libelle


def bornes(code):
    """(minimum, maximum) d'une tranche, ou None si le code est inconnu."""
    for code_tranche, _libelle, minimum, maximum in TRANCHES:
        if code_tranche == code:
            return minimum, maximum
    return None
