from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.tenancy import TenantScopedModel


class Consulta(TenantScopedModel):
    """One question to the assistant and its answer: the log to check quality and usage."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    # Questions of one chat share it; follow-ups get the earlier turns as context.
    conversacion = models.UUIDField(_("conversación"), null=True, blank=True, db_index=True)
    pregunta = models.TextField(_("pregunta"))
    respuesta = models.TextField(_("respuesta"), blank=True)
    # [{"n": 1, "titulo": ..., "url": ...}] in the order the answer cites them
    fuentes = models.JSONField(_("fuentes"), default=list, blank=True)
    modelo = models.CharField(_("modelo"), max_length=100, blank=True)
    segundos = models.FloatField(_("segundos"), null=True, blank=True)
    error = models.TextField(_("error"), blank=True)
    util = models.BooleanField(_("¿fue útil?"), null=True, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta(TenantScopedModel.Meta):
        verbose_name = _("consulta al asistente")
        verbose_name_plural = _("consultas al asistente")
        ordering = ["-fecha", "-pk"]

    def __str__(self):
        return self.pregunta[:80]
