from datetime import date, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from . import estadisticas
from .models import AlimentoAlacena, Comida, EjercicioLog, PesoCorporal, PlanDia, Rutina, RutinaDia, SesionGym

User = get_user_model()

# Martes: el lunes anterior es día de rutina y el domingo, de descanso
HOY = date(2026, 9, 22)


def en(fecha):
    """Fija el "hoy" del servidor para que las rachas no dependan del calendario."""
    return mock.patch('django.utils.timezone.localdate', return_value=fecha)


class Base(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana', 'ana@test.com', 'x', first_name='Ana')
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def sesion(self, fecha, completada=True):
        return SesionGym.objects.create(usuario=self.user, fecha=fecha, rutina='A', completada=completada)

    def semana_de_prueba(self):
        """Lunes a sábado con rutina (natación martes, jueves y sábado), domingo libre."""
        from .rutinas import RUTINAS_POR_DEFECTO, SEMANA_POR_DEFECTO
        ids = {}
        for r in RUTINAS_POR_DEFECTO:
            ids[r['clave']] = self.api.post('/api/rutinas/', {k: r[k] for k in ('nombre', 'emoji', 'color', 'ejercicios')}, format='json').data['id']
        semana = {str(d): [ids[c]] if c else [] for d, c in enumerate(SEMANA_POR_DEFECTO)}
        return self.api.put('/api/rutinas/semana/', {'semana': semana}, format='json').data['semana']


class GuardarSesionTests(Base):
    def test_guardar_con_ejercicios_marca_completada(self):
        r = self.api.post('/api/sesiones/registrar/', {
            'fecha': '2026-09-22', 'rutina': 'B',
            'ejercicios': [{'nombre': 'Press banca', 'series': 4, 'reps': '8', 'peso_kg': 60}],
        }, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        s = SesionGym.objects.get(usuario=self.user)
        self.assertTrue(s.completada)
        self.assertEqual(s.ejercicios.get().peso_kg, 60)

    def test_series_una_a_una_dan_el_resumen(self):
        r = self.api.post('/api/sesiones/registrar/', {
            'fecha': '2026-09-22',
            'ejercicios': [{'nombre': 'Chest press', 'series': 3, 'reps': '10', 'peso_kg': 40, 'series_detalle': [
                {'reps': 12, 'peso_kg': 45}, {'reps': '10', 'peso_kg': '52,5'}, {'reps': 8, 'peso_kg': 52.5},
                {'reps': '', 'peso_kg': None},                       # vacía: se descarta
            ]}],
        }, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        log = EjercicioLog.objects.get()
        self.assertEqual((log.series, log.reps, log.peso_kg), (3, '12-10-8', 52.5))
        self.assertEqual(log.series_detalle[1], {'reps': 10, 'peso_kg': 52.5})
        self.assertEqual(r.data['ejercicios'][0]['series_detalle'][0], {'reps': 12, 'peso_kg': 45})

    def test_series_iguales_resumen_simple_y_errores_400(self):
        self.api.post('/api/sesiones/registrar/', {'fecha': '2026-09-22', 'ejercicios': [{'nombre': 'Remo', 'series_detalle': [
            {'reps': 10, 'peso_kg': 30}, {'reps': 10, 'peso_kg': 30}]}]}, format='json')
        self.assertEqual(EjercicioLog.objects.get().reps, '10')
        for malo in ([{'reps': -1}], [{'peso_kg': 'mucho'}], ['x'], [{'reps': 1}] * 21):
            r = self.api.post('/api/sesiones/registrar/', {'fecha': '2026-09-22', 'ejercicios': [{'nombre': 'A', 'series_detalle': malo}]}, format='json')
            self.assertEqual(r.status_code, 400, malo)

    def test_volver_a_guardar_reemplaza_lo_desmarcado(self):
        url = '/api/sesiones/registrar/'
        self.api.post(url, {'fecha': '2026-09-22', 'ejercicios': [{'nombre': 'A'}, {'nombre': 'B'}]}, format='json')
        self.api.post(url, {'fecha': '2026-09-22', 'ejercicios': [{'nombre': 'A'}]}, format='json')
        self.assertEqual(list(EjercicioLog.objects.values_list('nombre', flat=True)), ['A'])
        self.api.post(url, {'fecha': '2026-09-22', 'ejercicios': []}, format='json')
        self.assertFalse(SesionGym.objects.get().completada)

    def test_una_sola_sesion_por_dia(self):
        for _ in range(3):
            self.api.post('/api/sesiones/registrar/', {'fecha': '2026-09-22', 'ejercicios': [{'nombre': 'A'}]}, format='json')
        self.assertEqual(SesionGym.objects.count(), 1)

    def test_datos_invalidos_dan_400_no_500(self):
        casos = [
            {'fecha': 'ayer'},
            {'fecha': '2026-09-22', 'ejercicios': 'nada'},
            {'fecha': '2026-09-22', 'ejercicios': [{'series': 3}]},
            {'fecha': '2026-09-22', 'ejercicios': [{'nombre': 'A', 'peso_kg': 'mucho'}]},
            {'fecha': '2026-09-22', 'ejercicios': [{'nombre': 'A', 'series': -2}]},
        ]
        for datos in casos:
            r = self.api.post('/api/sesiones/registrar/', datos, format='json')
            self.assertEqual(r.status_code, 400, datos)
        self.assertEqual(SesionGym.objects.count(), 0)

    def test_log_ejercicio_sin_series_no_falla_y_completa(self):
        r = self.api.post('/api/ejercicios/log/', {'fecha': '2026-09-22', 'nombre': 'Remo', 'notas': 'lento'}, format='json')
        self.assertIn(r.status_code, (200, 201), r.data)
        log = EjercicioLog.objects.get()
        self.assertEqual((log.series, log.notas), (3, 'lento'))
        self.assertTrue(log.sesion.completada)


class RachaTests(Base):
    def test_hoy_sin_registrar_no_rompe_la_racha(self):
        self.sesion(HOY - timedelta(days=1))  # lunes
        self.assertEqual(estadisticas.racha_gym(self.user, HOY), 1)

    def test_domingo_de_descanso_no_rompe_la_racha(self):
        for dias in (1, 3, 4):  # lunes, sábado y viernes; el domingo se descansa
            self.sesion(HOY - timedelta(days=dias))
        self.assertEqual(estadisticas.racha_gym(self.user, HOY), 3)

    def test_dia_de_rutina_sin_ir_rompe_la_racha(self):
        self.sesion(HOY - timedelta(days=1))
        self.sesion(HOY - timedelta(days=4))  # falta el sábado
        self.assertEqual(estadisticas.racha_gym(self.user, HOY), 1)

    def test_descanso_personalizado(self):
        # Semana propia: entrena miércoles a sábado; lunes y domingo libres
        r = Rutina.objects.create(usuario=self.user, nombre='Full', ejercicios=[{'nombre': 'x'}])
        for d in (2, 3, 4, 5):
            RutinaDia.objects.create(usuario=self.user, dia_semana=d, rutina=r)
        self.user.semana_creada = True
        self.user.save()
        self.sesion(HOY - timedelta(days=3))  # sábado
        self.assertEqual(estadisticas.racha_gym(self.user, HOY), 1)

    def test_sesion_sin_completar_no_cuenta(self):
        self.sesion(HOY - timedelta(days=1), completada=False)
        self.assertEqual(estadisticas.racha_gym(self.user, HOY), 0)

    def test_racha_de_comida(self):
        for dias in (0, 1, 2):
            Comida.objects.create(usuario=self.user, nombre='x', fecha=HOY - timedelta(days=dias))
        Comida.objects.create(usuario=self.user, nombre='y', fecha=HOY)
        self.assertEqual(estadisticas.racha_comida(self.user, HOY), 3)


class ValidacionTests(Base):
    def test_peso_fuera_de_rango_o_fecha_invalida(self):
        self.assertEqual(self.api.post('/api/peso/', {'peso_kg': 5}, format='json').status_code, 400)
        self.assertEqual(self.api.post('/api/peso/', {'peso_kg': 70, 'fecha': 'hoy'}, format='json').status_code, 400)
        r = self.api.post('/api/peso/', {'peso_kg': 70.5, 'fecha': '2026-09-22'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        r = self.api.post('/api/peso/', {'peso_kg': 70.1, 'fecha': '2026-09-22'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(PesoCorporal.objects.get().peso_kg, 70.1)

    def test_comida_negativa(self):
        r = self.api.post('/api/comidas/', {'nombre': 'x', 'calorias': -100}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_comidas_con_fecha_invalida(self):
        self.assertEqual(self.api.get('/api/comidas/?fecha=mañana').status_code, 400)

    def test_rutina_dia_invalida(self):
        for datos in ({'dia_semana': 9}, {'dia_semana': 1, 'ejercicios': 'x'}, {'dia_semana': 1, 'ejercicios': [{}]}):
            self.assertEqual(self.api.put('/api/rutinas-dia/', datos, format='json').status_code, 400, datos)

    def test_agua_invalida(self):
        self.assertEqual(self.api.post('/api/agua/', {'cantidad_ml': 'dos'}, format='json').status_code, 400)
        self.assertEqual(self.api.post('/api/agua/', {'cantidad_ml': 250, 'fecha': 'x'}, format='json').status_code, 400)


class MetasTests(Base):
    def test_metas_usan_el_peso_mas_reciente(self):
        u = self.user
        u.sexo, u.estatura_cm, u.peso_inicial_kg = 'M', 175, 90
        u.fecha_nacimiento, u.nivel_actividad = date(1995, 1, 1), 'moderado'
        u.objetivo, u.velocidad_objetivo = 'mantener', 'moderado'
        u.save()
        PesoCorporal.objects.create(usuario=u, peso_kg=80, fecha=date(2026, 9, 1))
        u.calcular_metas()
        self.assertEqual(u.meta_proteina, 160)  # 2 g/kg con 80 kg, no con 90

    def perfil(self, sexo, nacimiento, cm, kg, actividad, objetivo, velocidad='moderado', meta_kg=None):
        u = self.user
        u.sexo, u.fecha_nacimiento, u.estatura_cm, u.peso_inicial_kg = sexo, nacimiento, cm, kg
        u.nivel_actividad, u.objetivo, u.velocidad_objetivo, u.peso_objetivo_kg = actividad, objetivo, velocidad, meta_kg
        u.save()
        with en(HOY):
            u.calcular_metas()
            return u, u.calculo_metas()

    def assertMacrosCuadran(self, u):
        por_macros = 4 * u.meta_proteina + 4 * u.meta_carbos + 9 * u.meta_grasas
        self.assertAlmostEqual(por_macros, u.meta_calorias, delta=8)

    def test_nunca_baja_del_minimo_seguro(self):
        # Antes: 1.449 − 750 = 699 kcal
        u, calculo = self.perfil('F', date(1996, 1, 1), 155, 55, 'sedentario', 'perder', 'agresivo')
        self.assertEqual(u.meta_calorias, 1210)          # su gasto en reposo (1.208), redondeado
        self.assertTrue(calculo['limitada'])
        self.assertMacrosCuadran(u)

    def test_deficit_segun_el_peso_de_la_persona(self):
        chica, _ = self.perfil('F', date(1996, 1, 1), 165, 60, 'moderado', 'perder')
        deficit_chica = chica.calculo_metas()['gasto'] - chica.meta_calorias
        grande, _ = self.perfil('M', date(1996, 1, 1), 180, 100, 'moderado', 'perder')
        deficit_grande = grande.calculo_metas()['gasto'] - grande.meta_calorias
        self.assertAlmostEqual(deficit_chica, 330, delta=10)    # 0,5 % de 60 kg por semana
        self.assertAlmostEqual(deficit_grande, 550, delta=10)   # 0,5 % de 100 kg por semana

    def test_sobrepeso_proteina_realista_y_macros_que_cuadran(self):
        # Antes: 240 g de proteína (67 % de las calorías) y macros que sumaban 1.517 de 1.427
        u, calculo = self.perfil('F', date(1981, 1, 1), 160, 120, 'sedentario', 'perder', 'agresivo')
        self.assertEqual(u.meta_calorias, 1810)          # no baja de su gasto en reposo (1.814)
        self.assertEqual(u.meta_proteina, 138)           # 2 g/kg de 69 kg (IMC 27), no de 120
        self.assertMacrosCuadran(u)

    def test_ganar_es_un_porcentaje_del_gasto(self):
        u, calculo = self.perfil('M', date(2000, 1, 1), 175, 70, 'activo', 'ganar')
        self.assertEqual(u.meta_calorias, round(calculo['gasto'] * 1.10 / 10) * 10)
        self.assertFalse(calculo['limitada'])
        self.assertMacrosCuadran(u)

    def test_bajar_2_kg_reajusta_las_metas_y_avisa(self):
        u, _ = self.perfil('M', date(1995, 1, 1), 175, 90, 'moderado', 'perder')
        antes = u.meta_calorias
        with en(HOY):
            poco = self.api.post('/api/peso/', {'peso_kg': 89}, format='json')
            self.assertIsNone(poco.data['metas_ajustadas'])          # 1 kg: todavía no
            r = self.api.post('/api/peso/', {'peso_kg': 87.5}, format='json')
        ajuste = r.data['metas_ajustadas']
        self.assertEqual((ajuste['antes'], ajuste['cambio_kg']), (antes, -2.5))
        self.assertLess(ajuste['despues'], antes)
        u.refresh_from_db()
        self.assertEqual((u.meta_calorias, u.peso_metas_kg), (ajuste['despues'], 87.5))

    def test_metas_editadas_a_mano_no_se_tocan_al_pesarse(self):
        u, _ = self.perfil('M', date(1995, 1, 1), 175, 90, 'moderado', 'perder')
        self.api.patch('/api/auth/perfil/metas/', {'meta_calorias': 2300}, format='json')
        with en(HOY):
            r = self.api.post('/api/peso/', {'peso_kg': 85}, format='json')
        self.assertIsNone(r.data['metas_ajustadas'])
        u.refresh_from_db()
        self.assertEqual(u.meta_calorias, 2300)

    def test_meta_de_agua_segun_el_peso(self):
        u, _ = self.perfil('M', date(1995, 1, 1), 175, 77, 'moderado', 'mantener')
        self.assertEqual(u.meta_agua_ml(), 2750)                 # 35 ml × 77 kg
        u, _ = self.perfil('F', date(1995, 1, 1), 160, 55, 'activo', 'mantener')
        self.assertEqual(u.meta_agua_ml(), 2500)                 # 1.925 + 500 por entrenar
        with en(HOY):
            self.assertEqual(self.api.get('/api/resumen/').data['meta_agua_ml'], 2500)

    def test_metas_a_mano_con_limites_en_el_servidor(self):
        r = self.api.patch('/api/auth/perfil/metas/', {'meta_calorias': 400}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_peso_actual_desde_ajustes_queda_en_el_historial_y_recalcula(self):
        u, _ = self.perfil('M', date(1995, 1, 1), 175, 90, 'moderado', 'mantener')
        PesoCorporal.objects.create(usuario=u, peso_kg=90, fecha=date(2026, 9, 1))
        with en(HOY):
            r = self.api.patch('/api/auth/perfil/objetivo/', {'peso_actual': 80}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['peso_actual'], 80)
        self.assertEqual(r.data['meta_proteina'], 160)
        self.assertTrue(PesoCorporal.objects.filter(usuario=u, fecha=HOY, peso_kg=80).exists())


class ProgresoTests(Base):
    def test_logros_y_score_con_sesiones_reales(self):
        with en(HOY):
            for dias in range(1, 7):  # lunes a miércoles pasados... toda la semana menos el domingo
                if (HOY - timedelta(days=dias)).weekday() != 6:
                    self.sesion(HOY - timedelta(days=dias))
            SesionGym.objects.create(usuario=self.user, fecha=HOY - timedelta(days=20), rutina='R')  # sin completar
            r = self.api.get('/api/progreso-completo/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['desglose_score']['dias_planeados'], 6)
        self.assertEqual(r.data['racha_gym'], 5)
        self.assertNotIn('10_sesiones', [l['id'] for l in r.data['logros']])
        self.assertIn('primera_sesion', [l['id'] for l in r.data['logros']])

    def test_el_score_arranca_de_cero_cada_lunes(self):
        domingo, lunes = date(2026, 9, 27), date(2026, 9, 28)
        for i in range(6):                       # martes a domingo de la semana pasada
            dia = domingo - timedelta(days=i)
            self.sesion(dia)
            Comida.objects.create(usuario=self.user, nombre='x', calorias=self.user.meta_calorias or 1900, fecha=dia)
        with en(domingo):
            r = self.api.get('/api/progreso-completo/')
        self.assertGreater(r.data['score_semanal'], 60)
        self.assertEqual(r.data['semana_actual'][0]['fecha'], '2026-09-21')

        with en(lunes):
            r = self.api.get('/api/progreso-completo/')
        semana = r.data['semana_actual']
        self.assertEqual(r.data['score_semanal'], 0)
        self.assertEqual((semana[0]['fecha'], semana[-1]['fecha']), ('2026-09-28', '2026-10-04'))
        self.assertEqual([d.get('futuro', False) for d in semana], [False] + [True] * 6)
        self.assertEqual(r.data['semana_anterior'][0]['fecha'], '2026-09-21')   # de lunes a lunes
        self.assertEqual(r.data['desglose_score']['dias_transcurridos'], 1)

    def test_sesiones_desde_el_lunes_de_la_semana_pasada(self):
        lunes = date(2026, 9, 28)
        for dias in (7, 8):                       # lunes y domingo anteriores
            self.sesion(lunes - timedelta(days=dias))
        with en(lunes):
            fechas = {s['fecha'] for s in self.api.get('/api/sesiones/').data}
        self.assertEqual(fechas, {'2026-09-21'})

    def test_progreso_no_hace_una_consulta_por_dia(self):
        for dias in range(30):
            Comida.objects.create(usuario=self.user, nombre='x', calorias=500, fecha=HOY - timedelta(days=dias))
        with en(HOY), CaptureQueriesContext(connection) as q:
            r = self.api.get('/api/progreso-completo/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['dias'][-1]['calorias'], 500)
        self.assertLess(len(q), 15)


class RutinasTests(Base):
    def test_cuenta_nueva_empieza_con_la_semana_vacia(self):
        r = self.api.get('/api/rutinas/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['rutinas'], [])
        self.assertEqual(set(map(tuple, r.data['semana'].values())), {()})
        self.user.refresh_from_db()
        self.assertTrue(self.user.semana_creada)

    def test_mover_una_rutina_completa_de_martes_a_jueves(self):
        brazo = self.api.post('/api/rutinas/', {'nombre': 'Brazo', 'color': '#f472b6', 'ejercicios': [{'nombre': 'Curl'}]}, format='json').data
        self.api.put('/api/rutinas/semana/', {'semana': {'1': [brazo['id']]}}, format='json')
        r = self.api.put('/api/rutinas/semana/', {'semana': {'1': [], '3': [brazo['id']]}}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['semana']['1'], [])
        self.assertEqual(r.data['semana']['3'], [brazo['id']])
        self.assertEqual(RutinaDia.objects.get(usuario=self.user, dia_semana=3).rutina.ejercicios[0]['nombre'], 'Curl')

    def test_cambiar_color_y_validaciones(self):
        rid = self.api.post('/api/rutinas/', {'nombre': 'Pierna', 'ejercicios': []}, format='json').data['id']
        r = self.api.patch(f'/api/rutinas/{rid}/', {'color': '#F472B6'}, format='json')
        self.assertEqual(r.data['color'], '#f472b6')
        self.assertEqual(self.api.patch(f'/api/rutinas/{rid}/', {'color': 'rosa'}, format='json').status_code, 400)
        self.assertEqual(self.api.patch(f'/api/rutinas/{rid}/', {'nombre': '  '}, format='json').status_code, 400)
        self.assertEqual(self.api.post('/api/rutinas/', {'nombre': 'X', 'ejercicios': [{'series': 2}]}, format='json').status_code, 400)

    def test_no_se_puede_usar_la_rutina_de_otra_persona(self):
        otro = User.objects.create_user('beto', 'b@test.com', 'x')
        ajena = Rutina.objects.create(usuario=otro, nombre='Ajena')
        self.assertEqual(self.api.put('/api/rutinas/semana/', {'semana': {'0': [ajena.id]}}, format='json').status_code, 400)
        self.assertEqual(self.api.patch(f'/api/rutinas/{ajena.id}/', {'nombre': 'Mía'}, format='json').status_code, 404)

    def test_borrar_rutina_deja_los_dias_de_descanso(self):
        semana = self.semana_de_prueba()
        natacion = semana['1'][0]
        r = self.api.delete(f'/api/rutinas/{natacion}/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['semana']['1'], [])
        self.assertIn(1, estadisticas.dias_descanso(self.user))

    def test_sesion_recuerda_su_rutina_aunque_se_mueva(self):
        semana = self.semana_de_prueba()
        pecho = semana['0'][0]
        self.api.post('/api/sesiones/registrar/', {'fecha': '2026-09-21', 'rutina_ref': pecho,
                                                   'ejercicios': [{'nombre': 'Pec fly'}]}, format='json')
        self.api.put('/api/rutinas/semana/', {'semana': {'0': []}}, format='json')
        self.assertEqual(SesionGym.objects.get().rutina_ref_id, pecho)

    def test_resumen_sabe_si_hoy_es_descanso_segun_el_plan(self):
        with en(HOY):  # martes
            self.semana_de_prueba()
            self.assertFalse(self.api.get('/api/resumen/').data['es_dia_descanso'])
            self.api.put('/api/rutinas/semana/', {'semana': {'1': None}}, format='json')
            self.assertTrue(self.api.get('/api/resumen/').data['es_dia_descanso'])


class UidEjercicioTests(Base):
    """Cada ejercicio de una rutina tiene un uid estable: los registros se unen por él."""

    def crear(self, ejercicios):
        return self.api.post('/api/rutinas/', {'nombre': 'Pecho', 'ejercicios': ejercicios}, format='json').data

    def test_se_asignan_y_se_conservan_al_editar(self):
        r = self.crear([{'nombre': 'Press'}, {'nombre': 'Aperturas'}, {'nombre': 'Fondos'}])
        uids = [e['uid'] for e in r['ejercicios']]
        self.assertEqual(len(set(uids)), 3)
        # Se borra el del medio y se reordena: los demás conservan su uid
        sin_medio = [r['ejercicios'][2], r['ejercicios'][0]]
        r2 = self.api.patch(f"/api/rutinas/{r['id']}/", {'ejercicios': sin_medio}, format='json').data
        self.assertEqual([e['uid'] for e in r2['ejercicios']], [uids[2], uids[0]])

    def test_uid_invalido_o_repetido_se_repone(self):
        r = self.crear([{'nombre': 'A', 'uid': 'abc123def456'}, {'nombre': 'B', 'uid': 'abc123def456'},
                        {'nombre': 'C', 'uid': '<script>'}])
        uids = [e['uid'] for e in r['ejercicios']]
        self.assertEqual(uids[0], 'abc123def456')
        self.assertEqual(len(set(uids)), 3)
        self.assertRegex(uids[2], r'^[a-z0-9]{12}$')

    def test_la_sesion_guarda_el_uid_del_ejercicio(self):
        r = self.crear([{'nombre': 'Press'}])
        uid = r['ejercicios'][0]['uid']
        self.api.post('/api/sesiones/registrar/', {'fecha': '2026-09-22', 'rutina_ref': r['id'], 'ejercicios': [
            {'uid': uid, 'nombre': 'Press', 'peso_kg': 40}, {'uid': 'NO VALIDO', 'nombre': 'Otro'}]}, format='json')
        self.assertEqual(dict(EjercicioLog.objects.values_list('nombre', 'ejercicio_uid')), {'Press': uid, 'Otro': ''})

    def test_migracion_enlaza_registros_viejos_por_nombre(self):
        import importlib
        from django.apps import apps
        mig = importlib.import_module('api.migrations.0025_uid_ejercicios')
        rutina = Rutina.objects.create(usuario=self.user, nombre='Pecho', ejercicios=[{'nombre': 'Press'}])
        Rutina.objects.filter(pk=rutina.pk).update(ejercicios=[{'nombre': 'Press'}])   # como antes: sin uid
        sesion = SesionGym.objects.create(usuario=self.user, fecha=HOY, rutina='A', rutina_ref=rutina)
        EjercicioLog.objects.create(sesion=sesion, nombre='press', reps='10')
        mig.asignar_uids(apps, None)
        uid = Rutina.objects.get().ejercicios[0]['uid']
        self.assertEqual(EjercicioLog.objects.get().ejercicio_uid, uid)


class UltimosRegistrosTests(Base):
    """El Gym recibe solo lo necesario para "la última vez", no todo el historial."""

    def log(self, fecha, nombre, peso):
        sesion = SesionGym.objects.get_or_create(usuario=self.user, fecha=fecha, rutina='A')[0]
        EjercicioLog.objects.create(sesion=sesion, nombre=nombre, reps='10', peso_kg=peso)

    def test_ultimo_previo_mas_la_ventana_visible(self):
        from .rutinas import ultimos_registros
        desde = HOY - timedelta(days=7)                       # lunes de la semana pasada
        for dias, peso in ((60, 20), (30, 25), (20, 30)):     # antes de la ventana: solo cuenta el último
            self.log(HOY - timedelta(days=dias), 'Press banca', peso)
        self.log(HOY - timedelta(days=3), 'press banca', 35)  # mismo ejercicio aunque cambie la mayúscula
        self.log(HOY, 'Press banca', 40)
        self.log(HOY - timedelta(days=40), 'Remo', 50)
        with CaptureQueriesContext(connection) as consultas:
            datos = ultimos_registros(self.user, desde)
        self.assertEqual(len(consultas), 2)
        self.assertEqual([r['peso_kg'] for r in datos['press banca']], [30, 35, 40])
        self.assertEqual([r['peso_kg'] for r in datos['remo']], [50])

    def test_get_rutinas_trae_los_ultimos(self):
        self.log(HOY - timedelta(days=1), 'Remo', 50)
        with en(HOY):
            r = self.api.get('/api/rutinas/')
        self.assertEqual(r.data['ultimos']['remo'][0]['peso_kg'], 50)

    def test_contexto_de_bruce_con_consultas_fijas(self):
        from .views import _contexto_entrenos
        for i in range(4):
            sesion = self.sesion(HOY - timedelta(days=i * 2))
            for n in range(8):
                EjercicioLog.objects.create(sesion=sesion, nombre=f'Ej {n}', reps='10', peso_kg=20 + i)
        with CaptureQueriesContext(connection) as consultas:
            texto = _contexto_entrenos(self.user, HOY)
        self.assertLessEqual(len(consultas), 4)                 # antes: una más por cada ejercicio (~32)
        self.assertIn('Ej 0 3x10 20 kg (antes 3x10 21 kg', texto)


class HistorialPlanTests(Base):
    """Cambiar la semana vale de hoy en adelante: el pasado queda como estaba."""

    def rutina(self, nombre, ejercicios=None):
        return self.api.post('/api/rutinas/', {'nombre': nombre, 'ejercicios': ejercicios or [{'nombre': 'Press'}]}, format='json').data

    def test_cambiar_el_plan_guarda_la_version_anterior(self):
        pecho, pierna = self.rutina('Pecho')['id'], self.rutina('Pierna')['id']
        with en(HOY - timedelta(days=10)):
            self.api.put('/api/rutinas/semana/', {'semana': {'0': [pecho]}}, format='json')
        with en(HOY):
            self.api.put('/api/rutinas/semana/', {'semana': {'0': [pierna]}}, format='json')
            self.api.put('/api/rutinas/semana/', {'semana': {'0': [pierna]}}, format='json')   # sin cambios: no escribe
            r = self.api.get('/api/rutinas/')
        planes = r.data['planes']
        # Vigente al inicio de la semana pasada (pecho) y la de hoy (pierna); la inicial ya no hace falta
        self.assertEqual([(p['desde'], p['semana']['0']) for p in planes],
                         [((HOY - timedelta(days=10)).isoformat(), [pecho]), (HOY.isoformat(), [pierna])])

    def test_la_primera_vez_guarda_la_semana_de_antes(self):
        from .models import CambioPlan
        pecho = self.rutina('Pecho')['id']
        with en(HOY):
            self.api.put('/api/rutinas/semana/', {'semana': {'2': [pecho]}}, format='json')
        filas = list(CambioPlan.objects.values_list('desde', 'semana'))
        self.assertEqual(filas[0][1]['2'], [])          # antes: descanso, para todo el pasado
        self.assertEqual(filas[1], (HOY, {**{str(d): [] for d in range(7)}, '2': [pecho]}))

    def test_borrar_rutina_queda_en_el_historial(self):
        pecho = self.rutina('Pecho')['id']
        with en(HOY - timedelta(days=3)):
            self.api.put('/api/rutinas/semana/', {'semana': {'0': [pecho]}}, format='json')
        with en(HOY):
            self.api.delete(f'/api/rutinas/{pecho}/')
            planes = self.api.get('/api/rutinas/').data['planes']
        self.assertEqual(planes[-2]['semana']['0'], [pecho])
        self.assertEqual(planes[-1]['semana']['0'], [])

    def test_sesion_pasada_conserva_la_rutina_de_ese_dia(self):
        r = self.rutina('Pecho', [{'nombre': 'Press'}, {'nombre': 'Fondos'}])
        ayer = (HOY - timedelta(days=1)).isoformat()
        with en(HOY):
            self.api.post('/api/sesiones/registrar/', {'fecha': ayer, 'rutina_ref': r['id'], 'ejercicios': [{'nombre': 'Press'}]}, format='json')
            # Se edita la rutina y se vuelve a guardar el día pasado: la copia no cambia
            self.api.patch(f"/api/rutinas/{r['id']}/", {'nombre': 'Pecho 2', 'ejercicios': [{'nombre': 'Aperturas'}]}, format='json')
            self.api.post('/api/sesiones/registrar/', {'fecha': ayer, 'rutina_ref': r['id'], 'ejercicios': [{'nombre': 'Press'}]}, format='json')
        foto = SesionGym.objects.get().rutina_snapshot
        self.assertEqual((foto['nombre'], [e['nombre'] for e in foto['ejercicios']]), ('Pecho', ['Press', 'Fondos']))

    def test_sesion_de_hoy_sigue_a_la_rutina(self):
        r = self.rutina('Pecho')
        with en(HOY):
            self.api.post('/api/sesiones/registrar/', {'fecha': HOY.isoformat(), 'rutina_ref': r['id'], 'ejercicios': [{'nombre': 'Press'}]}, format='json')
            self.api.patch(f"/api/rutinas/{r['id']}/", {'ejercicios': [{'nombre': 'Press'}, {'nombre': 'Fondos'}]}, format='json')
            self.api.post('/api/sesiones/registrar/', {'fecha': HOY.isoformat(), 'rutina_ref': r['id'], 'ejercicios': [{'nombre': 'Press'}]}, format='json')
        self.assertEqual(len(SesionGym.objects.get().rutina_snapshot['ejercicios']), 2)

    def test_get_rutinas_con_consultas_fijas(self):
        for i in range(5):
            self.rutina(f'R{i}')
        with en(HOY), CaptureQueriesContext(connection) as consultas:
            self.api.get('/api/rutinas/')
        self.assertLessEqual(len(consultas), 8)


class DobleEntrenoTests(Base):
    def test_dos_rutinas_el_mismo_dia_y_una_sesion_por_cada_una(self):
        semana = self.semana_de_prueba()
        pecho, natacion = semana['0'][0], semana['1'][0]
        r = self.api.put('/api/rutinas/semana/', {'semana': {'0': [natacion, pecho]}}, format='json')
        self.assertEqual(r.data['semana']['0'], [natacion, pecho])  # respeta el orden

        for rid, ex in ((natacion, 'Natación libre'), (pecho, 'Pec fly')):
            self.api.post('/api/sesiones/registrar/', {'fecha': '2026-09-21', 'rutina_ref': rid,
                                                       'ejercicios': [{'nombre': ex}]}, format='json')
        self.assertEqual(SesionGym.objects.filter(fecha='2026-09-21').count(), 2)
        dia = self.api.get('/api/sesiones/fecha/2026-09-21/').data
        self.assertTrue(dia['completada'])
        self.assertEqual({e['nombre'] for e in dia['ejercicios']}, {'Natación libre', 'Pec fly'})
        # El doble entreno cuenta como un día en la racha
        self.assertEqual(estadisticas.racha_gym(self.user, date(2026, 9, 22)), 1)

    def test_maximo_tres_por_dia(self):
        ids = [self.api.post('/api/rutinas/', {'nombre': f'R{i}', 'ejercicios': []}, format='json').data['id'] for i in range(4)]
        r = self.api.put('/api/rutinas/semana/', {'semana': {'2': ids}}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_semana_toda_de_descanso_no_se_vuelve_a_llenar(self):
        self.api.get('/api/rutinas/')
        self.api.put('/api/rutinas/semana/', {'semana': {str(d): [] for d in range(7)}}, format='json')
        self.assertEqual(set(map(tuple, self.api.get('/api/rutinas/').data['semana'].values())), {()})


class LogrosTests(Base):
    def logro(self, clave):
        with en(HOY):
            datos = self.api.get('/api/logros/').data
        return next(l for l in datos['logros'] if l['clave'] == clave), datos

    def test_sin_datos_todo_en_cero_y_con_meta_siguiente(self):
        l, datos = self.logro('sesiones')
        self.assertEqual((l['nivel'], l['valor'], l['siguiente']), (0, 0, 1))
        self.assertEqual(datos['nuevos'], 0)

    def test_primera_sesion_desbloquea_bronce_y_se_celebra_una_vez(self):
        self.sesion(HOY - timedelta(days=1))
        l, datos = self.logro('sesiones')
        self.assertEqual((l['nivel'], l['nivel_nombre'], l['siguiente']), (1, 'Bronce', 10))
        self.assertTrue(l['nuevo'])
        self.assertEqual(datos['logros'][0]['clave'], 'sesiones')  # lo nuevo va primero
        self.api.post('/api/logros/vistos/')
        self.assertFalse(self.logro('sesiones')[0]['nuevo'])

    def test_record_personal(self):
        for dias, peso in ((10, 40), (7, 40), (3, 45), (1, 50)):
            s = self.sesion(HOY - timedelta(days=dias))
            EjercicioLog.objects.create(sesion=s, nombre='Press banca', reps='8', peso_kg=peso)
        self.assertEqual(self.logro('records')[0]['valor'], 2)  # 45 y 50 superaron el máximo previo

    def test_el_nivel_ganado_no_se_pierde(self):
        self.user.meta_proteina = 100
        self.user.save()
        Comida.objects.create(usuario=self.user, nombre='pollo', proteina=120, fecha=HOY - timedelta(days=1))
        self.assertEqual(self.logro('proteina')[0]['nivel'], 1)
        self.user.meta_proteina = 300  # sube la meta: ese día ya no cuenta
        self.user.save()
        l = self.logro('proteina')[0]
        self.assertEqual((l['valor'], l['nivel']), (0, 1))

    def test_mejor_racha_de_gym_con_descanso(self):
        for dias in (1, 3, 4, 5):  # lun, sáb, vie, jue — el domingo es descanso
            self.sesion(HOY - timedelta(days=dias))
        self.assertEqual(self.logro('racha_gym')[0]['valor'], 4)

    def test_singular_cuando_la_meta_es_uno(self):
        l = self.logro('records')[0]
        self.assertEqual((l['descripcion'], l['unidad']), ('1 récord personal', 'récord'))


class PlanDiaTests(Base):
    def setUp(self):
        super().setUp()
        u = self.user
        u.meta_calorias, u.meta_proteina, u.meta_carbos, u.meta_grasas = 2000, 150, 200, 60
        u.restricciones_dieta, u.alimentos_no_gustados = ['vegetariano'], ['Brócoli']
        u.save()

    def comida_ia(self, momento, nombre, ingredientes, cal=500, p=30, c=60, g=15):
        return {'momento': momento, 'nombre': nombre, 'ingredientes': [{'nombre': i, 'cantidad': '100 g'} for i in ingredientes],
                'preparacion': ['Cocinar'], 'minutos': 10, 'calorias': cal, 'proteina': p, 'carbos': c, 'grasas': g}

    def test_verificacion_de_restricciones(self):
        from .plan import violaciones
        perfil = {'restricciones': ['vegetariano', 'sin_lacteos', 'sin_gluten'], 'no_gustan': ['Brócoli']}
        self.assertTrue(violaciones(self.comida_ia('cena', 'Arroz con pollo', ['arroz']), perfil))
        self.assertTrue(violaciones(self.comida_ia('cena', 'Tortilla', ['huevos', 'queso campesino']), perfil))
        self.assertTrue(violaciones(self.comida_ia('cena', 'Bowl', ['brocoli al vapor']), perfil))
        self.assertTrue(violaciones(self.comida_ia('cena', 'Tostadas', ['pan integral']), perfil))
        self.assertEqual(violaciones(self.comida_ia('desayuno', 'Avena', ['leche de almendras', 'panela', 'fresas']), perfil), [])

    def test_genera_y_reintenta_si_se_cuela_algo_prohibido(self):
        respuestas = iter([
            {'comidas': [self.comida_ia('almuerzo', 'Pollo asado', ['pechuga de pollo']),
                         self.comida_ia('cena', 'Lentejas', ['lentejas', 'arroz'])], 'consejo': 'Dale.'},
            {'comidas': [self.comida_ia('almuerzo', 'Garbanzos guisados', ['garbanzos', 'papa'], cal=999)]},
            {'comidas': []},  # segunda pasada de ajuste: sin cambios
        ])
        with en(HOY), mock.patch('api.plan.momentos_restantes', return_value=['almuerzo', 'cena']), \
                mock.patch('api.plan._pedir_a_la_ia', side_effect=lambda prompt: next(respuestas)) as ia:
            r = self.api.post('/api/plan/', {'fecha': HOY.isoformat()}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(ia.call_count, 3)
        nombres = [c['nombre'] for c in r.data['plan']['comidas']]
        self.assertEqual(nombres, ['Garbanzos guisados', 'Lentejas'])        # en orden del día
        self.assertEqual(r.data['plan']['comidas'][0]['calorias'], 495)     # 4·30 + 4·60 + 9·15, no 999
        self.assertIn('Pechuga de pollo', ia.call_args_list[1].args[0].replace('pechuga', 'Pechuga'))

    def test_reparto_segun_lo_que_falta(self):
        from .plan import objetivos_por_momento
        Comida.objects.create(usuario=self.user, nombre='x', calorias=800, proteina=50, fecha=HOY)
        from .plan import restante_del_dia
        restante = restante_del_dia(self.user, HOY)
        self.assertEqual((restante['calorias'], restante['proteina']), (1200, 100))
        obj = objetivos_por_momento(restante, ['almuerzo', 'cena'])
        self.assertAlmostEqual(sum(o['calorias'] for o in obj.values()), 1200, delta=2)
        self.assertGreater(obj['almuerzo']['calorias'], obj['cena']['calorias'])

    def test_registrar_una_comida_del_plan(self):
        PlanDia.objects.create(usuario=self.user, fecha=HOY, comidas=[
            {'momento': 'cena', 'nombre': 'Lentejas', 'porcion': '1 plato', 'calorias': 495,
             'proteina': 30, 'carbos': 60, 'grasas': 15, 'registrada': False},
        ])
        with en(HOY):
            r = self.api.post('/api/plan/registrar/', {'fecha': HOY.isoformat(), 'indice': 0}, format='json')
            self.assertEqual(r.status_code, 201, r.data)
            self.assertTrue(r.data['plan']['comidas'][0]['registrada'])
            self.assertEqual(Comida.objects.get(usuario=self.user).calorias, 495)
            again = self.api.post('/api/plan/registrar/', {'fecha': HOY.isoformat(), 'indice': 0}, format='json')
        self.assertEqual(again.status_code, 400)

    def test_tarde_en_la_noche_sugiere_planear_manana(self):
        with en(HOY), mock.patch('api.plan.momentos_restantes', return_value=[]):
            r = self.api.post('/api/plan/', {'fecha': HOY.isoformat()}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('mañana', r.data['error'])

    def test_no_se_planea_el_pasado(self):
        with en(HOY):
            r = self.api.get('/api/plan/?fecha=2026-01-01')
        self.assertEqual(r.status_code, 400)

    def test_segunda_pasada_ajusta_comidas_cortas_de_proteina(self):
        def ing(nombre, cal, p):
            return {'nombre': nombre, 'cantidad': '100 g', 'calorias': cal, 'proteina': p, 'carbos': 10, 'grasas': 5}
        corta   = {'momento': 'cena', 'nombre': 'Arepa con queso', 'ingredientes': [ing('arepa', 250, 5)], 'preparacion': []}
        mejor   = {'momento': 'cena', 'nombre': 'Arepa con huevos', 'ingredientes': [ing('arepa', 250, 5), ing('huevos', 300, 30)], 'preparacion': []}
        respuestas = iter([{'comidas': [corta]}, {'comidas': [mejor]}])
        with en(HOY), mock.patch('api.plan.momentos_restantes', return_value=['cena']),                 mock.patch('api.plan._pedir_a_la_ia', side_effect=lambda prompt: next(respuestas)) as ia:
            r = self.api.post('/api/plan/', {'fecha': HOY.isoformat()}, format='json')
        self.assertEqual(ia.call_count, 2)
        cena = r.data['plan']['comidas'][0]
        self.assertEqual((cena['nombre'], cena['proteina'], cena['calorias']), ('Arepa con huevos', 35.0, 310))  # calorías según macros

    def test_de_noche_la_cena_tiene_tope_realista(self):
        from .plan import objetivos_por_momento
        obj = objetivos_por_momento({'calorias': 2000, 'proteina': 150, 'carbos': 200, 'grasas': 60}, ['cena'], {'calorias': 2000})
        self.assertEqual(obj['cena']['calorias'], 900)   # 2000 × (30% + 15%)
        self.assertEqual(obj['cena']['proteina'], 68)    # proporcional al recorte


class PreferenciasTests(Base):
    def test_actualizar_y_validar_preferencias(self):
        r = self.api.patch('/api/auth/perfil/preferencias/', {
            'alimentos_gustados': ['Maní', 'Pollo', 'pollo', ' '], 'alergias': ['maní'],
            'restricciones_dieta': ['sin_vegetales'],
        }, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        # Sin repetidos ni vacíos, y lo que es alergia sale de "me gusta"
        self.assertEqual(r.data['alimentos_gustados'], ['Pollo'])
        self.assertEqual(r.data['restricciones_dieta'], ['sin_vegetales'])
        mala = self.api.patch('/api/auth/perfil/preferencias/', {'restricciones_dieta': ['keto']}, format='json')
        self.assertEqual(mala.status_code, 400)


class VerificacionTests(Base):
    def verificar(self, restricciones=(), alergias=(), no_gustan=(), nombre='Plato', ingredientes=(), preparacion=()):
        from .plan import violaciones
        comida = {'nombre': nombre, 'ingredientes': [{'nombre': i} for i in ingredientes], 'preparacion': list(preparacion)}
        return violaciones(comida, {'restricciones': list(restricciones), 'alergias': list(alergias), 'no_gustan': list(no_gustan)})

    def test_sin_vegetales(self):
        r = ['sin_vegetales']
        self.assertTrue(self.verificar(r, nombre='Ensalada César'))
        self.assertTrue(self.verificar(r, ingredientes=['brócoli al vapor']))
        self.assertTrue(self.verificar(r, ingredientes=['verduras salteadas']))
        # Frutas, legumbres y verduras escondidas sí
        self.assertEqual(self.verificar(r, nombre='Sopa de lentejas', ingredientes=['lentejas', 'zanahoria', 'cebolla']), [])
        self.assertEqual(self.verificar(r, nombre='Crema de ahuyama', ingredientes=['crema de espinaca licuada']), [])
        self.assertEqual(self.verificar(r, nombre='Fríjoles con arroz', ingredientes=['fríjoles', 'hogao', 'tomate']), [])
        self.assertEqual(self.verificar(r, nombre='Bowl de frutas', ingredientes=['mango', 'fresas', 'banano']), [])

    def test_alergia_no_tiene_excepciones(self):
        # "Mantequilla de maní" pasa para sin lácteos, pero nunca para alergia al maní
        self.assertEqual(self.verificar(['sin_lacteos'], ingredientes=['mantequilla de maní']), [])
        self.assertTrue(self.verificar(alergias=['Maní'], ingredientes=['mantequilla de maní']))
        self.assertTrue(self.verificar(alergias=['Mariscos'], ingredientes=['arroz con camarones']))
        # También en la preparación
        self.assertTrue(self.verificar(alergias=['Ajonjolí'], preparacion=['Espolvorear ajonjolí tostado']))

    def test_vegetal_ya_no_salta_otras_restricciones(self):
        # Antes "vegetal" era excepción global: "pollo con vegetales" se colaba en vegetariano
        self.assertTrue(self.verificar(['vegetariano'], ingredientes=['pollo con vegetales']))


class FotoPlanTests(Base):
    def setUp(self):
        super().setUp()
        self.plan = PlanDia.objects.create(usuario=self.user, fecha=HOY, comidas=[{
            'momento': 'almuerzo', 'nombre': 'Arroz con huevo', 'porcion': '1 plato',
            'ingredientes': [
                {'nombre': 'Arroz', 'cantidad': '150 g', 'calorias': 195, 'proteina': 4, 'carbos': 42, 'grasas': 0.5},
                {'nombre': 'Huevo', 'cantidad': '2 unidades', 'calorias': 140, 'proteina': 12, 'carbos': 1, 'grasas': 10},
            ],
            'calorias': 335, 'proteina': 16, 'carbos': 43, 'grasas': 10.5, 'registrada': False,
        }])

    def test_la_foto_ajusta_la_porcion_y_luego_se_registra(self):
        ia = {'coincide': True, 'observacion': 'Más arroz, un solo huevo',
              'factores': [{'nombre': 'Arroz', 'factor': 1.5}, {'nombre': 'huevo', 'factor': 0.5}],
              'extras': [{'nombre': 'Aguacate', 'cantidad': '50 g', 'calorias': 80, 'proteina': 1, 'carbos': 4, 'grasas': 7}]}
        with en(HOY), mock.patch('api.plan._analizar_foto_ia', return_value=ia):
            r = self.api.post('/api/plan/foto/', {'fecha': HOY.isoformat(), 'indice': 0, 'imagen': 'xxx'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        # arroz 4×1.5 + huevo 12×0.5 + aguacate 1
        self.assertEqual(r.data['proteina'], 13.0)
        self.assertEqual(r.data['antes']['calorias'], 335)
        self.assertFalse(PlanDia.objects.get().comidas[0]['registrada'])  # la foto no guarda nada

        with en(HOY):
            reg = self.api.post('/api/plan/registrar/', {'fecha': HOY.isoformat(), 'indice': 0, 'ajuste': {
                'calorias': r.data['calorias'], 'proteina': r.data['proteina'], 'carbos': r.data['carbos'],
                'grasas': r.data['grasas'], 'nota': 'más arroz, un huevo'}}, format='json')
        self.assertEqual(reg.status_code, 201, reg.data)
        comida = Comida.objects.get(usuario=self.user)
        self.assertEqual(comida.proteina, 13.0)
        self.assertIn('más arroz', comida.descripcion)

    def test_foto_de_otro_plato(self):
        with en(HOY), mock.patch('api.plan._analizar_foto_ia', return_value={'coincide': False, 'observacion': 'Es una pizza'}):
            r = self.api.post('/api/plan/foto/', {'fecha': HOY.isoformat(), 'indice': 0, 'imagen': 'xxx'}, format='json')
        self.assertFalse(r.data['coincide'])

    def test_conflicto_si_cambian_las_preferencias(self):
        self.user.alergias = ['huevo']
        self.user.save()
        with en(HOY):
            r = self.api.get(f'/api/plan/?fecha={HOY.isoformat()}')
        self.assertEqual(r.data['conflictos'], ['Arroz con huevo'])

    def test_mismo_plato_aunque_la_ia_sea_muy_estricta(self):
        # Falta un ingrediente menor (huevo) pero el arroz, lo principal, está
        ia = {'coincide': False, 'factores': [{'nombre': 'Arroz', 'factor': 1}, {'nombre': 'Huevo', 'factor': 0}]}
        with en(HOY), mock.patch('api.plan._analizar_foto_ia', return_value=ia):
            r = self.api.post('/api/plan/foto/', {'fecha': HOY.isoformat(), 'indice': 0, 'imagen': 'xxx'}, format='json')
        self.assertTrue(r.data['coincide'])

    def test_no_se_registra_lo_de_manana(self):
        PlanDia.objects.create(usuario=self.user, fecha=HOY + timedelta(days=1), comidas=self.plan.comidas)
        with en(HOY):
            r = self.api.post('/api/plan/registrar/', {'fecha': (HOY + timedelta(days=1)).isoformat(), 'indice': 0}, format='json')
            f = self.api.post('/api/plan/foto/', {'fecha': (HOY + timedelta(days=1)).isoformat(), 'indice': 0, 'imagen': 'x'}, format='json')
        self.assertEqual((r.status_code, f.status_code), (400, 400))
        self.assertFalse(Comida.objects.exists())


class NotificacionesTests(Base):
    def setUp(self):
        super().setUp()
        from .models import PushSubscription
        u = self.user
        u.meta_calorias, u.meta_proteina = 2000, 150
        u.save()
        self.sub = PushSubscription.objects.create(usuario=u, endpoint='https://push.example/1', p256dh='k', auth='a')

    def a_las(self, h, m=5, dia=HOY):
        from datetime import datetime
        from django.utils import timezone as tz
        return tz.make_aware(datetime(dia.year, dia.month, dia.day, h, m))

    def tipos(self, ahora):
        from .notificaciones import pendientes
        return [(t, titulo) for t, _, titulo, *_ in pendientes(self.user, ahora)]

    def test_comida_con_el_plato_del_plan_y_no_si_ya_la_registro(self):
        PlanDia.objects.create(usuario=self.user, fecha=HOY, comidas=[
            {'momento': 'almuerzo', 'nombre': 'Guiso de lentejas', 'calorias': 670, 'proteina': 40, 'registrada': False}])
        self.assertIn(('comida', 'Almuerzo · Guiso de lentejas'), self.tipos(self.a_las(12, 35)))
        plan = PlanDia.objects.get()
        plan.comidas[0]['registrada'] = True
        plan.save()
        self.assertNotIn('comida', [t for t, _ in self.tipos(self.a_las(12, 35))])

    def test_no_recuerda_comer_si_ya_va_al_dia(self):
        Comida.objects.create(usuario=self.user, nombre='x', calorias=1200, fecha=HOY)  # 60% > 55%
        self.assertNotIn('comida', [t for t, _ in self.tipos(self.a_las(12, 35))])

    def test_gym_solo_si_hay_rutina_y_no_ha_ido(self):
        self.semana_de_prueba()                # martes: natación
        self.assertIn(('gym', 'Hoy toca Natación'), self.tipos(self.a_las(18, 5)))
        self.sesion(HOY)
        self.assertNotIn('gym', [t for t, _ in self.tipos(self.a_las(18, 5))])
        # Domingo es descanso: nada de gym
        self.assertNotIn('gym', [t for t, _ in self.tipos(self.a_las(18, 5, HOY + timedelta(days=5)))])

    def test_agua_solo_si_va_atrasado(self):
        self.assertIn('agua', [t for t, _ in self.tipos(self.a_las(13, 5))])
        from .models import RegistroAgua
        RegistroAgua.objects.create(usuario=self.user, fecha=HOY, cantidad_ml=1200)
        self.assertNotIn('agua', [t for t, _ in self.tipos(self.a_las(13, 5))])

    def test_horario_silencioso_y_maximo_diario(self):
        self.assertEqual(self.tipos(self.a_las(23, 0)), [])
        self.user.ajustes_notif = {'maximo_dia': 1, 'agua': {'horas': ['12:30']}}
        self.user.save()
        self.assertEqual(len(self.tipos(self.a_las(12, 35))), 1)

    def test_revision_no_repite_y_usa_respaldo_si_falla_la_ia(self):
        from .notificaciones import revisar_todos
        from .models import NotificacionEnviada
        with mock.patch('api.notificaciones._send_push', return_value=True) as envio, \
                mock.patch('api.views._groq_chat', side_effect=Exception('sin IA')):
            primera = revisar_todos(self.a_las(13, 5))
            segunda = revisar_todos(self.a_las(13, 10))
        self.assertGreaterEqual(primera, 1)
        self.assertEqual(segunda, 0)
        carga = envio.call_args.args[1]
        self.assertEqual((carga['tag'], carga['destino']), ('nf-agua', 'agua'))
        self.assertIn('L', NotificacionEnviada.objects.get(tipo='agua').cuerpo)  # texto de respaldo útil

    def test_ajustes_validados_y_combinados(self):
        r = self.api.patch('/api/notificaciones/ajustes/', {'gym': {'hora': '19:15'}, 'agua': {'activo': False}}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data['gym']['hora'], r.data['gym']['activo'], r.data['agua']['activo']), ('19:15', True, False))
        self.assertEqual(self.api.patch('/api/notificaciones/ajustes/', {'gym': {'hora': '25:00'}}, format='json').status_code, 400)

    def test_desuscribir_solo_este_dispositivo(self):
        from .models import PushSubscription
        PushSubscription.objects.create(usuario=self.user, endpoint='https://push.example/2', p256dh='k', auth='a')
        self.api.delete('/api/push/unsubscribe/', {'endpoint': 'https://push.example/1'}, format='json')
        self.assertEqual(list(PushSubscription.objects.values_list('endpoint', flat=True)), ['https://push.example/2'])

    def test_cron_manual_exige_la_clave_en_el_encabezado(self):
        with self.settings(CRON_SECRET='s3creto'):
            self.assertEqual(self.client.post('/api/push/cron/?key=s3creto').status_code, 403)
            with mock.patch('api.notificaciones.revisar_todos', return_value=0):
                self.assertEqual(self.client.post('/api/push/cron/', HTTP_X_CRON_KEY='s3creto').status_code, 200)


class BibliotecaTests(Base):
    def test_lista_base_sin_pesos_y_una_sola_vez(self):
        r = self.api.get('/api/ejercicios/')
        self.assertGreater(len(r.data), 30)
        self.assertTrue(all(e['peso'] == '—' and not e['custom'] for e in r.data))
        self.assertEqual(len(self.api.get('/api/ejercicios/').data), len(r.data))

    def test_editar_actualiza_rutinas_e_historial(self):
        self.api.get('/api/ejercicios/')
        banca = next(e for e in self.api.get('/api/ejercicios/').data if e['nombre'] == 'Press banca plano')
        # Una rutina lo usa con las series de la biblioteca y otra con series propias
        a = self.api.post('/api/rutinas/', {'nombre': 'A', 'ejercicios': [{'nombre': 'Press banca plano', 'musculo': 'Pecho', 'series': 4, 'reps': '8'}]}, format='json').data
        b = self.api.post('/api/rutinas/', {'nombre': 'B', 'ejercicios': [{'nombre': 'press banca plano', 'musculo': 'Pecho', 'series': 5, 'reps': '5'}]}, format='json').data
        s = self.sesion(HOY)
        EjercicioLog.objects.create(sesion=s, nombre='Press banca plano', reps='8', peso_kg=60)

        r = self.api.patch(f"/api/ejercicios/{banca['id']}/", {'nombre': 'Press de banca', 'series': 3}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(sorted(r.data['rutinas_actualizadas']), ['A', 'B'])
        ra, rb = Rutina.objects.get(id=a['id']).ejercicios[0], Rutina.objects.get(id=b['id']).ejercicios[0]
        self.assertEqual((ra['nombre'], ra['series']), ('Press de banca', 3))   # tenía el valor de la biblioteca
        self.assertEqual((rb['nombre'], rb['series']), ('Press de banca', 5))   # su ajuste propio se respeta
        self.assertEqual(EjercicioLog.objects.get().nombre, 'Press de banca')   # el historial no se parte

    def test_no_dos_con_el_mismo_nombre_y_borrar_avisa_donde_se_usa(self):
        self.api.get('/api/ejercicios/')
        self.assertEqual(self.api.post('/api/ejercicios/', {'nombre': 'sentadilla'}, format='json').status_code, 400)
        nuevo = self.api.post('/api/ejercicios/', {'nombre': 'Hip thrust con banda', 'musculo': 'Piernas', 'color': '#f472b6'}, format='json').data
        self.api.post('/api/rutinas/', {'nombre': 'Glúteo', 'ejercicios': [{'nombre': 'Hip thrust con banda'}]}, format='json')
        r = self.api.delete(f"/api/ejercicios/{nuevo['id']}/")
        self.assertEqual(r.data['usado_en'], ['Glúteo'])
        self.assertEqual(Rutina.objects.get().ejercicios[0]['nombre'], 'Hip thrust con banda')  # la rutina lo conserva

    def test_peso_escrito_con_coma_queda_con_punto(self):
        # El teclado del iPhone en español solo trae coma: todo se guarda con punto
        self.api.get('/api/ejercicios/')
        nuevo = self.api.post('/api/ejercicios/', {'nombre': 'Curl araña', 'peso': '12,5 kg'}, format='json').data
        self.assertEqual(nuevo['peso'], '12.5 kg')
        r = self.api.post('/api/rutinas/', {'nombre': 'Brazo', 'ejercicios': [
            {'nombre': 'Curl araña', 'peso': '10,5–12,5 kg'}, {'nombre': 'Plancha', 'peso': '3, 4 o 5'}]}, format='json')
        self.assertEqual([e['peso'] for e in r.data['ejercicios']], ['10.5–12.5 kg', '3, 4 o 5'])


class GenerarRutinaTests(Base):
    def test_bruce_arma_la_semana(self):
        ia = {
            'rutinas': [
                {'clave': 'A', 'nombre': 'Torso', 'emoji': '💪', 'ejercicios': [
                    {'nombre': 'press banca plano', 'musculo': 'Pecho', 'series': 4, 'reps': '8', 'peso': 'moderado'},
                    {'nombre': 'Remo invertido', 'musculo': 'Espalda alta', 'series': 3, 'reps': '10'}]},
                {'clave': 'B', 'nombre': 'Pierna', 'emoji': '🦵', 'ejercicios': [{'nombre': 'Sentadilla', 'musculo': 'Piernas', 'series': 4, 'reps': '8'}]},
            ],
            'semana': {'0': 'A', '2': 'B', '4': 'A', '5': 'Z'},
            'explicacion': 'Torso y pierna alternados.',
        }
        with mock.patch('api.rutinas._pedir_rutina_ia', return_value=ia):
            r = self.api.post('/api/rutinas/generar/', {'dias': [0, 2, 4], 'minutos': 45, 'lugar': 'gym', 'nivel': 'principiante'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        semana = r.data['semana']
        self.assertEqual(semana['0'], semana['4'])                 # la misma rutina A dos días
        self.assertEqual(semana['1'], [])                          # lo no elegido queda de descanso
        torso = next(x for x in r.data['rutinas'] if x['nombre'] == 'Torso')
        self.assertEqual(torso['ejercicios'][0]['nombre'], 'Press banca plano')   # nombre exacto de la biblioteca
        self.assertEqual(torso['ejercicios'][1]['musculo'], 'Core')               # músculo inválido corregido
        nombres = {e['nombre'] for e in self.api.get('/api/ejercicios/').data}
        self.assertIn('Remo invertido', nombres)                   # lo nuevo entra a la biblioteca
        self.assertEqual(r.data['explicacion'], 'Torso y pierna alternados.')

    def test_datos_invalidos(self):
        self.assertEqual(self.api.post('/api/rutinas/generar/', {'dias': []}, format='json').status_code, 400)
        self.assertEqual(self.api.post('/api/rutinas/generar/', {'dias': [1], 'minutos': 20}, format='json').status_code, 400)


class ChatPlanTests(Base):
    """Bruce cambia el plan desde el chat con las mismas reglas que la pantalla."""
    comida_ia = PlanDiaTests.comida_ia

    def setUp(self):
        super().setUp()
        self.user.meta_calorias, self.user.meta_proteina, self.user.meta_carbos, self.user.meta_grasas = 2000, 150, 200, 60
        self.user.save()
        from .models import SesionChat
        self.chat = SesionChat.objects.create(usuario=self.user)
        PlanDia.objects.create(usuario=self.user, fecha=HOY, comidas=[
            {'momento': 'cena', 'nombre': 'Lentejas', 'porcion': '1 plato', 'calorias': 495,
             'proteina': 30, 'carbos': 60, 'grasas': 15, 'registrada': False},
        ])

    def herramienta(self, nombre, args):
        import json
        return {'content': '', 'tool_calls': [{'id': 'c1', 'type': 'function',
                'function': {'name': nombre, 'arguments': json.dumps(args)}}]}

    def test_cambia_la_cena_desde_el_chat_y_se_puede_deshacer(self):
        ia_chat = iter([self.herramienta('cambiar_comida', {'dia': 'hoy', 'momento': 'cena', 'pedido': 'algo con huevo'}),
                        {'content': 'Listo: cena de huevos rancheros, 495 kcal.'}])
        pedidos = []

        def ia_plan(prompt):
            pedidos.append(prompt)
            return {'comidas': [self.comida_ia('cena', 'Huevos rancheros', ['huevos', 'frijoles'])]}

        with en(HOY), mock.patch('api.views._groq_mensaje', side_effect=lambda payload: next(ia_chat)) as chat, \
                mock.patch('api.plan._pedir_a_la_ia', side_effect=ia_plan):
            r = self.api.post(f'/api/chat/{self.chat.id}/mensaje/', {'mensaje': 'cámbiame la cena por algo con huevo'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['mensaje_bruce']['contenido'], 'Listo: cena de huevos rancheros, 495 kcal.')
        accion = r.data['mensaje_bruce']['acciones'][0]
        self.assertEqual((accion['tipo'], accion['indice'], accion['antes']), ('comida_cambiada', 0, 'Lentejas'))
        self.assertEqual(accion['comida']['nombre'], 'Huevos rancheros')
        self.assertIn('algo con huevo', pedidos[0])
        # La IA recibió el resultado de la herramienta en la segunda vuelta
        self.assertEqual(chat.call_args_list[1].args[0]['messages'][-1]['role'], 'tool')

        with en(HOY):
            d = self.api.post('/api/plan/deshacer/', {'fecha': HOY.isoformat(), 'indice': 0}, format='json')
            self.assertEqual(d.status_code, 200, d.data)
            self.assertEqual(d.data['plan']['comidas'][0]['nombre'], 'Lentejas')
            otra = self.api.post('/api/plan/deshacer/', {'fecha': HOY.isoformat(), 'indice': 0}, format='json')
        self.assertEqual(otra.status_code, 400)

    def test_error_de_la_herramienta_llega_a_la_ia_sin_accion(self):
        ia_chat = iter([self.herramienta('cambiar_comida', {'dia': 'manana', 'momento': 'cena'}),
                        {'content': 'Mañana no tienes plan todavía, ¿te lo armo?'}])
        with en(HOY), mock.patch('api.views._groq_mensaje', side_effect=lambda payload: next(ia_chat)) as chat:
            r = self.api.post(f'/api/chat/{self.chat.id}/mensaje/', {'mensaje': 'cambia la cena de mañana'}, format='json')
        self.assertEqual(r.data['mensaje_bruce']['acciones'], [])
        self.assertIn('No hay plan', chat.call_args_list[1].args[0]['messages'][-1]['content'])

    def test_si_la_ia_se_cae_despues_del_cambio_igual_se_guarda_la_accion(self):
        llamadas = iter([self.herramienta('cambiar_comida', {'dia': 'hoy', 'momento': 'cena'})])

        def ia_chat(payload):
            try:
                return next(llamadas)
            except StopIteration:
                raise ConnectionError('se cayó')

        with en(HOY), mock.patch('api.views._groq_mensaje', side_effect=ia_chat), \
                mock.patch('api.plan._pedir_a_la_ia', return_value={'comidas': [self.comida_ia('cena', 'Arepa con huevo', ['arepa', 'huevos'])]}):
            r = self.api.post(f'/api/chat/{self.chat.id}/mensaje/', {'mensaje': 'otra cena'}, format='json')
        self.assertEqual(len(r.data['mensaje_bruce']['acciones']), 1)
        self.assertIn('Arepa con huevo', r.data['mensaje_bruce']['contenido'])


class GastoRealTests(Base):
    """El gasto real sale de lo que come y de cómo se mueve el peso."""

    def setUp(self):
        super().setUp()
        u = self.user
        u.sexo, u.fecha_nacimiento, u.estatura_cm, u.peso_inicial_kg = 'M', date(1996, 1, 1), 175, 80
        u.nivel_actividad, u.objetivo, u.velocidad_objetivo = 'moderado', 'mantener', 'moderado'
        u.save()
        with en(HOY):
            u.calcular_metas()          # fórmula: ~2.710 kcal

    def datos(self, kcal, kg_por_semana=0.0, dias=21, pesajes=(0, 7, 14, 20)):
        hasta = HOY - timedelta(days=1)
        for i in range(dias):
            Comida.objects.create(usuario=self.user, nombre='x', calorias=kcal, fecha=hasta - timedelta(days=i))
        for d in pesajes:
            fecha = hasta - timedelta(days=20 - d)
            PesoCorporal.objects.create(usuario=self.user, fecha=fecha, peso_kg=80 + kg_por_semana * d / 7)

    def test_come_menos_de_lo_que_dice_la_formula_y_no_baja(self):
        from .gasto_real import ajustar
        self.datos(2400)                                     # peso estable comiendo 2.400
        with en(HOY):
            ajuste = ajustar(self.user, HOY)
        self.assertEqual(ajuste.gasto_real, 2400)
        self.assertEqual(ajuste.calorias_antes, 2710)
        self.assertLess(self.user.factor_gasto, 1)
        self.assertAlmostEqual(ajuste.calorias_despues, 2610, delta=10)   # de a poco, no de golpe a 2.400
        self.user.refresh_from_db()
        self.assertEqual(self.user.meta_calorias, ajuste.calorias_despues)

    def test_si_baja_comiendo_eso_gasta_mas(self):
        from .gasto_real import estimar
        self.datos(2400, kg_por_semana=-0.5)
        e = estimar(self.user, HOY)
        self.assertAlmostEqual(e['gasto_real'], 2950, delta=5)           # 2.400 + 0,5 kg × 7.700 / 7
        self.assertEqual(e['cambio_kg_semana'], -0.5)

    def test_faltan_datos_dice_cuantos(self):
        from .gasto_real import ajustar, estimar
        self.datos(2400, dias=6, pesajes=(0, 20))
        e = estimar(self.user, HOY)
        self.assertFalse(e['listo'])
        self.assertEqual((e['dias_comida'], e['pesajes']), (6, 2))
        self.assertIsNone(ajustar(self.user, HOY))

    def test_dias_casi_vacios_no_cuentan(self):
        from .gasto_real import estimar
        self.datos(2400, dias=12)
        Comida.objects.create(usuario=self.user, nombre='solo un café', calorias=80, fecha=HOY - timedelta(days=15))
        self.assertEqual(estimar(self.user, HOY)['dias_comida'], 12)

    def test_metas_manuales_no_se_mueven(self):
        from .gasto_real import ajustar
        self.api.patch('/api/auth/perfil/metas/', {'meta_calorias': 2500}, format='json')
        self.datos(2000)
        self.user.refresh_from_db()
        ajuste = ajustar(self.user, HOY)
        self.assertEqual((ajuste.calorias_antes, ajuste.calorias_despues), (2500, 2500))
        self.assertLess(self.user.factor_gasto, 1)       # igual se aprende, para cuando vuelva a automáticas

    def test_corre_los_domingos_una_sola_vez(self):
        from datetime import datetime
        from .gasto_real import revisar_semana
        from .models import AjusteGasto
        domingo = HOY + timedelta(days=5)
        self.datos(2400)
        tz = timezone.get_current_timezone()
        self.assertEqual(revisar_semana(datetime(2026, 9, 26, 10, tzinfo=tz)), 0)   # sábado
        with en(domingo):
            self.assertEqual(revisar_semana(datetime(2026, 9, 27, 5, tzinfo=tz)), 0)   # muy temprano
            self.assertEqual(revisar_semana(datetime(2026, 9, 27, 7, tzinfo=tz)), 1)
            self.assertEqual(revisar_semana(datetime(2026, 9, 27, 7, 10, tzinfo=tz)), 0)
        self.assertEqual(AjusteGasto.objects.count(), 1)

    def test_endpoint_para_la_tarjeta(self):
        self.datos(2400, dias=8, pesajes=(0, 14))
        with en(HOY):
            r = self.api.get('/api/metas/gasto-real/')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data['estimacion']['listo'])
        self.assertEqual(r.data['proximo_ajuste'], '2026-09-27')
        self.assertIsNone(r.data['ultimo'])

    def test_tendencia_de_peso_por_dia_no_por_pesaje(self):
        # Pesándose cada 7 días y bajando 0,5 kg por semana: la tendencia es −0,5, no −3,5
        for semanas in range(4):
            PesoCorporal.objects.create(usuario=self.user, fecha=HOY - timedelta(days=21 - 7 * semanas),
                                        peso_kg=80 - 0.5 * semanas)
        with en(HOY):
            r = self.api.get('/api/progreso-completo/')
        self.assertEqual(r.data['proyeccion']['tendencia_kg_semana'], -0.5)


class FaseUnoBruceTests(Base):
    """Lo que Bruce sabe de la persona y la frase de Inicio con datos del servidor."""

    def test_perfil_completo_y_lesiones(self):
        from .views import _perfil_bruce
        self.user.sexo, self.user.estatura_cm, self.user.lesiones = 'M', 165, 'Rodilla izquierda operada'
        self.user.save()
        texto = _perfil_bruce(self.user)
        self.assertIn('hombre', texto)
        self.assertIn('165 cm', texto)
        self.assertIn('LESIONES Y CONDICIONES', texto)
        self.assertIn('Rodilla izquierda operada', texto)

    def test_lesiones_se_guardan_desde_preferencias(self):
        r = self.api.patch('/api/auth/perfil/preferencias/', {'lesiones': '  Hombro derecho  '}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['lesiones'], 'Hombro derecho')
        r = self.api.patch('/api/auth/perfil/preferencias/', {'lesiones': 'x' * 601}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_frase_usa_datos_del_servidor_redondeados(self):
        from datetime import datetime
        from django.utils import timezone as tz
        Comida.objects.create(usuario=self.user, nombre='x', calorias=516, proteina=43.7, fecha=HOY)
        self.user.meta_calorias, self.user.meta_proteina = 1870, 140
        self.user.save()
        ahora = tz.make_aware(datetime(HOY.year, HOY.month, HOY.day, 20, 30))
        with mock.patch('django.utils.timezone.now', return_value=ahora),                 mock.patch('api.views._groq_chat', return_value='"Dale, parcero."') as groq:
            r = self.api.post('/api/bruce/frase/', {'calorias_hoy': 99999, 'proteina_hoy': 1.234}, format='json')
        prompt = groq.call_args[0][0]['messages'][0]['content']
        self.assertEqual(r.data['frase'], 'Dale, parcero.')
        self.assertIn('Lleva 516 de 1870 kcal', prompt)        # lo del servidor, no lo que mande la app
        self.assertIn('44 de 140 g', prompt)                    # redondeado
        self.assertIn('Es de noche y le falta bastante', prompt)
        self.assertNotIn('99999', prompt)

    def test_frase_de_noche_con_todo_comido_no_pide_bajar(self):
        from datetime import datetime
        from django.utils import timezone as tz
        Comida.objects.create(usuario=self.user, nombre='x', calorias=1860, proteina=94, fecha=HOY)
        self.user.meta_calorias, self.user.meta_proteina = 1794, 140
        self.user.save()
        ahora = tz.make_aware(datetime(HOY.year, HOY.month, HOY.day, 20, 35))
        with mock.patch('django.utils.timezone.now', return_value=ahora),                 mock.patch('api.views._groq_chat', return_value='ok') as groq:
            self.api.post('/api/bruce/frase/', {}, format='json')
        prompt = groq.call_args[0][0]['messages'][0]['content']
        self.assertIn('NO sugieras comer nada más', prompt)

    def test_valorar_respuesta_de_bruce(self):
        from .models import MensajeChat, SesionChat
        sesion = SesionChat.objects.create(usuario=self.user)
        bruce = MensajeChat.objects.create(sesion=sesion, rol='bruce', contenido='hola')
        yo = MensajeChat.objects.create(sesion=sesion, rol='user', contenido='hey')
        self.assertEqual(self.api.post(f'/api/chat/mensajes/{bruce.id}/valorar/', {'valor': -1}, format='json').status_code, 200)
        bruce.refresh_from_db()
        self.assertEqual(bruce.valoracion, -1)
        self.api.post(f'/api/chat/mensajes/{bruce.id}/valorar/', {'valor': 0}, format='json')
        bruce.refresh_from_db()
        self.assertIsNone(bruce.valoracion)
        self.assertEqual(self.api.post(f'/api/chat/mensajes/{yo.id}/valorar/', {'valor': 1}, format='json').status_code, 404)
        self.assertEqual(self.api.post(f'/api/chat/mensajes/{bruce.id}/valorar/', {'valor': 5}, format='json').status_code, 400)
        otro = User.objects.create_user('beto', 'b@t.com', 'x')
        ajena = MensajeChat.objects.create(sesion=SesionChat.objects.create(usuario=otro), rol='bruce', contenido='x')
        self.assertEqual(self.api.post(f'/api/chat/mensajes/{ajena.id}/valorar/', {'valor': 1}, format='json').status_code, 404)


class MemoriaBruceTests(Base):
    """Bruce recuerda datos duraderos entre conversaciones."""

    def test_recordar_y_olvidar(self):
        from . import chat_plan
        from .models import MemoriaBruce
        res, accion = chat_plan.ejecutar(self.user, 'recordar', {'texto': '  Entrena a las   6 am '})
        self.assertEqual(accion['tipo'], 'memoria_guardada')
        self.assertEqual(MemoriaBruce.objects.get().texto, 'Entrena a las 6 am')
        _, repetida = chat_plan.ejecutar(self.user, 'recordar', {'texto': 'entrena a las 6 AM'})
        self.assertIsNone(repetida)                                        # no duplica
        _, accion = chat_plan.ejecutar(self.user, 'olvidar', {'id': res['id']})
        self.assertEqual(accion['tipo'], 'memoria_olvidada')
        self.assertFalse(MemoriaBruce.objects.exists())
        res, accion = chat_plan.ejecutar(self.user, 'olvidar', {'id': 999})
        self.assertIn('error', res)

    def test_tope_olvida_la_mas_vieja(self):
        from . import chat_plan
        from .models import MemoriaBruce
        for i in range(MemoriaBruce.MAXIMO + 2):
            chat_plan.ejecutar(self.user, 'recordar', {'texto': f'dato {i}'})
        textos = list(MemoriaBruce.objects.values_list('texto', flat=True))
        self.assertEqual(len(textos), MemoriaBruce.MAXIMO)
        self.assertNotIn('dato 0', textos)
        self.assertIn(f'dato {MemoriaBruce.MAXIMO + 1}', textos)

    def test_recuerdos_llegan_al_chat_y_no_se_mezclan(self):
        from .models import MemoriaBruce, SesionChat
        MemoriaBruce.objects.create(usuario=self.user, texto='No le gusta el salmón')
        otro = User.objects.create_user('beto', 'b@t.com', 'x')
        MemoriaBruce.objects.create(usuario=otro, texto='Secreto de Beto')
        sesion = SesionChat.objects.create(usuario=self.user)
        with mock.patch('api.views._groq_mensaje', return_value={'content': 'ok'}) as groq:
            self.api.post(f'/api/chat/{sesion.id}/mensaje/', {'mensaje': 'hola'}, format='json')
        sistema = groq.call_args[0][0]['messages'][0]['content']
        self.assertIn('No le gusta el salmón', sistema)
        self.assertNotIn('Secreto de Beto', sistema)

    def test_endpoints_ver_y_borrar(self):
        from .models import MemoriaBruce
        m = MemoriaBruce.objects.create(usuario=self.user, texto='Tiene mancuernas en casa')
        r = self.api.get('/api/bruce/memorias/')
        self.assertEqual([x['texto'] for x in r.data], ['Tiene mancuernas en casa'])
        self.assertEqual(self.api.delete(f'/api/bruce/memorias/{m.id}/').status_code, 204)
        self.assertEqual(self.api.delete(f'/api/bruce/memorias/{m.id}/').status_code, 404)


class HerramientasBruceTests(Base):
    """Bruce registra comida y agua, y consulta historial que no cabe en el contexto."""

    def test_registrar_comida_y_agua(self):
        from . import chat_plan
        from .models import RegistroAgua
        with en(HOY):
            res, accion = chat_plan.ejecutar(self.user, 'registrar_comida', {
                'nombre': '2 arepas con queso', 'calorias': 520, 'proteina': 18, 'carbos': 60, 'grasas': 22})
            self.assertEqual(accion['tipo'], 'comida_registrada')
            self.assertEqual(Comida.objects.get().fecha, HOY)
            self.assertEqual(res['lleva_hoy']['calorias'], 520)
            res, accion = chat_plan.ejecutar(self.user, 'registrar_agua', {'ml': 500})
            self.assertEqual((accion['ml'], accion['total']), (500, 500))
            self.assertEqual(RegistroAgua.objects.get().fecha, HOY)

    def test_datos_absurdos_no_se_registran(self):
        from . import chat_plan
        res, accion = chat_plan.ejecutar(self.user, 'registrar_comida', {'nombre': 'x', 'calorias': 99999, 'proteina': 1, 'carbos': 1, 'grasas': 1})
        self.assertIn('error', res)
        self.assertIsNone(accion)
        res, _ = chat_plan.ejecutar(self.user, 'registrar_agua', {'ml': 'mucha'})
        self.assertIn('error', res)
        self.assertFalse(Comida.objects.exists())

    def test_consultar_ejercicio_y_comidas(self):
        from . import chat_plan
        for dias, kg in ((40, 8), (20, 10), (6, 12.5)):
            s = self.sesion(HOY - timedelta(days=dias))
            EjercicioLog.objects.create(sesion=s, nombre='Press banca plano', series=4, reps='10', peso_kg=kg)
        Comida.objects.create(usuario=self.user, nombre='arroz con pollo', calorias=700, proteina=40, fecha=HOY - timedelta(days=2))
        with en(HOY):
            res, _ = chat_plan.ejecutar(self.user, 'consultar_ejercicio', {'nombre': 'press banca', 'semanas': 4})
            self.assertEqual([r['kg_max'] for r in res['registros']], [10, 12.5])     # la de hace 40 días queda fuera
            res, _ = chat_plan.ejecutar(self.user, 'consultar_comidas', {'desde': str(HOY - timedelta(days=3)), 'hasta': str(HOY)})
        dias = {d['fecha']: d for d in res['dias']}
        self.assertEqual(dias[str(HOY - timedelta(days=2))]['comio'], ['arroz con pollo'])
        self.assertIn('sin comida registrada', dias[str(HOY - timedelta(days=3))]['registro'])

    def test_rango_de_comidas_se_limita_a_31_dias(self):
        from . import chat_plan
        with en(HOY):
            res, _ = chat_plan.ejecutar(self.user, 'consultar_comidas', {'desde': '2020-01-01', 'hasta': str(HOY)})
        self.assertEqual(len(res['dias']), 31)


class RespaldoGroqTests(Base):
    """Cuando el modelo grande llega a su límite, responde el pequeño."""

    def resp(self, codigo, texto='hola', espera='60'):
        r = mock.Mock(status_code=codigo, headers={'retry-after': espera})
        r.json.return_value = {'choices': [{'message': {'content': texto}}]}
        r.raise_for_status = mock.Mock(side_effect=None if codigo == 200 else Exception(f'HTTP {codigo}'))
        return r

    def test_429_largo_usa_el_modelo_pequeno(self):
        from django.conf import settings
        from .views import _groq_chat
        with mock.patch('api.views.requests.post', side_effect=[self.resp(429), self.resp(200, 'desde el pequeño')]) as post:
            texto = _groq_chat({'model': settings.GROQ_MODEL_TEXTO, 'messages': []})
        self.assertEqual(texto, 'desde el pequeño')
        self.assertEqual(post.call_args_list[1].kwargs['json']['model'], settings.GROQ_MODEL_RAPIDO)

    def test_429_corto_espera_y_reintenta_el_mismo(self):
        from django.conf import settings
        from .views import _groq_chat
        with mock.patch('api.views.time.sleep') as dormir,                 mock.patch('api.views.requests.post', side_effect=[self.resp(429, espera='2'), self.resp(200, 'ok')]) as post:
            self.assertEqual(_groq_chat({'model': settings.GROQ_MODEL_TEXTO, 'messages': []}), 'ok')
        dormir.assert_called_once_with(2.0)
        self.assertEqual(post.call_args_list[1].kwargs['json']['model'], settings.GROQ_MODEL_TEXTO)

    def test_si_el_pequeno_tambien_falla_se_avisa(self):
        from django.conf import settings
        from .views import _groq_chat
        with mock.patch('api.views.requests.post', side_effect=[self.resp(429), self.resp(429)]):
            with self.assertRaises(Exception):
                _groq_chat({'model': settings.GROQ_MODEL_TEXTO, 'messages': []})


class AnalisisFotoTests(Base):
    """Fotos: reanalizar sin volver a mandar la imagen y errores claros."""

    JSON_OK = '{"es_comida": true, "nombre": "x", "alimentos": [{"nombre": "arepa", "cantidad": "2", "gramos": 200, "calorias": 400, "proteina": 10, "carbos": 70, "grasas": 8}], "confianza": "media", "descripcion": "2 arepas"}'

    def test_reanalizar_es_texto_y_sin_imagen(self):
        from django.conf import settings
        with mock.patch('api.views._groq_chat', return_value=self.JSON_OK) as groq:
            r = self.api.post('/api/analizar-foto/', {
                'correccion': 'arepa de choclo', 'nombre_anterior': 'arepa',
                'analisis_anterior': {'descripcion': '2 arepas', 'alimentos': [{'nombre': 'arepa', 'cantidad': '2', 'gramos': 200}]},
            }, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['nombre'], 'arepa de choclo')
        payload = groq.call_args[0][0]
        self.assertEqual(payload['model'], settings.GROQ_MODEL_TEXTO)
        self.assertIsInstance(payload['messages'][0]['content'], str)      # sin image_url
        self.assertIn('200', payload['messages'][0]['content'])            # usa los gramos ya estimados
        self.assertEqual(groq.call_count, 1)                               # una sola llamada

    def test_primer_analisis_usa_vision_con_margen(self):
        from django.conf import settings
        with mock.patch('api.views._groq_chat', return_value=self.JSON_OK) as groq:
            self.api.post('/api/analizar-foto/', {'imagen': 'aGVsbG8='}, format='json')
        payload = groq.call_args[0][0]
        self.assertEqual(payload['model'], settings.GROQ_MODEL)
        self.assertGreaterEqual(payload['max_tokens'], 1500)

    def test_limite_dice_cuantos_segundos(self):
        import requests as rq
        err = rq.HTTPError(response=mock.Mock(status_code=429, headers={'retry-after': '42'}))
        with mock.patch('api.views._groq_chat', side_effect=err):
            r = self.api.post('/api/analizar-foto/', {'imagen': 'aGVsbG8='}, format='json')
        self.assertEqual(r.status_code, 429)
        self.assertIn('42 segundos', r.data['error'])

    def test_respuesta_cortada_da_mensaje_claro(self):
        with mock.patch('api.views._groq_chat', return_value='{"es_comida": tr'):
            r = self.api.post('/api/analizar-foto/', {'imagen': 'aGVsbG8='}, format='json')
        self.assertEqual(r.status_code, 502)
        self.assertIn('Intenta de nuevo', r.data['error'])

    def test_corregir_etiqueta_no_reenvia_la_foto(self):
        from django.conf import settings
        with mock.patch('api.views._groq_chat', return_value='{"nombre": "Yogur", "calorias": 100, "proteina": 5, "carbos": 12, "grasas": 3}') as groq:
            r = self.api.post('/api/analizar-etiqueta/', {'correccion': 'Yogur griego', 'nombre_anterior': 'Yogur'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(groq.call_args[0][0]['model'], settings.GROQ_MODEL_TEXTO)

    def test_respaldo_no_aplica_a_vision(self):
        from django.conf import settings
        from .views import _groq_chat
        lleno = mock.Mock(status_code=429, headers={'retry-after': '60'})
        lleno.raise_for_status = mock.Mock(side_effect=Exception('429'))
        with mock.patch('api.views.requests.post', return_value=lleno) as post:
            with self.assertRaises(Exception):
                _groq_chat({'model': settings.GROQ_MODEL, 'messages': []})
        self.assertEqual(post.call_count, 1)        # no se reintenta con un modelo sin visión


class ContextoBruceTests(Base):
    """Lo que Bruce recibe para no inventar datos."""

    def test_dia_por_dia_y_cargas_comparadas(self):
        from .views import _contexto_semana
        Comida.objects.create(usuario=self.user, nombre='x', calorias=1850, proteina=95, fecha=HOY - timedelta(days=1))
        lunes_pasado = self.sesion(HOY - timedelta(days=8))
        EjercicioLog.objects.create(sesion=lunes_pasado, nombre='Chest press', series=3, reps='10', peso_kg=64)
        ayer = self.sesion(HOY - timedelta(days=1))
        EjercicioLog.objects.create(sesion=ayer, nombre='Chest press', series=3, reps='8', peso_kg=52)
        with en(HOY):
            texto = _contexto_semana(self.user, HOY)
        self.assertIn('lun 21/09: 1850 kcal, 95 g prot', texto)
        self.assertIn('dom 20/09: sin comida registrada', texto)          # no anotó ≠ comió 0
        self.assertIn('Chest press 3x8 52 kg (antes 3x10 64 kg el lun 14/09)', texto)

    def test_cargas_serie_por_serie(self):
        from .views import _contexto_semana
        ayer = self.sesion(HOY - timedelta(days=1))
        EjercicioLog.objects.create(sesion=ayer, nombre='Curl', series=2, reps='12-8', peso_kg=10,
                                    series_detalle=[{'reps': 12, 'peso_kg': 8}, {'reps': 8, 'peso_kg': 10}])
        with en(HOY):
            texto = _contexto_semana(self.user, HOY)
        self.assertIn('Curl series 8kg×12, 10kg×8', texto)


class PlatosAlacenaTests(Base):
    def alimento(self, nombre, kcal, p=0, c=0, g=0):
        return self.api.post('/api/alacena/', {
            'nombre': nombre, 'calorias': kcal, 'proteina': p, 'carbos': c, 'grasas': g,
        }, format='json').data['id']

    def setUp(self):
        super().setUp()
        self.pan = self.alimento('Pan tajado', 80, 3, 14, 1)
        self.jamon = self.alimento('Lonchita', 40, 5, 1, 2)

    def crear_plato(self, ingredientes, nombre='Sándwich'):
        return self.api.post('/api/alacena/', {'nombre': nombre, 'ingredientes': ingredientes}, format='json')

    def test_suma_los_ingredientes_con_sus_porciones(self):
        r = self.crear_plato([{'alimento': self.pan, 'porciones': 2}, {'alimento': self.jamon, 'porciones': 1}])
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(r.data['es_plato'])
        self.assertEqual((r.data['calorias'], r.data['proteina'], r.data['carbos'], r.data['grasas']), (200, 11, 29, 4))
        self.assertEqual(r.data['descripcion'], '2× Pan tajado + 1× Lonchita')
        self.assertEqual([i['nombre'] for i in r.data['ingredientes']], ['Pan tajado', 'Lonchita'])

    def test_ignora_macros_que_mande_la_app(self):
        r = self.api.post('/api/alacena/', {
            'nombre': 'Trampa', 'calorias': 9999, 'ingredientes': [{'alimento': self.pan, 'porciones': 1}],
        }, format='json')
        self.assertEqual(r.data['calorias'], 80)

    def test_se_recalcula_al_editar_un_ingrediente(self):
        plato = self.crear_plato([{'alimento': self.pan, 'porciones': 2}]).data['id']
        self.api.patch(f'/api/alacena/{self.pan}/', {'calorias': 100, 'nombre': 'Pan integral'}, format='json')
        datos = next(a for a in self.api.get('/api/alacena/').data if a['id'] == plato)
        self.assertEqual(datos['calorias'], 200)
        self.assertEqual(datos['descripcion'], '2× Pan integral')

    def test_borrar_un_ingrediente_deja_el_resto(self):
        plato = self.crear_plato([{'alimento': self.pan, 'porciones': 1}, {'alimento': self.jamon, 'porciones': 1}]).data['id']
        self.api.delete(f'/api/alacena/{self.jamon}/')
        datos = next(a for a in self.api.get('/api/alacena/').data if a['id'] == plato)
        self.assertEqual(datos['calorias'], 80)
        self.assertEqual(len(datos['ingredientes']), 1)

    def test_plato_sin_ingredientes_se_borra(self):
        plato = self.crear_plato([{'alimento': self.pan, 'porciones': 1}]).data['id']
        self.api.delete(f'/api/alacena/{self.pan}/')
        self.assertFalse(any(a['id'] == plato for a in self.api.get('/api/alacena/').data))

    def test_editar_el_plato_cambia_ingredientes_y_no_acepta_numeros(self):
        plato = self.crear_plato([{'alimento': self.pan, 'porciones': 1}]).data['id']
        r = self.api.patch(f'/api/alacena/{plato}/', {
            'nombre': 'Sándwich doble', 'calorias': 5,
            'ingredientes': [{'alimento': self.pan, 'porciones': 2}, {'alimento': self.jamon, 'porciones': 2}],
        }, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data['nombre'], r.data['calorias']), ('Sándwich doble', 240))

    def test_validaciones(self):
        otro = User.objects.create_user('beto', 'b@test.com', 'x')
        from .models import AlimentoAlacena
        ajeno = AlimentoAlacena.objects.create(usuario=otro, nombre='Ajeno', calorias=10)
        plato = self.crear_plato([{'alimento': self.pan, 'porciones': 1}]).data['id']
        casos = [
            [],
            [{'alimento': ajeno.id, 'porciones': 1}],
            [{'alimento': plato, 'porciones': 1}],
            [{'alimento': self.pan, 'porciones': 1}, {'alimento': self.pan, 'porciones': 2}],
            [{'alimento': self.pan, 'porciones': 0}],
        ]
        for ingredientes in casos:
            self.assertEqual(self.crear_plato(ingredientes).status_code, 400, ingredientes)
        r = self.api.patch(f'/api/alacena/{self.pan}/', {'ingredientes': [{'alimento': self.jamon, 'porciones': 1}]}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_usar_un_plato_lo_agrega_al_dia(self):
        plato = self.crear_plato([{'alimento': self.pan, 'porciones': 2}, {'alimento': self.jamon, 'porciones': 1}]).data['id']
        r = self.api.post(f'/api/alacena/{plato}/usar/', {'porciones': 1.5}, format='json')
        self.assertEqual((r.data['nombre'], r.data['calorias']), ('Sándwich', 300))

    def test_listar_no_hace_una_consulta_por_plato(self):
        for n in range(5):
            self.crear_plato([{'alimento': self.pan, 'porciones': 1}, {'alimento': self.jamon, 'porciones': 1}], f'Plato {n}')
        with CaptureQueriesContext(connection) as q:
            self.api.get('/api/alacena/')
        self.assertLessEqual(len(q), 4)


class CalidadNutricionalTests(Base):
    def setUp(self):
        super().setUp()
        self.user.meta_calorias = 2000
        self.user.save(update_fields=['meta_calorias'])

    def comida(self, kcal, **campos):
        return Comida.objects.create(usuario=self.user, nombre='x', calorias=kcal, fecha=timezone.localdate(), **campos)

    def calidad(self):
        from .calidad import calidad_dia
        return calidad_dia(list(Comida.objects.filter(usuario=self.user)), self.user)

    def test_sin_comidas_no_hay_puntaje(self):
        self.assertIsNone(self.calidad()['puntaje'])

    def test_comidas_viejas_sin_datos_no_cuentan_como_cero(self):
        self.comida(600)
        c = self.calidad()
        self.assertIsNone(c['puntaje'])
        self.assertTrue(all(x['sin_dato'] for x in c['componentes']))

    def test_dia_nutritivo_vs_dia_de_paquetes_con_las_mismas_calorias(self):
        self.comida(1000, fibra=18, azucar=5, sodio=700, grasa_sat=6, frutas_verduras=4, procesamiento=1)
        bueno = self.calidad()['puntaje']
        Comida.objects.all().delete()
        self.comida(1000, fibra=3, azucar=70, sodio=2200, grasa_sat=25, frutas_verduras=0, procesamiento=3)
        malo = self.calidad()
        self.assertGreaterEqual(bueno, 85)
        self.assertLess(malo['puntaje'], 30)
        self.assertIsNotNone(malo['mejora'])

    def test_es_densidad_no_castiga_la_manana(self):
        # Solo el desayuno (400 kcal) con buena fibra y fruta: ya debe verse bien
        self.comida(400, fibra=6, azucar=0, sodio=200, grasa_sat=2, frutas_verduras=1.5, procesamiento=1)
        self.assertGreaterEqual(self.calidad()['puntaje'], 85)

    def test_hipertension_baja_la_meta_de_sodio(self):
        from .calidad import metas_calidad
        self.assertEqual(metas_calidad(self.user)['sodio'], 2000)
        self.user.lesiones = 'Tengo hipertensión controlada'
        self.assertEqual(metas_calidad(self.user)['sodio'], 1500)

    def test_resumen_incluye_calidad(self):
        self.comida(500, fibra=8, frutas_verduras=2, procesamiento=1)
        r = self.api.get('/api/resumen/')
        self.assertIn('puntaje', r.data['calidad'])
        self.assertIsNotNone(r.data['calidad']['puntaje'])

    def test_rechaza_valores_absurdos(self):
        r = self.api.post('/api/comidas/', {'nombre': 'x', 'calorias': 100, 'sodio': -5}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.api.post('/api/comidas/', {'nombre': 'x', 'calorias': 100, 'procesamiento': 7}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.api.post('/api/comidas/', {'nombre': 'x', 'calorias': 100, 'fibra': 8, 'procesamiento': 1}, format='json')
        self.assertEqual(r.status_code, 201)

    def test_limpia_lo_que_devuelve_la_ia(self):
        from .calidad import limpiar_etiqueta, sumar_nutrientes
        e = limpiar_etiqueta({'nombre': 'G' * 500, 'calorias': '140', 'sodio': 999999, 'fibra': 'mucha',
                              'procesamiento': 9, 'sellos': ['azucares', '<script>'], 'extra': 'x'}, 'etiqueta')
        self.assertEqual(len(e['nombre']), 200)
        self.assertEqual((e['calorias'], e['sodio'], e['fibra'], e['procesamiento']), (140, 20000, None, None))
        self.assertEqual(e['sellos'], ['azucares'])
        self.assertNotIn('extra', e)
        t = sumar_nutrientes([
            {'calorias': 300, 'fibra': 4, 'procesamiento': 1},
            {'calorias': 100, 'fibra': 1, 'azucar': 20, 'procesamiento': 3},
        ])
        self.assertEqual((t['fibra'], t['azucar'], t['sodio'], t['procesamiento']), (5, 20, None, 2))

    def test_platos_y_alacena_llevan_la_calidad(self):
        pan = self.api.post('/api/alacena/', {'nombre': 'Pan', 'calorias': 80, 'fibra': 2, 'sodio': 150, 'procesamiento': 2}, format='json').data['id']
        fruta = self.api.post('/api/alacena/', {'nombre': 'Banano', 'calorias': 100, 'fibra': 3, 'frutas_verduras': 1, 'procesamiento': 1}, format='json').data['id']
        plato = self.api.post('/api/alacena/', {'nombre': 'Desayuno', 'ingredientes': [
            {'alimento': pan, 'porciones': 2}, {'alimento': fruta, 'porciones': 1}]}, format='json').data
        self.assertEqual((plato['fibra'], plato['sodio'], plato['frutas_verduras']), (7, 300, 1))
        self.assertIsNone(plato['azucar'])
        r = self.api.post(f"/api/alacena/{plato['id']}/usar/", {'porciones': 0.5}, format='json')
        self.assertEqual((r.data['fibra'], r.data['sodio'], r.data['frutas_verduras']), (3.5, 150, 0.5))
        self.assertIsNone(r.data['azucar'])
        # Cambia la fibra del pan → el plato se recalcula
        self.api.patch(f'/api/alacena/{pan}/', {'fibra': 4}, format='json')
        datos = next(a for a in self.api.get('/api/alacena/').data if a['id'] == plato['id'])
        self.assertEqual(datos['fibra'], 11)


class RespuestaCortadaTests(Base):
    def resp(self, fin, contenido='{"a": 1}'):
        r = mock.Mock(status_code=200, headers={})
        r.json.return_value = {'choices': [{'finish_reason': fin, 'message': {'content': contenido}}]}
        return r

    def test_reintenta_con_mas_tokens_si_se_corta(self):
        from .views import _groq_chat
        with mock.patch('api.views.requests.post', side_effect=[self.resp('length', '{"a"'), self.resp('stop')]) as post:
            self.assertEqual(_groq_chat({'model': 'x', 'messages': [], 'max_tokens': 1000}), '{"a": 1}')
        self.assertEqual(post.call_args.kwargs['json']['max_tokens'], 1600)

    def test_json_cortado_dos_veces_es_error_no_datos_a_medias(self):
        import json
        from .views import _groq_chat
        with mock.patch('api.views.requests.post', side_effect=[self.resp('length'), self.resp('length')]):
            with self.assertRaises(json.JSONDecodeError):
                _groq_chat({'model': 'x', 'messages': [], 'max_tokens': 1000, 'response_format': {'type': 'json_object'}})


class BruceNutricionistaTests(Base):
    """Fase 4: el plan, el chat y el resumen semanal usan la calidad, no solo los macros."""
    comida_ia = PlanDiaTests.comida_ia

    def setUp(self):
        super().setUp()
        u = self.user
        u.meta_calorias, u.meta_proteina, u.meta_carbos, u.meta_grasas = 2000, 150, 200, 60
        u.save()

    def test_plan_guarda_calidad_validada_y_la_pide_en_el_prompt(self):
        cena = {**self.comida_ia('cena', 'Lentejas con arroz y ensalada', ['lentejas', 'arroz', 'tomate']),
                'fibra': 14, 'azucar': -3, 'sodio': 99999, 'frutas_verduras': '1.5', 'procesamiento': 7}
        Comida.objects.create(usuario=self.user, nombre='desayuno', calorias=500, fecha=HOY,
                              frutas_verduras=1, fibra=4, sodio=400, azucar=10, procesamiento=1)
        prompts = []
        with en(HOY), mock.patch('api.plan.momentos_restantes', return_value=['cena']), \
                mock.patch('api.plan._pedir_a_la_ia', side_effect=lambda p: prompts.append(p) or {'comidas': [cena]}):
            r = self.api.post('/api/plan/', {'fecha': HOY.isoformat()}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        c = r.data['plan']['comidas'][0]
        self.assertEqual((c['fibra'], c['frutas_verduras']), (14, 1.5))
        self.assertIsNone(c['azucar'])                 # negativo: sin dato, no 0
        self.assertEqual(c['sodio'], 20000)            # tope
        self.assertIsNone(c['procesamiento'])          # fuera de 1-3
        self.assertIsNone(c['grasa_sat'])              # no vino: sin dato
        self.assertIn('le faltan 4 porciones', prompts[0])   # compensa lo que falta del día
        self.assertIn('"frutas_verduras"', prompts[0])

    def test_hipertension_baja_el_sodio_del_plan(self):
        from .plan import _perfil
        self.user.lesiones = 'Tengo hipertensión controlada'
        self.user.save()
        with en(HOY):
            texto = _perfil(self.user, HOY)['calidad']
        self.assertIn('1.500 mg', texto)
        self.assertIn('hipertensión', texto)
        self.assertEqual(_perfil(self.user)['calidad'], '')   # sin fecha no consulta nada

    def test_registrar_del_plan_copia_la_calidad_y_la_escala_con_la_foto(self):
        PlanDia.objects.create(usuario=self.user, fecha=HOY, comidas=[
            {'momento': 'cena', 'nombre': 'Lentejas', 'porcion': '1 plato', 'calorias': 500, 'proteina': 30, 'carbos': 60,
             'grasas': 15, 'fibra': 12, 'sodio': 800, 'frutas_verduras': 2, 'procesamiento': 1, 'registrada': False},
            {'momento': 'almuerzo', 'nombre': 'Plan viejo', 'calorias': 500, 'proteina': 30, 'carbos': 60, 'grasas': 15, 'registrada': False},
        ])
        with en(HOY):
            self.api.post('/api/plan/registrar/', {'fecha': HOY.isoformat(), 'indice': 0,
                          'ajuste': {'calorias': 250, 'proteina': 15, 'carbos': 30, 'grasas': 7.5}}, format='json')
            self.api.post('/api/plan/registrar/', {'fecha': HOY.isoformat(), 'indice': 1}, format='json')
        mitad = Comida.objects.get(nombre='Lentejas')
        self.assertEqual((mitad.fibra, mitad.sodio, mitad.frutas_verduras, mitad.procesamiento), (6, 400, 1, 1))
        viejo = Comida.objects.get(nombre='Plan viejo')
        self.assertIsNone(viejo.fibra)                 # planes de antes: sin dato

    def test_chat_registra_calidad_y_devuelve_el_puntaje(self):
        from . import chat_plan
        with en(HOY):
            res, _ = chat_plan.ejecutar(self.user, 'registrar_comida', {
                'nombre': 'Perro caliente y gaseosa', 'calorias': 700, 'proteina': 18, 'carbos': 90, 'grasas': 30,
                'fibra': 2, 'azucar': 40, 'sodio': 1600, 'grasa_sat': 11, 'frutas_verduras': 0, 'procesamiento': 3})
            sin, _ = chat_plan.ejecutar(self.user, 'registrar_comida', {
                'nombre': 'banano', 'calorias': 100, 'proteina': 1, 'carbos': 25, 'grasas': 0, 'procesamiento': 'x'})
        c = Comida.objects.get(nombre='Perro caliente y gaseosa')
        self.assertEqual((c.azucar, c.procesamiento), (40, 3))
        self.assertLess(res['lleva_hoy']['calidad'], 50)
        self.assertTrue(res['lleva_hoy']['consejo_calidad'])
        b = Comida.objects.get(nombre='banano')
        self.assertIsNone(b.procesamiento)
        self.assertIsNone(b.fibra)
        self.assertEqual(sin['lleva_hoy']['calorias'], 800)

    def test_contexto_del_chat_trae_calidad_de_hoy_y_de_la_semana(self):
        from .calidad import calidad_dia, texto_dia
        from .views import _contexto_semana
        for d in (1, 2, 3):
            Comida.objects.create(usuario=self.user, nombre='x', calorias=1800, fecha=HOY - timedelta(days=d),
                                  frutas_verduras=0.5, fibra=8, azucar=20, sodio=1500, grasa_sat=15, procesamiento=2)
        Comida.objects.create(usuario=self.user, nombre='y', calorias=600, fecha=HOY, frutas_verduras=1, sodio=2600)
        with en(HOY):
            semana = _contexto_semana(self.user, HOY)
        self.assertIn('Calidad de la semana:', semana)
        self.assertIn('3 días con datos', semana)
        self.assertIn('Lo más flojo: frutas y verduras (0.5 porc. por día)', semana)
        hoy = texto_dia(calidad_dia(list(Comida.objects.filter(fecha=HOY)), self.user))
        self.assertIn('sodio 2.600 mg (máx. 2.000)', hoy)
        self.assertIn('frutas y verduras 1 de 5 porc.', hoy)
        self.assertIn('sin datos', texto_dia(calidad_dia([Comida(calorias=500)], self.user)))

    def test_consultar_comidas_trae_el_puntaje_por_dia(self):
        from . import chat_plan
        Comida.objects.create(usuario=self.user, nombre='ensalada', calorias=600, fecha=HOY - timedelta(days=1),
                              frutas_verduras=3, fibra=10, azucar=0, sodio=300, grasa_sat=2, procesamiento=1)
        Comida.objects.create(usuario=self.user, nombre='vieja', calorias=600, fecha=HOY - timedelta(days=2))
        with en(HOY):
            res, _ = chat_plan.ejecutar(self.user, 'consultar_comidas', {'desde': str(HOY - timedelta(days=2)), 'hasta': str(HOY)})
        dias = {d['fecha']: d for d in res['dias']}
        self.assertGreaterEqual(dias[str(HOY - timedelta(days=1))]['calidad'], 85)
        self.assertNotIn('calidad', dias[str(HOY - timedelta(days=2))])
        self.assertIn('1 días con datos', res['calidad_periodo'])

    def test_resumen_del_domingo_habla_de_la_calidad(self):
        from datetime import datetime
        from .notificaciones import pendientes
        domingo = HOY + timedelta(days=5)
        for d in range(3):
            Comida.objects.create(usuario=self.user, nombre='x', calorias=2000, fecha=domingo - timedelta(days=d),
                                  frutas_verduras=0, fibra=10, azucar=15, sodio=1800, grasa_sat=12, procesamiento=3)
        ahora = timezone.make_aware(datetime(domingo.year, domingo.month, domingo.day, 19, 5))
        resumen = next(p for p in pendientes(self.user, ahora) if p[0] == 'resumen')
        self.assertIn('Calidad de la semana', resumen[3])
        self.assertIn('frutas y verduras', resumen[3])


class TendenciaCalidadTests(Base):
    """Fase 5: calidad de la semana y de las últimas semanas en Progreso."""

    def setUp(self):
        super().setUp()
        self.user.meta_calorias = 2000
        self.user.save(update_fields=['meta_calorias'])

    def comida(self, fecha, bueno=True):
        datos = (dict(frutas_verduras=4, fibra=20, azucar=5, sodio=900, grasa_sat=8, procesamiento=1) if bueno
                 else dict(frutas_verduras=0, fibra=3, azucar=60, sodio=2500, grasa_sat=30, procesamiento=3))
        return Comida.objects.create(usuario=self.user, nombre='x', calorias=1500, fecha=fecha, **datos)

    def tendencia(self):
        from .calidad import tendencia
        return tendencia(self.user, HOY)

    def test_semana_vacia(self):
        t = self.tendencia()
        self.assertFalse(t['hay_comidas'])
        self.assertIsNone(t['promedio'])
        self.assertEqual(len(t['dias']), 7)
        self.assertEqual([d['futuro'] for d in t['dias']], [False, False, True, True, True, True, True])  # martes
        self.assertEqual(len(t['semanas']), 4)

    def test_habitos_con_dias_cerrados_y_comparacion_con_la_semana_pasada(self):
        lunes = HOY - timedelta(days=1)
        self.comida(lunes, bueno=True)
        self.comida(HOY, bueno=False)                     # hoy va a medias: no cuenta en los hábitos
        self.comida(lunes - timedelta(days=7), bueno=False)
        t = self.tendencia()
        self.assertEqual(t['dias_con_dato'], 2)
        self.assertEqual(t['dias'][0]['nivel'], 'excelente')
        self.assertEqual(t['dias'][1]['nivel'], 'por_mejorar')
        frutas = next(h for h in t['habitos'] if h['clave'] == 'frutas_verduras')
        self.assertEqual((frutas['valor'], frutas['anterior'], frutas['meta']), (4, 0, 5))
        self.assertLess(t['anterior'], t['promedio'])
        self.assertEqual([s['dias_con_dato'] for s in t['semanas']], [0, 0, 1, 2])   # de la más vieja a esta
        # Consejo y "lo mejor" salen de los días cerrados (el lunes fue excelente): nada que corregir
        self.assertIsNone(t['consejo'])
        self.assertTrue(t['fuerte'])

    def test_el_lunes_usa_lo_que_va_de_hoy(self):
        from .calidad import tendencia
        lunes = HOY - timedelta(days=1)
        self.comida(lunes, bueno=True)
        t = tendencia(self.user, lunes)
        self.assertEqual(next(h for h in t['habitos'] if h['clave'] == 'fibra')['valor'], 20)

    def test_progreso_completo_trae_la_calidad(self):
        self.comida(HOY)
        with en(HOY):
            r = self.api.get('/api/progreso-completo/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['calidad']['dias_con_dato'], 1)


class CatalogoTests(Base):
    """Catálogo común de ejercicios: enlaces, músculos y comparación por ejercicio."""

    def test_catalogo_bien_armado(self):
        from . import catalogo
        from .ejercicios import BASE
        dueno = {}
        for e in catalogo.EJERCICIOS.values():
            self.assertIn(e['familia'], catalogo.FAMILIAS, e['id'])
            for m in e['primarios'] + e['secundarios']:
                self.assertIn(m, catalogo.MUSCULOS, e['id'])
            self.assertFalse(set(e['primarios']) & set(e['secundarios']), e['id'])
            self.assertTrue(e['primarios'] or e['grupo'] == 'Cardio', e['id'])
            for texto in [e['nombre'], *e['alias']]:
                clave = catalogo.normalizar(texto)
                # Un mismo texto no puede llevar a dos ejercicios distintos
                self.assertEqual(dueno.setdefault(clave, e['id']), e['id'], clave)
        for nombre, enlace, _, _ in BASE:
            self.assertEqual(catalogo.buscar(nombre), (enlace, 1.0), nombre)

    def test_buscar_nombres_escritos_a_mano(self):
        from .catalogo import POSIBLE, SEGURO, buscar
        seguros = {
            'Remo mancuerna': 'remo-mancuerna', 'Curl bíceps': 'curl-biceps', 'Tríceps polea': 'triceps-polea',
            'Pec fly': 'aperturas-maquina', 'Natación libre': 'natacion', 'Extensión cuádricep': 'extension-cuadriceps',
            'Jalón al pecho agarre MAG': 'jalon-mag', 'Lat pulldown MAG': 'jalon-mag', 'jalom al pecho': 'jalon-pecho',
            'Caminadora 20 min': 'caminadora', 'Sentadilla búlgara': 'sentadilla-bulgara', 'face pulls': 'face-pull',
        }
        for nombre, esperado in seguros.items():
            enlace, confianza = buscar(nombre)
            self.assertEqual(enlace, esperado, nombre)
            self.assertGreaterEqual(confianza, SEGURO, nombre)
        # Parecido pero no igual: se sugiere, no se enlaza solo
        enlace, confianza = buscar('Hip thrust con banda')
        self.assertEqual(enlace, 'hip-thrust')
        self.assertTrue(POSIBLE <= confianza < SEGURO)
        self.assertEqual(buscar('Fútbol')[0], None)

    def test_biblioteca_base_enlazada_con_musculos(self):
        datos = self.api.get('/api/ejercicios/').data
        self.assertTrue(all(e['catalogo'] for e in datos))
        jalon = next(e for e in datos if e['nombre'] == 'Jalón al pecho')
        self.assertEqual((jalon['catalogo'], jalon['musculo']), ('jalon-pecho', 'Espalda'))
        self.assertEqual(jalon['musculos']['primarios'], ['dorsales'])
        self.assertIn('biceps', jalon['musculos']['secundarios'])

    def test_crear_enlazado_propio_o_automatico(self):
        self.api.get('/api/ejercicios/')
        r = self.api.post('/api/ejercicios/', {'nombre': 'Jalón MAG', 'catalogo': 'jalon-mag', 'musculo': 'Brazos'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual((r.data['nombre'], r.data['catalogo'], r.data['musculo']), ('Jalón MAG', 'jalon-mag', 'Espalda'))
        self.assertEqual(r.data['catalogo_nombre'], 'Jalón agarre MAG')
        # Sin decir nada y con un nombre claro: se enlaza solo
        r = self.api.post('/api/ejercicios/', {'nombre': 'Lat pulldown supino'}, format='json')
        self.assertEqual(r.data['catalogo'], 'jalon-supino')
        # Propio: músculos limpios (sin claves inventadas ni repetidas) y grupo derivado
        r = self.api.post('/api/ejercicios/', {'nombre': 'Patada de rana', 'catalogo': '', 'musculos': {
            'primarios': ['gluteos', 'hackeo', 'GLUTEOS'], 'secundarios': ['isquios', 'gluteos']}}, format='json')
        self.assertEqual((r.data['catalogo'], r.data['musculo']), ('', 'Piernas'))
        self.assertEqual(r.data['musculos'], {'primarios': ['gluteos'], 'secundarios': ['isquios']})
        r = self.api.post('/api/ejercicios/', {'nombre': 'Spinning con amigos', 'catalogo': '', 'musculos': {'primarios': ['cardio', 'cuadriceps']}}, format='json')
        self.assertEqual((r.data['musculo'], r.data['musculos']['primarios']), ('Cardio', ['cardio']))
        r = self.api.post('/api/ejercicios/', {'nombre': 'Otro', 'catalogo': 'no-existe'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_cambiar_enlace_actualiza_rutinas_e_historial(self):
        self.api.get('/api/ejercicios/')
        propio = self.api.post('/api/ejercicios/', {'nombre': 'Mi jalón raro', 'catalogo': '',
                                                    'musculos': {'primarios': ['biceps']}}, format='json').data
        self.assertEqual(propio['musculo'], 'Brazos')
        rutina = self.api.post('/api/rutinas/', {'nombre': 'Espalda', 'ejercicios': [{'nombre': 'Mi jalón raro', 'musculo': 'Brazos'}]}, format='json').data
        EjercicioLog.objects.create(sesion=self.sesion(HOY), nombre='Mi jalón raro', reps='10', peso_kg=50)

        r = self.api.patch(f"/api/ejercicios/{propio['id']}/", {'catalogo': 'jalon-mag'}, format='json')
        self.assertEqual((r.data['catalogo'], r.data['musculo']), ('jalon-mag', 'Espalda'))
        self.assertEqual(EjercicioLog.objects.get().catalogo, 'jalon-mag')
        self.assertEqual(Rutina.objects.get(id=rutina['id']).ejercicios[0]['musculo'], 'Espalda')
        # Volver a propio: el historial deja de contar como jalón MAG
        r = self.api.patch(f"/api/ejercicios/{propio['id']}/", {'catalogo': '', 'musculos': {'primarios': ['dorsales']}}, format='json')
        self.assertEqual((r.data['catalogo'], r.data['musculos']['primarios']), ('', ['dorsales']))
        self.assertEqual(EjercicioLog.objects.get().catalogo, '')
        # Músculos sueltos a uno enlazado no cuentan: manda el catálogo
        self.api.patch(f"/api/ejercicios/{propio['id']}/", {'catalogo': 'jalon-pecho'}, format='json')
        r = self.api.patch(f"/api/ejercicios/{propio['id']}/", {'musculos': {'primarios': ['pantorrillas']}}, format='json')
        self.assertEqual(r.data['musculos']['primarios'], ['dorsales'])

    def test_guardar_sesion_enlaza_cada_ejercicio(self):
        self.api.get('/api/ejercicios/')
        self.api.post('/api/ejercicios/', {'nombre': 'Jalón MAG', 'catalogo': 'jalon-mag'}, format='json')
        r = self.api.post('/api/sesiones/registrar/', {'fecha': '2026-09-22', 'ejercicios': [
            {'nombre': 'jalón mag', 'peso_kg': 55},          # de la biblioteca (lo que decidió la persona)
            {'nombre': 'Remo mancuerna', 'peso_kg': 20},     # solo en una rutina vieja: parecido seguro
            {'nombre': 'Fútbol', 'reps': '60 min'},          # nada parecido: queda sin enlace
        ]}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        enlaces = dict(EjercicioLog.objects.values_list('nombre', 'catalogo'))
        self.assertEqual(enlaces, {'jalón mag': 'jalon-mag', 'Remo mancuerna': 'remo-mancuerna', 'Fútbol': ''})

    def test_catalogo_para_la_app(self):
        r = self.api.get('/api/ejercicios/catalogo/')
        self.assertEqual(r.status_code, 200)
        self.assertGreater(len(r.data['ejercicios']), 100)
        self.assertEqual(len(r.data['musculos']), 21)
        self.assertTrue(r.data['version'])
        self.assertIn('no-cache', r['Cache-Control'])
        # Con la misma versión: 304 sin cuerpo (también si el proxy la marcó débil)
        r2 = self.api.get('/api/ejercicios/catalogo/', HTTP_IF_NONE_MATCH=f'W/{r["ETag"]}')
        self.assertEqual(r2.status_code, 304)
        self.assertFalse(r2.content)
        self.assertEqual(self.api.get('/api/ejercicios/catalogo/', HTTP_IF_NONE_MATCH='"vieja"').status_code, 200)
        self.assertEqual(APIClient().get('/api/ejercicios/catalogo/').status_code, 401)

    def test_detectar_musculos_con_ia(self):
        with mock.patch('api.ejercicios._pedir_musculos_ia', return_value={
                'primarios': ['gluteos', 'inventado'], 'secundarios': ['isquios', 'lumbar', 'a', 'b']}) as ia:
            r = self.api.post('/api/ejercicios/musculos/', {'nombre': 'Patada "de\nrana"'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data, {'primarios': ['gluteos'], 'secundarios': ['isquios', 'lumbar']})
        self.assertEqual(ia.call_args[0][0], 'Patada de rana')   # sin comillas ni saltos dentro del prompt
        self.assertEqual(self.api.post('/api/ejercicios/musculos/', {'nombre': 'ab'}, format='json').status_code, 400)

    def test_detectar_musculos_tiene_limite_diario(self):
        with mock.patch('api.ejercicios.LIMITE_IA_DIA', 2), \
             mock.patch('api.ejercicios._pedir_musculos_ia', return_value={'primarios': ['pecho']}) as ia:
            codigos = [self.api.post('/api/ejercicios/musculos/', {'nombre': f'Press raro {i}'}, format='json').status_code for i in range(3)]
        self.assertEqual(codigos, [200, 200, 429])
        self.assertEqual(ia.call_count, 2)
        from .models import UsoIA
        self.assertEqual(UsoIA.objects.get(usuario=self.user, tipo='musculos').cantidad, 2)   # el rechazado no cuenta

    def test_rutina_de_bruce_enlaza_lo_nuevo(self):
        ia = {'rutinas': [{'clave': 'A', 'nombre': 'Torso', 'emoji': '💪', 'ejercicios': [
                  {'nombre': 'Remo invertido', 'musculo': 'Espalda', 'series': 3, 'reps': '10'},
                  {'nombre': 'Burpee con salto raro', 'musculo': 'Cardio', 'series': 3, 'reps': '10'}]}],
              'semana': {'0': 'A'}, 'explicacion': ''}
        with mock.patch('api.rutinas._pedir_rutina_ia', return_value=ia):
            self.api.post('/api/rutinas/generar/', {'dias': [0], 'minutos': 45, 'lugar': 'gym', 'nivel': 'principiante'}, format='json')
        from .models import EjercicioPersonalizado
        nuevos = dict(EjercicioPersonalizado.objects.filter(usuario=self.user, custom=True).values_list('nombre', 'catalogo'))
        self.assertEqual(nuevos, {'Remo invertido': 'remo-invertido', 'Burpee con salto raro': ''})

    def test_comando_enlaza_bibliotecas_e_historial(self):
        from django.core.management import call_command
        from io import StringIO
        from .models import EjercicioPersonalizado
        # Una biblioteca de antes del catálogo: nada enlazado
        for nombre, grupo in (('Jalón al pecho', 'Espalda'), ('Jalón MAG', 'Espalda'), ('Mi invento', 'Personalizado')):
            EjercicioPersonalizado.objects.create(usuario=self.user, nombre=nombre, musculo=grupo)
        self.user.biblioteca_creada = True
        self.user.save(update_fields=['biblioteca_creada'])
        EjercicioLog.objects.create(sesion=self.sesion(HOY), nombre='Jalón MAG', reps='10', peso_kg=50)

        salida = StringIO()
        call_command('enlazar_ejercicios', stdout=salida)            # solo el reporte
        self.assertIn('Mi invento → queda propio', salida.getvalue())
        self.assertFalse(EjercicioPersonalizado.objects.exclude(catalogo='').exists())

        respuesta_ia = {'Mi invento': {'catalogo': '', 'musculos': {'primarios': ['gluteos'], 'secundarios': []}}}
        with mock.patch('api.management.commands.enlazar_ejercicios._pedir_ia', return_value=respuesta_ia):
            call_command('enlazar_ejercicios', '--ia', '--aplicar', stdout=StringIO())
        final = {e.nombre: (e.catalogo, e.musculo, e.musculos) for e in EjercicioPersonalizado.objects.all()}
        self.assertEqual(final['Jalón al pecho'][0], 'jalon-pecho')
        self.assertEqual(final['Jalón MAG'][0], 'jalon-mag')
        self.assertEqual(final['Mi invento'], ('', 'Piernas', {'primarios': ['gluteos'], 'secundarios': []}))
        self.assertEqual(EjercicioLog.objects.get().catalogo, 'jalon-mag')


class MapaMuscularTests(Base):
    def test_series_por_musculo(self):
        from .mapa import series_por_musculo
        from .models import EjercicioPersonalizado
        EjercicioPersonalizado.objects.create(usuario=self.user, nombre='Mi patada', musculo='Piernas',
                                              musculos={'primarios': ['gluteos'], 'secundarios': ['isquios']})
        lunes = self.sesion(HOY)
        # Enlazado al catálogo, con detalle por serie: cuentan las series hechas (3), no las planeadas
        EjercicioLog.objects.create(sesion=lunes, nombre='Press banca', catalogo='press-banca-plano', series=4, reps='8',
                                    series_detalle=[{'reps': 8, 'peso_kg': 60}] * 3)
        # Propio: los músculos salen de la biblioteca (sin importar mayúsculas)
        EjercicioLog.objects.create(sesion=lunes, nombre='mi patada', series=4, reps='12')
        EjercicioLog.objects.create(sesion=lunes, nombre='Caminadora', catalogo='caminadora', series=1, reps='20 min')
        EjercicioLog.objects.create(sesion=lunes, nombre='Algo sin músculos', series=3, reps='10')
        # Fuera del rango: no cuenta
        EjercicioLog.objects.create(sesion=self.sesion(HOY - timedelta(days=8)), nombre='Jalón', catalogo='jalon-mag', series=4, reps='10')

        datos = series_por_musculo(self.user, HOY - timedelta(days=6), HOY)
        self.assertEqual(datos['musculos'], {'pecho': 3, 'pecho_superior': 1.5, 'triceps': 1.5, 'deltoide_anterior': 1.5,
                                             'gluteos': 4, 'isquios': 2})
        self.assertEqual(datos['cardio'], 1)

    def test_musculos_divididos(self):
        """El pecho, la espalda alta, el glúteo y la pantorrilla van por partes:
        el press inclinado carga el pecho superior y el plano el medio."""
        from . import catalogo
        E = catalogo.EJERCICIOS
        self.assertEqual(E['press-banca-inclinado']['primarios'], ['pecho_superior'])
        self.assertEqual(E['press-banca-plano']['primarios'], ['pecho'])
        self.assertIn('pecho_superior', E['press-banca-plano']['secundarios'])
        self.assertEqual(E['press-banca-inclinado']['grupo'], 'Pecho')
        self.assertIn('espalda_alta', E['remo-barra']['primarios'])
        self.assertNotIn('trapecio', E['jalon-pecho']['primarios'] + E['jalon-pecho']['secundarios'])
        self.assertEqual(E['pantorrilla-sentado']['primarios'], ['soleo'])
        self.assertEqual(E['abductores-maquina']['primarios'], ['gluteo_medio'])
        self.assertEqual(catalogo.buscar('low to high cable fly'), ('cruce-poleas-bajo', 1.0))
        # La IA que clasifica ejercicios propios sabe qué es cada parte
        self.assertIn('pecho_superior (parte alta del pecho', catalogo.claves_para_ia())
        self.assertTrue(catalogo.claves_para_ia().endswith('cardio'))

    def test_bruce_ve_el_mapa(self):
        from .views import _contexto_semana
        EjercicioLog.objects.create(sesion=self.sesion(HOY), nombre='Jalón', catalogo='jalon-mag', series=4, reps='10')
        with mock.patch('api.views.timezone.localdate', return_value=HOY):
            texto = _contexto_semana(self.user, HOY)
        self.assertIn('Mapa muscular (últimos 7 días', texto)
        self.assertIn('dorsales 4, bíceps 2', texto)
        self.assertIn('sin trabajar: pecho', texto)
        self.assertNotIn('dorsales,', texto.split('sin trabajar:')[1])


class TecnicaEjerciciosTests(Base):
    """La ficha de cada ejercicio: cómo se hace, en la biblioteca y en el chat de Bruce."""

    def test_cada_ejercicio_del_catalogo_tiene_su_ficha(self):
        from . import catalogo, tecnica
        self.assertEqual(set(tecnica.FAMILIAS), set(catalogo.FAMILIAS))
        self.assertTrue(set(tecnica.EJERCICIOS) <= set(catalogo.EJERCICIOS))   # sin variantes huérfanas
        for id_, t in tecnica.TECNICAS.items():
            self.assertTrue(3 <= len(t['pasos']) <= 5, id_)
            self.assertTrue(1 <= len(t['errores']) <= 3, id_)
            self.assertTrue(t['seguridad'], id_)
            for texto in [*t['pasos'], *t['errores'], t['seguridad']]:
                self.assertLessEqual(len(texto), 120, (id_, texto))
        # Los pasos sueltos que cambia una variante reemplazan, no se suman
        self.assertEqual(len(tecnica.tecnica_de('press-banca-inclinado')['pasos']), 4)
        self.assertIn('30–45°', tecnica.tecnica_de('press-banca-inclinado')['pasos'][0])

    def test_endpoint_con_version(self):
        r = self.api.get('/api/ejercicios/tecnica/')
        self.assertEqual(r.status_code, 200)
        self.assertIn('sentadilla-bulgara', r.data['ejercicios'])
        self.assertIn('no-cache', r['Cache-Control'])
        r2 = self.api.get('/api/ejercicios/tecnica/', HTTP_IF_NONE_MATCH=r['ETag'])
        self.assertEqual(r2.status_code, 304)
        self.assertEqual(APIClient().get('/api/ejercicios/tecnica/').status_code, 401)

    def test_reconoce_cuando_preguntan_como_se_hace(self):
        from .tecnica import ejercicio_pedido
        self.assertEqual(ejercicio_pedido('¿Cómo se hace el peso muerto rumano?'), 'peso-muerto-rumano')  # la frase más larga
        self.assertEqual(ejercicio_pedido('como hago una sentadilla bulgara'), 'sentadilla-bulgara')
        self.assertEqual(ejercicio_pedido('qué músculos trabaja el hip thrust'), 'hip-thrust')
        self.assertEqual(ejercicio_pedido('cómo hago remo'), 'remo-mancuerna')        # por la familia
        self.assertIsNone(ejercicio_pedido('hice sentadilla hoy, me fue bien'))      # no pregunta cómo
        self.assertIsNone(ejercicio_pedido('cómo hago para bajar de peso'))
        self.assertIsNone(ejercicio_pedido('cómo hago para correr más'))              # el cardio no lleva ficha

    def test_bruce_muestra_la_ficha(self):
        from .models import SesionChat
        chat = SesionChat.objects.create(usuario=self.user)
        with en(HOY), mock.patch('api.views._groq_mensaje', return_value={'content': 'Pecho afuera y codos a 45°.'}) as ia:
            r = self.api.post(f'/api/chat/{chat.id}/mensaje/', {'mensaje': '¿cómo se hace el press banca?'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['mensaje_bruce']['acciones'],
                         [{'tipo': 'ejercicio', 'id': 'press-banca-plano', 'nombre': 'Press banca plano'}])
        sistema = ia.call_args.args[0]['messages'][0]['content']
        self.assertIn('FICHA QUE VE DEBAJO DE TU MENSAJE: Press banca plano', sistema)
        # En la charla siguiente Bruce sabe que ya la mostró, y sin pregunta de técnica no hay ficha
        with en(HOY), mock.patch('api.views._groq_mensaje', return_value={'content': 'De nada.'}) as ia:
            r = self.api.post(f'/api/chat/{chat.id}/mensaje/', {'mensaje': 'gracias'}, format='json')
        self.assertEqual(r.data['mensaje_bruce']['acciones'], [])
        historial = [m['content'] for m in ia.call_args.args[0]['messages']]
        self.assertIn('[Le mostré la ficha de Press banca plano]', historial[-2])
        self.assertNotIn('FICHA QUE VE', historial[0])

    def test_si_falla_la_ia_igual_llega_la_ficha(self):
        from .chat_plan import resumen
        self.assertIn('cómo se hace Remo con mancuerna', resumen([{'tipo': 'ejercicio', 'id': 'remo-mancuerna', 'nombre': 'Remo con mancuerna'}]))


class AmigosTests(Base):
    """Amigos: código personal, solicitudes, permisos y nada de datos personales."""

    def setUp(self):
        super().setUp()
        self.beto = User.objects.create_user('beto', 'beto@test.com', 'x', first_name='Beto', last_name='Ríos', sexo='M')
        self.api_beto = APIClient()
        self.api_beto.force_authenticate(self.beto)

    def codigo(self, api):
        return api.get('/api/amigos/').data['codigo']

    def hacer_amigos(self):
        r = self.api.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api_beto)}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.api_beto.post(f'/api/amigos/{r.data["id"]}/aceptar/').status_code, 200)
        return r.data['id']

    def test_codigo_y_solicitud(self):
        codigo = self.codigo(self.api_beto)
        self.assertEqual(len(codigo), 8)
        self.assertEqual(self.codigo(self.api_beto), codigo)   # no cambia solo
        # Se acepta con minúsculas y guiones, como se dicta por WhatsApp
        r = self.api.post('/api/amigos/agregar/', {'codigo': f'{codigo[:4].lower()}-{codigo[4:]}'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['nombre'], 'Beto R.')
        self.assertNotIn('email', str(r.data))
        datos = self.api_beto.get('/api/amigos/').data
        self.assertEqual([s['nombre'] for s in datos['recibidas']], ['Ana'])
        self.assertEqual(datos['amigos'], [])
        # Repetir no duplica; el propio código no sirve
        self.assertEqual(self.api.post('/api/amigos/agregar/', {'codigo': codigo}, format='json').status_code, 409)
        self.assertEqual(self.api.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api)}, format='json').status_code, 400)

    def test_agregar_a_quien_ya_te_escribio_es_aceptar(self):
        self.api.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api_beto)}, format='json')
        r = self.api_beto.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api)}, format='json')
        self.assertEqual(r.data['estado'], 'amigos')
        self.assertEqual(len(self.api.get('/api/amigos/').data['amigos']), 1)

    def test_solo_el_receptor_acepta_y_el_perfil_exige_amistad(self):
        r = self.api.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api_beto)}, format='json')
        pk = r.data['id']
        self.assertEqual(self.api.post(f'/api/amigos/{pk}/aceptar/').status_code, 403)
        self.assertEqual(self.api.get(f'/api/amigos/{pk}/').status_code, 404)   # pendiente: aún no ve nada
        # Un tercero no ve ni toca la amistad de otros
        caro = User.objects.create_user('caro', 'caro@test.com', 'x', first_name='Caro')
        api_caro = APIClient()
        api_caro.force_authenticate(caro)
        self.api_beto.post(f'/api/amigos/{pk}/aceptar/')
        self.assertEqual(api_caro.get(f'/api/amigos/{pk}/').status_code, 404)
        self.assertEqual(api_caro.delete(f'/api/amigos/{pk}/').status_code, 404)
        self.assertEqual(api_caro.post(f'/api/amigos/{pk}/choque/').status_code, 404)
        self.assertEqual(self.api.get(f'/api/amigos/{pk}/').status_code, 200)

    def test_el_perfil_solo_trae_lo_que_comparte(self):
        pk = self.hacer_amigos()
        p = self.api.get(f'/api/amigos/{pk}/').data
        for clave in ('racha', 'logros', 'mapa', 'marcas'):
            self.assertIn(clave, p)
        self.assertNotIn('calidad', p)   # apagada por defecto
        # Solo estas claves: nada de correo, peso, calorías ni metas
        self.assertLessEqual(set(p), {'id', 'nombre', 'avatar', 'amigos_desde', 'comparte', 'choque_enviado', 'choque_recibido',
                                      'racha', 'logros', 'mapa', 'marcas', 'calidad'})
        self.assertEqual(set(p['mapa']), {'musculos', 'cardio', 'sexo'})
        self.assertNotIn('@', str(p))
        r = self.api_beto.patch('/api/amigos/compartir/', {'mapa': False, 'calidad': True}, format='json')
        self.assertEqual(r.data['compartir']['mapa'], False)
        p = self.api.get(f'/api/amigos/{pk}/').data
        self.assertNotIn('mapa', p)
        self.assertIn('calidad', p)
        # Solo claves conocidas y booleanas
        self.assertEqual(self.api_beto.patch('/api/amigos/compartir/', {'peso': True}, format='json').status_code, 400)
        self.assertEqual(self.api_beto.patch('/api/amigos/compartir/', {'mapa': 'si'}, format='json').status_code, 400)

    def test_logro_de_peso_no_se_comparte(self):
        from .models import LogroUsuario
        pk = self.hacer_amigos()
        ahora = timezone.now()
        LogroUsuario.objects.create(usuario=self.beto, clave='peso', nivel=2, desbloqueado_en=ahora)
        LogroUsuario.objects.create(usuario=self.beto, clave='sesiones', nivel=2, desbloqueado_en=ahora)
        logros = self.api.get(f'/api/amigos/{pk}/').data['logros']
        self.assertEqual([l['clave'] for l in logros], ['sesiones'])
        self.assertEqual(logros[0]['descripcion'], '10 sesiones completadas')

    def test_marcas_en_comun(self):
        pk = self.hacer_amigos()

        def log(user, catalogo, peso, detalle=()):
            s = SesionGym.objects.create(usuario=user, fecha=HOY, rutina='A', completada=True)
            EjercicioLog.objects.create(sesion=s, nombre=catalogo, catalogo=catalogo, series=3, reps='10',
                                        peso_kg=peso, series_detalle=list(detalle))
        log(self.user, 'press-banca-plano', 50, [{'reps': 10, 'peso_kg': 45}, {'reps': 6, 'peso_kg': 50}])
        log(self.beto, 'press-banca-plano', 70)
        log(self.user, 'sentadilla', 60)                 # solo ella: no sale
        log(self.user, 'jalon-pecho', 40)                      # misma familia, otra variante
        log(self.beto, 'jalon-neutro', 45)
        marcas = {m['catalogo']: m for m in self.api.get(f'/api/amigos/{pk}/').data['marcas']}
        self.assertEqual(marcas['press-banca-plano']['yo'], {'peso': 50.0, 'reps': 6})
        self.assertEqual(marcas['press-banca-plano']['amigo'], {'peso': 70.0, 'reps': 10})
        self.assertNotIn('sentadilla', marcas)
        self.assertTrue(marcas['press-banca-plano']['misma'])
        familia = marcas.get('jalon-neutro')
        self.assertIsNotNone(familia, marcas.keys())
        self.assertFalse(familia['misma'])   # otra variante: se muestran juntas, sin ganador
        self.assertEqual(familia['yo']['variante'], 'Jalón al pecho')
        # Misma familia pero otro equipo (barra contra mancuernas) no se compara
        log(self.user, 'press-mancuernas-inclinado', 30)
        log(self.beto, 'press-banca-inclinado', 80)
        marcas = {m['catalogo']: m for m in self.api.get(f'/api/amigos/{pk}/').data['marcas']}
        self.assertNotIn('press-banca-inclinado', marcas)

    def test_choque_uno_por_dia(self):
        pk = self.hacer_amigos()
        self.assertEqual(self.api.post(f'/api/amigos/{pk}/choque/').status_code, 201)
        self.assertEqual(self.api.post(f'/api/amigos/{pk}/choque/').status_code, 409)
        amigo = self.api_beto.get('/api/amigos/').data['amigos'][0]
        self.assertTrue(amigo['choque_recibido'])

    def test_bloquear_impide_volver_a_escribir(self):
        r = self.api.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api_beto)}, format='json')
        self.assertEqual(self.api_beto.post(f'/api/amigos/{r.data["id"]}/bloquear/').status_code, 200)
        # Para Ana el bloqueo se ve igual que un código que no existe
        r = self.api.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api_beto)}, format='json')
        self.assertEqual(r.status_code, 404)
        bloqueos = self.api_beto.get('/api/amigos/').data['bloqueados']
        self.assertEqual([b['nombre'] for b in bloqueos], ['Ana'])
        self.assertEqual(self.api_beto.delete(f'/api/amigos/bloqueos/{bloqueos[0]["id"]}/').status_code, 204)
        r = self.api.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api_beto)}, format='json')
        self.assertEqual(r.status_code, 201)

    def test_codigo_nuevo_invalida_el_anterior_y_hay_limite_de_intentos(self):
        viejo = self.codigo(self.api_beto)
        nuevo = self.api_beto.post('/api/amigos/codigo/').data['codigo']
        self.assertNotEqual(viejo, nuevo)
        self.assertEqual(self.api.post('/api/amigos/agregar/', {'codigo': viejo}, format='json').status_code, 404)
        from . import amigos
        for _ in range(amigos.INTENTOS_DIA):
            self.api.post('/api/amigos/agregar/', {'codigo': 'ZZZZZZZZ'}, format='json')
        self.assertEqual(self.api.post('/api/amigos/agregar/', {'codigo': nuevo}, format='json').status_code, 429)

    def test_solicitudes_cruzadas_no_duplican(self):
        from django.db import IntegrityError, transaction
        from .models import Amistad
        Amistad.objects.create(solicitante=self.beto, receptor=self.user)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Amistad.objects.create(solicitante=self.user, receptor=self.beto)   # la pareja es una sola
        r = self.api.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api_beto)}, format='json')
        self.assertEqual(r.data['estado'], 'amigos')
        self.assertEqual(len(self.api_beto.get('/api/amigos/').data['amigos']), 1)

    def test_aceptar_lo_que_ya_cancelaron_da_404(self):
        r = self.api.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api_beto)}, format='json')
        self.assertEqual(self.api.delete(f'/api/amigos/{r.data["id"]}/').status_code, 204)
        self.assertEqual(self.api_beto.post(f'/api/amigos/{r.data["id"]}/aceptar/').status_code, 404)

    def test_quien_bloqueo_sabe_que_bloqueo(self):
        r = self.api.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api_beto)}, format='json')
        b = self.api_beto.post(f'/api/amigos/{r.data["id"]}/bloquear/').data
        self.assertIn('bloqueo', b)
        r = self.api_beto.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api)}, format='json')
        self.assertEqual(r.status_code, 409)
        self.assertIn('bloqueado', r.data['error'])

    def test_bloquear_un_amigo_quita_el_perfil(self):
        pk = self.hacer_amigos()
        self.assertEqual(self.api.post(f'/api/amigos/{pk}/bloquear/').status_code, 200)
        self.assertEqual(self.api_beto.get(f'/api/amigos/{pk}/').status_code, 404)
        self.assertEqual(self.api_beto.get('/api/amigos/').data['amigos'], [])

    def test_cuenta_desactivada_desaparece(self):
        pk = self.hacer_amigos()
        self.beto.is_active = False
        self.beto.save()
        self.assertEqual(self.api.get('/api/amigos/').data['amigos'], [])
        self.assertEqual(self.api.get(f'/api/amigos/{pk}/').status_code, 404)

    def test_logros_de_comida_solo_con_la_calidad(self):
        from .models import LogroUsuario
        pk = self.hacer_amigos()
        LogroUsuario.objects.create(usuario=self.beto, clave='calorias', nivel=1, desbloqueado_en=timezone.now())
        self.assertEqual(self.api.get(f'/api/amigos/{pk}/').data['logros'], [])
        self.api_beto.patch('/api/amigos/compartir/', {'calidad': True}, format='json')
        self.assertEqual([l['clave'] for l in self.api.get(f'/api/amigos/{pk}/').data['logros']], ['calorias'])

    def test_racha_apagada_y_pendientes(self):
        pk = self.hacer_amigos()
        self.api_beto.patch('/api/amigos/compartir/', {'racha': False}, format='json')
        self.assertIsNone(self.api.get('/api/amigos/').data['amigos'][0]['entrenos_semana'])
        self.assertNotIn('racha', self.api.get(f'/api/amigos/{pk}/').data)
        self.assertEqual(self.api_beto.patch('/api/amigos/compartir/', {}, format='json').status_code, 400)
        self.assertEqual(self.api_beto.patch('/api/amigos/compartir/', [1], format='json').status_code, 400)
        caro = User.objects.create_user('caro', 'caro@test.com', 'x', first_name='Caro')
        api_caro = APIClient()
        api_caro.force_authenticate(caro)
        api_caro.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api)}, format='json')
        self.api_beto.post(f'/api/amigos/{pk}/choque/')
        self.assertEqual(self.api.get('/api/amigos/pendientes/').data, {'solicitudes': 1, 'choques': 1})

    def test_resumen_sin_consultas_por_amigo(self):
        self.hacer_amigos()
        for i in range(4):
            otro = User.objects.create_user(f'u{i}', f'u{i}@test.com', 'x', first_name=f'U{i}')
            api = APIClient()
            api.force_authenticate(otro)
            r = api.post('/api/amigos/agregar/', {'codigo': self.codigo(self.api)}, format='json')
            self.api.post(f'/api/amigos/{r.data["id"]}/aceptar/')
        self.codigo(self.api)
        with CaptureQueriesContext(connection) as q:
            r = self.api.get('/api/amigos/')
        self.assertEqual(len(r.data['amigos']), 5)
        self.assertLessEqual(len(q), 8, [c['sql'] for c in q])

    def test_amigos_desde_en_hora_local(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from .models import Amistad
        pk = self.hacer_amigos()
        # 30 de noviembre, 20:00 en Bogotá = 1 de diciembre en UTC
        Amistad.objects.filter(pk=pk).update(aceptada_en=datetime(2026, 12, 1, 1, 0, tzinfo=ZoneInfo('UTC')))
        self.assertEqual(self.api.get(f'/api/amigos/{pk}/').data['amigos_desde'], '2026-11-30')

    def test_aviso_respeta_ajustes_y_silencio(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from . import amigos
        bogota = ZoneInfo('America/Bogota')
        with mock.patch('api.notificaciones.enviar_a_usuario') as enviar:
            with mock.patch('django.utils.timezone.localtime', return_value=datetime(2026, 9, 22, 23, 0, tzinfo=bogota)):
                amigos.enviar_aviso(self.beto.id, 'amigos-choque', 't', 'c', 'k')   # 23:00: silencio
            enviar.assert_not_called()
            with mock.patch('django.utils.timezone.localtime', return_value=datetime(2026, 9, 22, 12, 0, tzinfo=bogota)):
                amigos.enviar_aviso(self.beto.id, 'amigos-choque', 't', 'c', 'k')
                self.assertEqual(enviar.call_count, 1)
                self.beto.ajustes_notif = {'amigos': {'activo': False}}
                self.beto.save()
                amigos.enviar_aviso(self.beto.id, 'amigos-choque', 't', 'c', 'k')
                self.assertEqual(enviar.call_count, 1)   # apagado


class EntrenoChatTests(Base):
    """Bruce registra en el gym lo que se hizo en una sesión que cambia cada vez (Terapia X-Move)."""

    def setUp(self):
        super().setUp()
        from .models import SesionChat
        self.chat = SesionChat.objects.create(usuario=self.user)
        self.rutina = Rutina.objects.create(usuario=self.user, nombre='Terapia X-Move', emoji='🧘', ejercicios=[
            {'nombre': 'Caminadora', 'musculo': 'Cardio', 'series': 1, 'reps': '10 min', 'peso': '—'},
        ])
        Rutina.objects.create(usuario=self.user, nombre='Pierna', ejercicios=[])

    herramienta = ChatPlanTests.herramienta

    def enviar(self, args, texto='hoy en xmove hice esto', respuesta='Listo, quedó tu Terapia X-Move.'):
        ia = iter([self.herramienta('registrar_entreno', args), {'content': respuesta}])
        with en(HOY), mock.patch('api.views._groq_mensaje', side_effect=lambda payload: next(ia)):
            return self.api.post(f'/api/chat/{self.chat.id}/mensaje/', {'mensaje': texto}, format='json')

    EJERCICIOS = [
        {'nombre': 'Sentadilla búlgara', 'series': 3, 'reps': '12', 'peso_kg': 8},
        {'nombre': 'Puente de glúteo', 'series': 3, 'reps': '15'},
        {'nombre': 'Banda lateral', 'reps': '20', 'notas': 'banda roja'},
    ]

    def test_registra_la_sesion_a_la_medida_sin_tocar_la_rutina_base(self):
        r = self.enviar({'rutina': 'terapia xmove', 'dia': 'hoy', 'ejercicios': self.EJERCICIOS})
        self.assertEqual(r.status_code, 201, r.data)
        accion = r.data['mensaje_bruce']['acciones'][0]
        self.assertEqual((accion['tipo'], accion['rutina'], accion['dia']), ('entreno_registrado', 'Terapia X-Move', 'hoy'))
        self.assertNotIn('antes', accion)   # lo de deshacer no sale del servidor
        s = SesionGym.objects.get(usuario=self.user, fecha=HOY, rutina_ref=self.rutina)
        self.assertTrue(s.completada and s.rutina_snapshot['medida'])
        self.assertEqual([e['nombre'] for e in s.rutina_snapshot['ejercicios']], ['Sentadilla búlgara', 'Puente de glúteo', 'Banda lateral'])
        logs = {e.nombre: e for e in s.ejercicios.all()}
        self.assertEqual((logs['Sentadilla búlgara'].peso_kg, logs['Sentadilla búlgara'].series), (8, 3))
        self.assertEqual(logs['Banda lateral'].series, 1)
        self.assertEqual(logs['Banda lateral'].notas, 'banda roja')
        # Cada registro se une a su ejercicio de la lista por uid
        uids = {e['nombre']: e['uid'] for e in s.rutina_snapshot['ejercicios']}
        self.assertTrue(all(logs[n].ejercicio_uid == u for n, u in uids.items()))
        self.rutina.refresh_from_db()
        self.assertEqual([e['nombre'] for e in self.rutina.ejercicios], ['Caminadora'])

    def test_guardar_desde_gym_conserva_la_lista_a_la_medida(self):
        self.enviar({'rutina': 'Terapia X-Move', 'dia': 'hoy', 'ejercicios': self.EJERCICIOS[:1]})
        uid = SesionGym.objects.get(rutina_ref=self.rutina).rutina_snapshot['ejercicios'][0]['uid']
        with en(HOY):
            r = self.api.post('/api/sesiones/registrar/', {
                'fecha': HOY.isoformat(), 'rutina_ref': self.rutina.id,
                'ejercicios': [{'nombre': 'Sentadilla búlgara', 'series': 3, 'reps': '12', 'peso_kg': 10, 'uid': uid}],
            }, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        s = SesionGym.objects.get(rutina_ref=self.rutina)
        self.assertEqual(s.rutina_snapshot['ejercicios'][0]['nombre'], 'Sentadilla búlgara')
        self.assertEqual(s.ejercicios.get().peso_kg, 10)

    def test_los_musculos_que_dice_bruce_pintan_el_mapa(self):
        from . import mapa
        raro = {'nombre': 'Subir al cajón a una pierna con mancuernas', 'series': 3, 'reps': '10', 'peso_kg': 15.9,
                'musculos': ['cuadriceps', 'gluteos', 'inventado'], 'musculos_secundarios': 'gluteo medio'}
        estirar = {'nombre': 'Estiramiento de isquios', 'musculos': None}
        r = self.enviar({'rutina': 'Terapia X-Move', 'dia': 'hoy', 'ejercicios': [raro, estirar]})
        self.assertEqual(r.status_code, 201, r.data)
        s = SesionGym.objects.get(rutina_ref=self.rutina)
        log = s.ejercicios.get(nombre__startswith='Subir')
        self.assertEqual(log.musculos, {'primarios': ['cuadriceps', 'gluteos'], 'secundarios': ['gluteo_medio']})
        self.assertEqual(log.musculo, 'Piernas')
        self.assertEqual(s.rutina_snapshot['ejercicios'][0]['musculos'], log.musculos)
        datos = mapa.series_por_musculo(self.user, HOY, HOY)
        self.assertEqual(datos['musculos'], {'cuadriceps': 3, 'gluteos': 3, 'gluteo_medio': 1.5})
        # Editarla después en Gym no le quita los músculos
        uid = s.rutina_snapshot['ejercicios'][0]['uid']
        with en(HOY):
            self.api.post('/api/sesiones/registrar/', {
                'fecha': HOY.isoformat(), 'rutina_ref': self.rutina.id,
                'ejercicios': [{'nombre': raro['nombre'], 'series': 4, 'reps': '10', 'peso_kg': 16, 'uid': uid}],
            }, format='json')
        self.assertEqual(mapa.series_por_musculo(self.user, HOY, HOY)['musculos']['cuadriceps'], 4)

    def test_deshacer_borra_la_sesion_o_la_devuelve_como_estaba(self):
        r = self.enviar({'rutina': 'Terapia X-Move', 'dia': 'ayer', 'ejercicios': self.EJERCICIOS})
        msg = r.data['mensaje_bruce']['id']
        self.assertTrue(SesionGym.objects.filter(fecha=HOY - timedelta(days=1)).exists())
        d = self.api.post(f'/api/chat/mensajes/{msg}/deshacer-entreno/', {'indice': 0}, format='json')
        self.assertEqual(d.status_code, 200, d.data)
        self.assertFalse(SesionGym.objects.filter(rutina_ref=self.rutina).exists())
        # Dos veces no falla, y queda marcado en el mensaje
        self.assertEqual(self.api.post(f'/api/chat/mensajes/{msg}/deshacer-entreno/', {'indice': 0}, format='json').status_code, 200)
        from .models import MensajeChat
        self.assertTrue(MensajeChat.objects.get(pk=msg).acciones[0]['deshecho'])

        # Si ya había una sesión ese día, vuelve a como estaba
        s = SesionGym.objects.create(usuario=self.user, fecha=HOY, rutina='A', rutina_ref=self.rutina, completada=True)
        EjercicioLog.objects.create(sesion=s, nombre='Caminadora', series=1, reps='10 min')
        r = self.enviar({'rutina': 'Terapia X-Move', 'dia': 'hoy', 'ejercicios': self.EJERCICIOS})
        self.api.post(f"/api/chat/mensajes/{r.data['mensaje_bruce']['id']}/deshacer-entreno/", {'indice': 0}, format='json')
        s.refresh_from_db()
        self.assertEqual([e.nombre for e in s.ejercicios.all()], ['Caminadora'])
        self.assertFalse(s.rutina_snapshot.get('medida'))

    def test_actualizar_base_solo_si_se_pide_y_se_deshace(self):
        r = self.enviar({'rutina': 'Terapia X-Move', 'dia': 'hoy', 'ejercicios': self.EJERCICIOS, 'actualizar_base': True})
        self.rutina.refresh_from_db()
        self.assertEqual(len(self.rutina.ejercicios), 3)
        self.api.post(f"/api/chat/mensajes/{r.data['mensaje_bruce']['id']}/deshacer-entreno/", {'indice': 0}, format='json')
        self.rutina.refresh_from_db()
        self.assertEqual([e['nombre'] for e in self.rutina.ejercicios], ['Caminadora'])

    def test_rutina_desconocida_o_ajena_no_registra(self):
        otro = User.objects.create_user('beto', 'b@test.com', 'x')
        Rutina.objects.create(usuario=otro, nombre='Yoga', ejercicios=[])
        r = self.enviar({'rutina': 'Yoga', 'dia': 'hoy', 'ejercicios': self.EJERCICIOS}, respuesta='¿Cuál rutina?')
        self.assertEqual(r.data['mensaje_bruce']['acciones'], [])
        self.assertFalse(SesionGym.objects.exists())

    def test_no_se_deshace_el_mensaje_de_otra_persona(self):
        r = self.enviar({'rutina': 'Terapia X-Move', 'dia': 'hoy', 'ejercicios': self.EJERCICIOS})
        otro = APIClient()
        otro.force_authenticate(User.objects.create_user('beto', 'b@test.com', 'x'))
        d = otro.post(f"/api/chat/mensajes/{r.data['mensaje_bruce']['id']}/deshacer-entreno/", {'indice': 0}, format='json')
        self.assertEqual(d.status_code, 404)
        self.assertTrue(SesionGym.objects.filter(rutina_ref=self.rutina).exists())


class FotoChatTests(Base):
    """Fotos en el chat: el modelo de visión las lee y Bruce recibe el texto."""

    def setUp(self):
        super().setUp()
        from .models import SesionChat
        self.chat = SesionChat.objects.create(usuario=self.user)

    @staticmethod
    def foto():
        import base64
        import io
        from PIL import Image
        buf = io.BytesIO()
        Image.new('RGB', (900, 600), (200, 30, 30)).save(buf, 'JPEG')
        return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()

    def test_la_foto_llega_como_texto_y_se_guarda_solo_la_miniatura(self):
        with en(HOY), mock.patch('api.views._groq_chat', return_value='Pizarra: sentadilla 3x12, plancha 3x30 s') as vision, \
                mock.patch('api.views._groq_mensaje', return_value={'content': '¿Lo registro en tu terapia?'}) as chat:
            r = self.api.post(f'/api/chat/{self.chat.id}/mensaje/', {'mensaje': '', 'imagen': self.foto()}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        from django.conf import settings
        self.assertEqual(vision.call_args.args[0]['model'], settings.GROQ_MODEL)
        self.assertIn('Pizarra: sentadilla 3x12', chat.call_args.args[0]['messages'][-1]['content'])
        usuario = r.data['mensaje_usuario']
        self.assertTrue(usuario['imagen'].startswith('data:image/jpeg;base64,'))
        self.assertLess(len(usuario['imagen']), 60_000)
        self.chat.refresh_from_db()
        self.assertEqual(self.chat.titulo, 'Foto')

    def test_tope_diario_de_fotos(self):
        from .views import FOTOS_CHAT_DIA
        with en(HOY), mock.patch('api.views._groq_chat', return_value='algo'), \
                mock.patch('api.views._groq_mensaje', return_value={'content': 'ok'}):
            for _ in range(FOTOS_CHAT_DIA):
                self.assertEqual(self.api.post(f'/api/chat/{self.chat.id}/mensaje/', {'imagen': self.foto()}, format='json').status_code, 201)
            r = self.api.post(f'/api/chat/{self.chat.id}/mensaje/', {'imagen': self.foto()}, format='json')
        self.assertEqual(r.status_code, 429)

    def test_rechaza_lo_que_no_es_imagen(self):
        r = self.api.post(f'/api/chat/{self.chat.id}/mensaje/', {'imagen': 'javascript:alert(1)'}, format='json')
        self.assertEqual(r.status_code, 400)


class ChatRobustoTests(Base):
    """Bruce no se cae con un mensaje largo: reintenta si Groq rechaza la herramienta y explica el límite."""

    def setUp(self):
        super().setUp()
        from .models import SesionChat
        self.chat = SesionChat.objects.create(usuario=self.user)
        self.rutina = Rutina.objects.create(usuario=self.user, nombre='Terapia X-Move', ejercicios=[])

    @staticmethod
    def error_http(codigo):
        import requests
        r = requests.Response()
        r.status_code = codigo
        r._content = b'{"error": {"code": "tool_use_failed"}}'
        return requests.HTTPError(response=r)

    def test_reintenta_si_groq_rechaza_la_herramienta(self):
        llamada = ChatPlanTests.herramienta(None, 'registrar_entreno', {
            'rutina': 'x move', 'dia': 'hoy',
            'ejercicios': [{'nombre': 'Extensión de cuádriceps', 'series': '3', 'peso_kg': None, 'reps': None}],
        })
        respuestas = iter([self.error_http(400), llamada])   # registrado: sin segunda llamada

        def ia(payload):
            r = next(respuestas)
            if isinstance(r, Exception):
                raise r
            return r

        with en(HOY), mock.patch('api.views._groq_mensaje', side_effect=ia):
            r = self.api.post(f'/api/chat/{self.chat.id}/mensaje/', {'mensaje': 'hoy en x move hice…'}, format='json')
        self.assertTrue(r.data['mensaje_bruce']['contenido'].startswith('Listo, parcero: quedó tu Terapia X-Move de hoy con 1 ejercicio.'))
        log = SesionGym.objects.get(rutina_ref=self.rutina).ejercicios.get()
        self.assertEqual((log.series, log.peso_kg, log.reps), (3, None, '—'))

    def test_limite_de_groq_da_un_mensaje_claro(self):
        with en(HOY), mock.patch('api.views._groq_mensaje', side_effect=self.error_http(429)):
            r = self.api.post(f'/api/chat/{self.chat.id}/mensaje/', {'mensaje': 'hola'}, format='json')
        self.assertIn('Dame un minuto', r.data['mensaje_bruce']['contenido'])


class ChatPararReintentarTests(Base):
    """Parar la respuesta de Bruce y pedirle otra, como en cualquier chat."""

    def setUp(self):
        super().setUp()
        from .models import SesionChat
        self.chat = SesionChat.objects.create(usuario=self.user)

    def enviar(self, cuerpo, ia):
        with en(HOY), mock.patch('api.views._groq_mensaje', side_effect=ia):
            return self.api.post(f'/api/chat/{self.chat.id}/mensaje/', cuerpo, format='json')

    def test_parar_no_guarda_la_respuesta(self):
        from .models import MensajeChat

        def ia(payload):
            # La persona toca parar mientras Bruce piensa
            self.assertEqual(self.api.post(f'/api/chat/{self.chat.id}/detener/').status_code, 200)
            return {'content': 'Una respuesta larguísima'}

        r = self.enviar({'mensaje': 'hola'}, ia)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(r.data['detenido'])
        self.assertIsNone(r.data['mensaje_bruce'])
        self.assertEqual(list(MensajeChat.objects.filter(sesion=self.chat).values_list('rol', 'detenido')), [('user', True)])

    def test_reintentar_cambia_la_ultima_respuesta_y_reusa_el_mensaje(self):
        from .models import MensajeChat
        r = self.enviar({'mensaje': '¿cuánta proteína?'}, lambda p: {'content': 'Respuesta mala'})
        suyo = r.data['mensaje_usuario']['id']
        vistos = []

        def ia(payload):
            vistos.append(payload['messages'])
            return {'content': 'Respuesta buena'}

        r = self.enviar({'reintentar': suyo}, ia)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['mensaje_usuario']['id'], suyo)
        self.assertEqual(list(MensajeChat.objects.filter(sesion=self.chat).values_list('contenido', flat=True)),
                         ['¿cuánta proteína?', 'Respuesta buena'])
        # El mensaje va una sola vez a la IA (no se repite en el historial)
        self.assertEqual(sum(m['content'] == '¿cuánta proteína?' for m in vistos[0]), 1)

    def test_no_reintenta_si_la_respuesta_cambio_algo_o_no_es_la_ultima(self):
        from .models import MensajeChat
        primero = MensajeChat.objects.create(sesion=self.chat, rol='user', contenido='anota agua')
        MensajeChat.objects.create(sesion=self.chat, rol='bruce', contenido='Listo', acciones=[{'tipo': 'agua_registrada', 'id': 1}])
        self.assertEqual(self.enviar({'reintentar': primero.id}, lambda p: {'content': 'x'}).status_code, 409)
        MensajeChat.objects.create(sesion=self.chat, rol='user', contenido='otra cosa')
        self.assertEqual(self.enviar({'reintentar': primero.id}, lambda p: {'content': 'x'}).status_code, 409)


class FuenteDatosTests(Base):
    """De dónde salen los números de un alimento y que las calorías cuadren."""

    def crear(self, **datos):
        base = {'nombre': 'Algo', 'calorias': 100, 'proteina': 5, 'carbos': 15, 'grasas': 2}
        return self.api.post('/api/alacena/', {**base, **datos}, format='json')

    def test_la_etiqueta_se_guarda_y_se_respeta_aunque_no_cuadre(self):
        # Una etiqueta puede traer fibra o polialcoholes que Atwater no ve
        r = self.crear(nombre='Galleta', calorias=150, proteina=2, carbos=20, grasas=3, fuente='etiqueta')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual((r.data['fuente'], r.data['calorias']), ('etiqueta', 150))

    def test_una_estimacion_que_no_cuadra_se_corrige_con_los_macros(self):
        r = self.crear(nombre='Alita', calorias=130, proteina=13, carbos=5, grasas=18)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual((r.data['fuente'], r.data['calorias']), ('estimacion', 234))

    def test_lo_escrito_a_mano_que_no_cuadra_se_devuelve_con_el_valor_esperado(self):
        r = self.crear(nombre='Cerdo', calorias=100, proteina=38, carbos=0, grasas=13, fuente='manual')
        self.assertEqual(r.status_code, 400)
        self.assertIn('269 kcal', str(r.data['calorias']))

    def test_algo_pequeno_no_choca_por_redondeo(self):
        r = self.crear(nombre='Miel', calorias=8, proteina=0, carbos=2.9, grasas=0, fuente='manual')
        self.assertEqual(r.status_code, 201, r.data)

    def test_el_cliente_no_puede_marcar_verificado_ni_valores_raros(self):
        self.assertEqual(self.crear(fuente='verificado').data['fuente'], 'estimacion')
        self.assertEqual(self.crear(fuente='internet').data['fuente'], 'estimacion')

    def test_editar_los_numeros_de_una_etiqueta_la_vuelve_manual(self):
        a = self.crear(nombre='Yogur', calorias=78, proteina=7.1, carbos=11, grasas=0.6, fuente='etiqueta').data
        # La app manda todos los campos aunque solo cambie el nombre
        r = self.api.patch(f"/api/alacena/{a['id']}/", {'nombre': 'Yogur griego', 'calorias': 78, 'proteina': 7.1,
                                                         'carbos': 11, 'grasas': 0.6}, format='json')
        self.assertEqual(r.data['fuente'], 'etiqueta')
        r = self.api.patch(f"/api/alacena/{a['id']}/", {'proteina': 8, 'calorias': 82}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['fuente'], 'manual')

    def test_editar_el_nombre_de_algo_viejo_no_obliga_a_cuadrarlo(self):
        a = AlimentoAlacena.objects.create(usuario=self.user, nombre='Viejo', calorias=130, proteina=13, carbos=5, grasas=18)
        r = self.api.patch(f'/api/alacena/{a.id}/', {'nombre': 'Alita', 'calorias': 130}, format='json')
        self.assertEqual(r.status_code, 200, r.data)

    def test_usar_un_alimento_pasa_su_fuente_al_diario(self):
        a = self.crear(nombre='Leche', calorias=94, proteina=6, carbos=9.6, grasas=3.4, fuente='etiqueta').data
        r = self.api.post(f"/api/alacena/{a['id']}/usar/", {'porciones': 1}, format='json')
        self.assertEqual(r.data['fuente'], 'etiqueta')

    def test_bruce_por_chat_cuadra_las_calorias(self):
        from . import chat_plan
        res, accion = chat_plan.ejecutar(self.user, 'registrar_comida', {
            'nombre': 'Alita frita', 'calorias': 130, 'proteina': 13, 'carbos': 5, 'grasas': 18})
        self.assertTrue(res.get('ok'), res)
        self.assertEqual(accion['calorias'], 234)


class FotoConTablaTests(Base):
    """En las fotos, lo que está en la tabla se calcula en el servidor con los gramos."""

    def test_la_tabla_calcula_con_los_gramos_y_no_con_lo_que_dice_bruce(self):
        from .views import _sumar_alimentos
        r = _sumar_alimentos({'nombre': 'Pollo con papas', 'alimentos': [
            {'nombre': 'Pechuga', 'ref': 'pollo_pechuga_plancha', 'gramos': 200,
             'calorias': 999, 'proteina': 1, 'carbos': 0, 'grasas': 0, 'sodio': 400},
            {'nombre': 'Papas', 'ref': 'papa_air_fryer', 'gramos': 150,
             'calorias': 50, 'proteina': 0, 'carbos': 5, 'grasas': 0},
        ]})
        self.assertEqual(r['fuente'], 'tabla')
        # 200 g de pechuga: 302 kcal y 61 g de proteína; 150 g de papa: 180 kcal
        self.assertEqual((r['calorias'], r['proteina']), (482, 65.7))
        self.assertEqual(r['sodio'], 400)   # el sodio de la preparación lo pone Bruce
        self.assertTrue(all(a['de_tabla'] for a in r['alimentos']))

    def test_si_algo_no_esta_en_la_tabla_queda_como_estimacion(self):
        from .views import _sumar_alimentos
        r = _sumar_alimentos({'alimentos': [
            {'nombre': 'Arroz', 'ref': 'arroz_blanco', 'gramos': 100, 'calorias': 0, 'proteina': 0, 'carbos': 0, 'grasas': 0},
            {'nombre': 'Sancocho', 'ref': None, 'gramos': 350, 'calorias': 280, 'proteina': 25, 'carbos': 25, 'grasas': 8},
        ]})
        self.assertEqual(r['fuente'], 'estimacion')
        self.assertEqual(r['calorias'], 130 + 280)   # el sancocho, con lo que dijo Bruce
        self.assertEqual([a['de_tabla'] for a in r['alimentos']], [True, False])

    def test_una_clave_inventada_o_sin_gramos_no_cuenta(self):
        from .views import _sumar_alimentos
        r = _sumar_alimentos({'alimentos': [
            {'nombre': 'X', 'ref': 'unicornio', 'gramos': 100, 'calorias': 100, 'proteina': 5, 'carbos': 15, 'grasas': 2},
            {'nombre': 'Y', 'ref': 'banano', 'gramos': 0, 'calorias': 100, 'proteina': 1, 'carbos': 23, 'grasas': 0.3},
        ]})
        self.assertEqual(r['fuente'], 'estimacion')
        self.assertEqual([a['ref'] for a in r['alimentos']], [None, None])

    def test_el_prompt_le_muestra_la_tabla_a_bruce(self):
        from .views import _PROMPT_FOTO
        self.assertIn('pollo_pechuga_plancha: Pechuga de pollo', _PROMPT_FOTO)

    def test_la_tabla_cuadra_consigo_misma(self):
        from .tabla_alimentos import TABLA
        for clave, d in TABLA.items():
            esperado = 4 * d['proteina'] + 4 * d['carbos'] + 9 * d['grasas']
            self.assertLessEqual(abs(d['calorias'] - esperado), max(0.15 * esperado, 10), clave)

    def test_se_guarda_en_la_alacena_como_tabla(self):
        r = self.api.post('/api/alacena/', {'nombre': 'Pollo', 'calorias': 302, 'proteina': 61, 'carbos': 0,
                                            'grasas': 6.4, 'fuente': 'tabla'}, format='json')
        self.assertEqual(r.data['fuente'], 'tabla')
