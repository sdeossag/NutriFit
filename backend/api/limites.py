"""Límites diarios por persona (IA, códigos de amigos…), guardados en la base
de datos para que valgan igual en todos los procesos del servidor."""
from django.db import IntegrityError
from django.db.models import F
from django.utils import timezone

from .models import UsoIA


def contar_uso(user, tipo, limite):
    """Suma un uso de hoy; False si ya se llegó al límite (no suma)."""
    hoy = timezone.localdate()
    try:
        UsoIA.objects.get_or_create(usuario=user, tipo=tipo, fecha=hoy)
    except IntegrityError:
        pass   # otra petición lo creó a la vez
    # Un solo UPDATE condicionado: dos peticiones simultáneas no se saltan el límite
    return UsoIA.objects.filter(usuario=user, tipo=tipo, fecha=hoy, cantidad__lt=limite).update(cantidad=F('cantidad') + 1) == 1
