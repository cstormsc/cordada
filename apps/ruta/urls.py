from django.urls import path

from . import views

app_name = "ruta"

urlpatterns = [
    path("", views.index, name="index"),
    path("tablero/", views.tablero, name="tablero"),
    path("linea/", views.linea_tiempo, name="linea"),
    path("nueva/", views.crear, name="crear"),
    path("<int:numero>/mover/", views.mover, name="mover"),
    path("exportar/", views.exportar, name="exportar"),
    path("informe/", views.informe, name="informe"),
    path("informe/pdf/", views.informe_pdf, name="informe_pdf"),
    path("<int:numero>/", views.detalle, name="detalle"),
    path("<int:numero>/editar/", views.editar, name="editar"),
    path("<int:numero>/evidencias/", views.adjuntar, name="adjuntar"),
    path("<int:numero>/evidencias/<int:pk>/", views.descargar, name="descargar"),
]
