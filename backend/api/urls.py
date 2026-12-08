from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from . import amigos, ejercicios, gasto_real, logros, notificaciones, plan, rutinas, views

urlpatterns = [
    # ───────────────────────── AUTH ─────────────────────────
    path('auth/google/',                views.google_login,         name='auth-google'),
    path('auth/apple/',                 views.apple_login,          name='auth-apple'),

    # JWT
    path('auth/token/refresh/',         TokenRefreshView.as_view(), name='token-refresh'),
    path('auth/logout/',                views.logout,               name='auth-logout'),

    # Perfil
    path('auth/perfil/',                views.mi_perfil,            name='perfil'),
    path('auth/perfil/update/',         views.actualizar_perfil,    name='perfil-update'),
    path('auth/perfil/metas/',          views.actualizar_metas,     name='perfil-metas'),
    path('auth/perfil/preferencias/',   views.actualizar_preferencias, name='perfil-preferencias'),
    path('auth/perfil/objetivo/',       views.actualizar_objetivo,  name='perfil-objetivo'),
    path('metas/gasto-real/',           gasto_real.estado,          name='gasto-real'),

    # ────────────────────── ONBOARDING ──────────────────────
    path('onboarding/',                 views.completar_onboarding, name='onboarding'),
    path('onboarding/plan/',            views.generar_plan_groq,    name='onboarding-plan'),

    # ───────────────────────── HOME ─────────────────────────
    path('resumen/',                    views.resumen_hoy,          name='resumen-hoy'),

    # ───────────────────────── FOOD ─────────────────────────
    path('comidas/',                    views.comidas,              name='comidas'),
    path('comidas/<int:pk>/',           views.comida_detalle,       name='comida-detalle'),
    path('analizar-foto/',              views.analizar_foto,        name='analizar-foto'),

    # ─────────────────────── ALACENA ────────────────────────
    path('alacena/',                    views.alacena,              name='alacena'),
    path('alacena/<int:pk>/',           views.alacena_detalle,      name='alacena-detalle'),
    path('alacena/<int:pk>/usar/',      views.alacena_usar,         name='alacena-usar'),
    path('analizar-etiqueta/',          views.analizar_etiqueta,    name='analizar-etiqueta'),

    # ───────────────────────── GYM ──────────────────────────
    path('sesiones/',                   views.sesiones_semana,      name='sesiones-semana'),
    path('sesiones/hoy/',               views.sesion_de_hoy,        name='sesion-de-hoy'),
    path('sesiones/fecha/<str:fecha>/', views.sesion_por_fecha,     name='sesion-por-fecha'),
    path('sesiones/registrar/',         views.registrar_sesion,     name='registrar-sesion'),
    path('ejercicios/log/',             views.log_ejercicio,        name='log-ejercicio'),
    path('rutinas-dia/',                rutinas.rutinas_dia,          name='rutinas-dia'),   # app vieja
    path('rutinas/',                    rutinas.rutinas,              name='rutinas'),
    path('rutinas/semana/',             rutinas.semana,               name='rutinas-semana'),
    path('rutinas/generar/',            rutinas.generar,              name='rutinas-generar'),
    path('ejercicios/',                 ejercicios.ejercicios,        name='ejercicios'),
    path('ejercicios/<int:pk>/',        ejercicios.ejercicio_detalle, name='ejercicio-detalle'),
    path('ejercicios/catalogo/',        ejercicios.catalogo_view,     name='ejercicios-catalogo'),
    path('ejercicios/tecnica/',         ejercicios.tecnica_view,      name='ejercicios-tecnica'),
    path('ejercicios/musculos/',        ejercicios.detectar_musculos, name='ejercicios-musculos'),
    path('rutinas/<int:pk>/',           rutinas.rutina_detalle,       name='rutina-detalle'),
    path('logros/',                     logros.logros,                name='logros'),
    path('logros/vistos/',              logros.logros_vistos,         name='logros-vistos'),
    path('plan/',                       plan.plan,                    name='plan-dia'),
    path('plan/cambiar/',               plan.cambiar,                 name='plan-cambiar'),
    path('plan/deshacer/',              plan.deshacer,                name='plan-deshacer'),
    path('plan/registrar/',             plan.registrar,               name='plan-registrar'),
    path('plan/foto/',                  plan.foto,                    name='plan-foto'),
    path('ejercicios-personalizados/',  views.ejercicios_personalizados, name='ejercicios-personalizados'),

    # ─────────────────────── PROGRESS ───────────────────────
    path('progreso/',                   views.progreso_semanal,     name='progreso-semanal'),
    path('progreso-completo/',          views.progreso_completo,    name='progreso-completo'),
    path('peso/',                       views.registrar_peso,       name='registrar-peso'),
    path('ejercicios/historial/', views.historial_ejercicios, name='ejercicios-historial'),

    # ───────────────────────── BRUCE ────────────────────────
    path('bruce/frase/',                views.bruce_frase,          name='bruce-frase'),

    # ───────────────────────── CHAT ─────────────────────────
    path('chat/',                       views.sesiones_chat,        name='chat-sesiones'),
    path('chat/<int:pk>/',              views.sesion_chat_detalle,  name='chat-detalle'),
    path('chat/<int:pk>/mensaje/',      views.bruce_chat,           name='chat-mensaje'),
    path('chat/mensajes/<int:pk>/valorar/', views.valorar_mensaje,  name='chat-valorar'),
    path('chat/mensajes/<int:pk>/deshacer-entreno/', views.deshacer_entreno, name='chat-deshacer-entreno'),
    path('chat/<int:pk>/detener/',      views.detener_chat,         name='chat-detener'),
    path('bruce/memorias/',             views.memorias_bruce,       name='bruce-memorias'),
    path('bruce/memorias/<int:pk>/',    views.memoria_bruce_detalle, name='bruce-memoria'),

    # ───────────────────────── AGUA ─────────────────────────
    path('agua/',                          views.agua,               name='agua'),
    path('agua/<int:pk>/',                 views.agua_detalle,       name='agua-detalle'),

    # ─────────────────── PUSH NOTIFICATIONS ─────────────────
    path('push/subscribe/',             notificaciones.suscribir,     name='push-subscribe'),
    path('push/unsubscribe/',           notificaciones.desuscribir,   name='push-unsubscribe'),
    path('push/estado/',                notificaciones.estado,        name='push-estado'),
    path('push/cron/',                  notificaciones.cron,          name='push-cron'),
    path('notificaciones/ajustes/',     notificaciones.ajustes,       name='notificaciones-ajustes'),
    path('notificaciones/prueba/',      notificaciones.prueba,        name='notificaciones-prueba'),

    # ───────────────────────── AMIGOS ───────────────────────
    path('amigos/',                     amigos.resumen,             name='amigos'),
    path('amigos/pendientes/',          amigos.pendientes,          name='amigos-pendientes'),
    path('amigos/agregar/',             amigos.agregar,             name='amigos-agregar'),
    path('amigos/codigo/',              amigos.nuevo_codigo,        name='amigos-codigo'),
    path('amigos/compartir/',           amigos.compartir,           name='amigos-compartir'),
    path('amigos/bloqueos/<int:pk>/',   amigos.desbloquear,         name='amigos-desbloquear'),
    path('amigos/<int:pk>/',            amigos.detalle,             name='amigos-detalle'),
    path('amigos/<int:pk>/aceptar/',    amigos.aceptar,             name='amigos-aceptar'),
    path('amigos/<int:pk>/bloquear/',   amigos.bloquear,            name='amigos-bloquear'),
    path('amigos/<int:pk>/choque/',     amigos.choque,              name='amigos-choque'),

    # ─────────────────── HEALTH CHECK ────────────────────────
    path('health/',                     views.health,               name='health'),
]