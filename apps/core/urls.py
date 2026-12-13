from django.contrib.auth import views as auth_views
from django.urls import include, path

from . import views
from .login_throttle import ThrottledAuthenticationForm

urlpatterns = [
    path("", views.home, name="home"),
    path(
        "entrar/",
        auth_views.LoginView.as_view(
            authentication_form=ThrottledAuthenticationForm, redirect_authenticated_user=True
        ),
        name="login",
    ),
    path("salir/", views.logout_view, name="logout"),
    path("perfil/", views.perfil, name="perfil"),
    path("invitacion/<str:token>/", views.accept_invitation, name="accept_invitation"),
    path("c/<slug:client_slug>/", views.client_home, name="client_home"),
    path("c/<slug:client_slug>/configuracion/", include("apps.catalogs.urls")),
    path("c/<slug:client_slug>/matriz/", include("apps.matriz.urls")),
    path("c/<slug:client_slug>/ruta/", include("apps.ruta.urls")),
    path("c/<slug:client_slug>/bitacora/", include("apps.bitacora.urls")),
    path("c/<slug:client_slug>/formularios/", include("apps.formularios.urls")),
    path("c/<slug:client_slug>/aprendizaje/", include("apps.aprendizaje.urls")),
    path("c/<slug:client_slug>/dashboard/", include("apps.dashboard.urls")),
    path("c/<slug:client_slug>/guia/", include("apps.guia.urls")),
    path("c/<slug:client_slug>/asistente/", include("apps.asistente.urls")),
    path("health/", views.health, name="health"),
]
