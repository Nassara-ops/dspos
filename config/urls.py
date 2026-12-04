from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

from projets import views as vues_projets

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("", vues_projets.accueil, name="accueil"),
    path("comment-ca-marche/",
         TemplateView.as_view(template_name="pages/comment_ca_marche.html"),
         name="comment_ca_marche"),
    path("espace-sponsors/",
         TemplateView.as_view(template_name="pages/espace_sponsors.html"),
         name="espace_sponsors"),
    path("comptes/", include("comptes.urls")),
    path("", include("projets.urls")),
]

if settings.DEBUG:
    # En développement seulement : sert les images téléversées (dossier media/).
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
