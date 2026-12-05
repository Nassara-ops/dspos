from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

COTE_MAX = 1600  # pixels : assez net pour une fiche, assez léger pour un catalogue


def reduire_image(fichier):
    """Redimensionne l'image, applique son orientation et supprime ses métadonnées (EXIF, dont le GPS).

    Une photo de téléphone fait plusieurs Mo et peut contenir la position de celui qui l'a prise :
    on n'enregistre qu'une version réduite et nettoyée.
    """
    fichier.seek(0)
    with Image.open(fichier) as origine:
        format_origine = origine.format
        image = ImageOps.exif_transpose(origine)
        image.thumbnail((COTE_MAX, COTE_MAX))
        sortie = BytesIO()
        if format_origine == "PNG":
            image.save(sortie, "PNG", optimize=True)
            extension = ".png"
        else:
            image.convert("RGB").save(sortie, "JPEG", quality=85, optimize=True)
            extension = ".jpg"
    return ContentFile(sortie.getvalue(), name=Path(fichier.name).stem + extension)
