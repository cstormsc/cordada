from django.urls import path

from . import views

app_name = "asistente"

urlpatterns = [
    path("", views.index, name="index"),
    path("preguntar/", views.preguntar, name="preguntar"),
    path("nueva/", views.nueva, name="nueva"),
    path("consultas/<int:pk>/valorar/", views.valorar, name="valorar"),
    path("historial/", views.historial, name="historial"),
]
