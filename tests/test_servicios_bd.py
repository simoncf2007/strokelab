"""Pruebas de extremo a extremo de los servicios contra una base PostgreSQL de PRUEBAS.

Usa el SQL real del repositorio y comprueba permisos, transacciones y
reintentos. Necesita la variable BARBELL_TEST_PSQL (ver tests/apoyo.py) apuntando
a una base creada con db/crear_base.sql + db/datos_prueba.sql.
Si no está definida, estas pruebas se omiten.
"""
import os
import unittest
import uuid
from contextlib import contextmanager
from datetime import date, timedelta

import apoyo
from barbell import auth, db, servicios
from barbell.auth import ErrorPermiso, Usuario
from barbell.reglas import ErrorValidacion

ORDEN = os.environ.get("BARBELL_TEST_PSQL")


@unittest.skipUnless(ORDEN, "Define BARBELL_TEST_PSQL para ejecutar las pruebas con base de datos")
class ServiciosConBaseDeDatos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = apoyo.ConexionPsql(ORDEN)

        @contextmanager
        def conexion():
            yield cls.conn
        db.lectura = conexion
        db.transaccion = conexion

        # Archivos: almacenamiento falso en memoria (no se contacta con Supabase)
        cls.archivos = {}
        servicios.sh.subir = lambda ruta, contenido, tipo: cls.archivos.__setitem__(ruta, contenido)
        servicios.sh.descargar = lambda ruta: cls.archivos[ruta]
        servicios.sh.borrar = lambda ruta: cls.archivos.pop(ruta, None)

        cls._limpiar()
        cls.entrenador = Usuario(str(uuid.uuid4()), "entrenador@prueba.test", "entrenador")
        cls.ana = cls._crear_deportista("71234567W", "Ana", "mujer", "Juvenil")
        cls.beto = cls._crear_deportista("81234567Q", "Beto", "hombre", "Cadete")

    @classmethod
    def tearDownClass(cls):
        cls._limpiar()

    @classmethod
    def _limpiar(cls):
        """Borra solo lo que crean estas pruebas (personas @prueba.test y la sesión importada de prueba)."""
        cls.conn.execute("delete from auth.users where email like '%@prueba.test'")   # en cascada: deportistas y su feedback
        cls.conn.execute("delete from sesion where objetivo = 'Importada de prueba'")

    @classmethod
    def _crear_deportista(cls, dni, nombre, sexo, categoria):
        uid = str(uuid.uuid4())
        cls.conn.execute(f"insert into auth.users (id, email) values ('{uid}', '{nombre.lower()}@prueba.test')")
        u = Usuario(uid, f"{nombre.lower()}@prueba.test", "pendiente")
        cat = next(c for c in servicios.categorias() if c["nombre"] == categoria)
        servicios.completar_perfil(u, {"dni": dni, "nombre": nombre, "apellidos": "Prueba", "sexo": sexo,
                                       "fecha_nacimiento": date(2009, 3, 14),
                                       "objetivo": None, "id_categoria": cat["id_categoria"]})
        dep = cls.conn.execute("select d.*, c.nombre as categoria from deportista d join categoria c using (id_categoria) "
                               f"where dni = '{dni}'").mappings().first()
        return Usuario(uid, u.email, "deportista", dep)

    def _sesion_hoy(self, u):
        lista, _ = servicios.mis_sesiones(u, date.today() - timedelta(days=3), date.today())
        self.assertTrue(lista, "los datos de prueba deben tener sesiones recientes")
        return lista[0]

    # --- perfil -------------------------------------------------------
    def test_dni_duplicado_no_crea_otra_persona(self):
        uid = str(uuid.uuid4())
        self.conn.execute(f"insert into auth.users (id, email) values ('{uid}', 'otra@prueba.test')")
        u = Usuario(uid, "otra@prueba.test", "pendiente")
        with self.assertRaises(ErrorValidacion):
            servicios.completar_perfil(u, {"dni": "71234567-w", "nombre": "Otra", "apellidos": "X", "sexo": "mujer",
                                           "fecha_nacimiento": date(2009, 1, 1), "id_categoria": self.ana.deportista["id_categoria"]})

    def test_perfil_objetivo(self):
        servicios.actualizar_mi_perfil(self.ana, "  Final A en el Cto. de España  ")
        d = self.conn.execute(f"select objetivo from deportista where dni = '{self.ana.dni}'").scalar()
        self.assertEqual(d, "Final A en el Cto. de España")

    # --- feedback y semáforo -------------------------------------------
    def test_feedback_se_guarda_y_se_puede_corregir(self):
        s = self._sesion_hoy(self.ana)
        v = {"rpe_real": (s["rpe_planificado"] or 5) + 3, "valoracion_fatiga": 4, "calidad_sueno": 2, "estres": 2, "estado": 3}
        sem = servicios.guardar_feedback(self.ana, s["id_sesion"], v)
        self.assertEqual(sem.color, "rojo")
        servicios.guardar_feedback(self.ana, s["id_sesion"], {**v, "rpe_real": s["rpe_planificado"] or 5,
                                                              "valoracion_fatiga": 2, "calidad_sueno": 4})
        d = servicios.detalle_sesion(self.ana, s["id_sesion"])
        self.assertEqual(d["feedback"]["color_estado"], "verde")
        n = self.conn.execute(f"select count(*) from realiza where dni = '{self.ana.dni}' and id_sesion = {s['id_sesion']}").scalar()
        self.assertEqual(n, 1, "reenviar el feedback no debe duplicarlo")
        g = servicios.grupo(self.entrenador)
        fila = next(x for x in g["deportistas"] if x["dni"] == self.ana.dni)
        self.assertEqual(fila["color_estado"], "verde")
        self.assertIn("alertas", fila)
        self.assertIsNone(fila["acwr"], "con menos de 3 semanas de historial no hay ACWR")
        serie = servicios.ficha(self.entrenador, self.ana.dni)["acwr"]
        self.assertEqual(len(serie), 90)
        self.assertEqual(serie[-1]["fecha"], date.today())

    def test_feedback_de_sesion_futura_no_permitido(self):
        lista, _ = servicios.mis_sesiones(self.ana, date.today() + timedelta(days=1), date.today() + timedelta(days=7))
        with self.assertRaises(ErrorValidacion):
            servicios.guardar_feedback(self.ana, lista[0]["id_sesion"], {"rpe_real": 5, "valoracion_fatiga": 3,
                                                                         "calidad_sueno": 3, "estres": 3, "estado": 3})

    # --- permisos -----------------------------------------------------
    def test_deportista_no_ve_sesiones_de_otra_categoria(self):
        s_beto = self._sesion_hoy(self.beto)
        with self.assertRaises(ErrorPermiso):
            servicios.detalle_sesion(self.ana, s_beto["id_sesion"])
        with self.assertRaises(ErrorPermiso):
            servicios.temporada(self.ana, self.beto.deportista["id_categoria"])

    def test_deportista_no_puede_planificar_ni_ver_el_grupo(self):
        with self.assertRaises(ErrorPermiso):
            servicios.guardar(self.ana, "categoria", {"nombre": "Pirata"})
        with self.assertRaises(ErrorPermiso):
            servicios.grupo(self.ana)
        with self.assertRaises(ErrorPermiso):
            servicios.ficha(self.ana, self.beto.dni)

    def test_entrenador_no_puede_escribir_feedback_por_otro(self):
        s = self._sesion_hoy(self.ana)
        with self.assertRaises(ErrorPermiso):
            servicios.guardar_feedback(self.entrenador, s["id_sesion"], {})

    def test_no_se_borra_el_periodo_de_otra_persona(self):
        servicios.registrar_periodo(self.ana, date.today() - timedelta(days=2), None)
        p = servicios.mis_periodos(self.ana)[0]
        servicios.borrar_periodo(self.beto, p["id_periodo"])        # Beto intenta borrar el de Ana
        self.assertTrue(any(x["id_periodo"] == p["id_periodo"] for x in servicios.mis_periodos(self.ana)))
        with self.assertRaises(ErrorPermiso):
            servicios.registrar_periodo(self.beto, date.today(), None)   # sección solo para mujeres

    def test_descarga_gps_ajena_bloqueada(self):
        with self.assertRaises(ErrorPermiso):
            servicios.descargar_gps(self.beto, self.ana.dni, 1)

    # --- datos reales y archivos --------------------------------------
    def _ultima_actividad(self, u, tipo):
        lista, _ = servicios.mis_sesiones(u, date.today() - timedelta(days=7), date.today())
        for ses in lista:   # la sesión pasada más reciente que tenga una actividad de ese tipo
            a = next((a for a in servicios.detalle_sesion(u, ses["id_sesion"])["actividades"] if a["tipo"] == tipo), None)
            if a and ses["fecha"] <= date.today():
                return ses, a
        self.fail(f"los datos de prueba deben tener actividades de {tipo} en la última semana")

    def test_realiza_agua_con_gps(self):
        s, agua = self._ultima_actividad(self.ana, "agua")
        servicios.guardar_actividad_realizada(self.ana, agua["id_actividad"],
                                              {"distancia_km": "12,1", "velocidad_media": "11.5", "cadencia_palada_media": 64},
                                              ("salida.gpx", b"<gpx/>"))
        r = servicios.detalle_sesion(self.ana, s["id_sesion"])["realizadas"][agua["id_actividad"]]
        self.assertEqual(float(r["distancia_km"]), 12.1)
        self.assertEqual(float(r["velocidad_media"]), 11.5)
        n = self.conn.execute(f"select count(*) from realiza_agua where dni = '{self.ana.dni}'").scalar()
        self.assertEqual(n, 1)
        nombre, contenido = servicios.descargar_gps(self.entrenador, self.ana.dni, agua["id_actividad"])
        self.assertEqual((nombre, contenido), ("salida.gpx", b"<gpx/>"))
        # corregir los datos sin archivo conserva el GPS; sustituir el archivo borra el anterior
        servicios.guardar_actividad_realizada(self.ana, agua["id_actividad"], {"distancia_km": 12})
        self.assertEqual(servicios.descargar_gps(self.ana, self.ana.dni, agua["id_actividad"])[0], "salida.gpx")
        servicios.guardar_actividad_realizada(self.ana, agua["id_actividad"], {"distancia_km": 12}, ("otra.gpx", b"<gpx2/>"))
        self.assertEqual(len([k for k in self.archivos if f"/{agua['id_actividad']}/" in k]), 1)
        with self.assertRaises(ErrorValidacion):
            servicios.guardar_actividad_realizada(self.ana, agua["id_actividad"], {}, ("virus.exe", b"x"))

    def test_realiza_gimnasio_y_carrera(self):
        s, gim = self._ultima_actividad(self.beto, "gimnasio")
        servicios.guardar_actividad_realizada(self.beto, gim["id_actividad"], {"peso_kg": "47,5"})
        r = servicios.detalle_sesion(self.beto, s["id_sesion"])["realizadas"][gim["id_actividad"]]
        self.assertEqual(float(r["peso_kg"]), 47.5)
        with self.assertRaises(ErrorValidacion):   # el GPS solo va en agua
            servicios.guardar_actividad_realizada(self.beto, gim["id_actividad"], {}, ("a.gpx", b"x"))
        s, car = self._ultima_actividad(self.beto, "carrera")
        servicios.guardar_actividad_realizada(self.beto, car["id_actividad"], {"distancia_km": 8, "ritmo": "5:10"})
        servicios.guardar_actividad_realizada(self.beto, car["id_actividad"], {"distancia_km": 8.4, "ritmo": "5:05"})   # corrige
        r = servicios.realizadas_de(self.entrenador, self.beto.dni, s["id_sesion"])["realizadas"][car["id_actividad"]]
        self.assertEqual((float(r["distancia_km"]), r["ritmo"]), (8.4, "5:05"))
        self.assertEqual(self.conn.execute(f"select count(*) from realiza_carrera where dni = '{self.beto.dni}'").scalar(), 1)
        with self.assertRaises(ErrorPermiso):      # Ana es de otra categoría
            servicios.guardar_actividad_realizada(self.ana, car["id_actividad"], {"distancia_km": 1})

    def test_sesion_tal_cual_planificada(self):
        s, agua = self._ultima_actividad(self.ana, "agua")
        d = servicios.detalle_sesion(self.ana, s["id_sesion"])
        ya = len(d["realizadas"])
        n = servicios.sesion_como_planificada(self.ana, s["id_sesion"])
        self.assertEqual(n, len(d["actividades"]) - ya)
        r = servicios.detalle_sesion(self.ana, s["id_sesion"])["realizadas"]
        self.assertEqual(set(r), {a["id_actividad"] for a in d["actividades"]})
        if agua["id_actividad"] not in d["realizadas"] and agua["distancia_estimada_km"] is not None:
            self.assertEqual(float(r[agua["id_actividad"]]["distancia_km"]), float(agua["distancia_estimada_km"]))
        self.assertEqual(servicios.sesion_como_planificada(self.ana, s["id_sesion"]), 0, "no debe duplicar ni pisar datos")
        with self.assertRaises(ErrorPermiso):
            servicios.sesion_como_planificada(self.beto, s["id_sesion"])
        lista, _ = servicios.mis_sesiones(self.ana, date.today() + timedelta(days=1), date.today() + timedelta(days=7))
        with self.assertRaises(ErrorValidacion):
            servicios.sesion_como_planificada(self.ana, lista[0]["id_sesion"])

    # --- Garmin -------------------------------------------------------
    def test_importar_actividad_garmin(self):
        s, agua = self._ultima_actividad(self.beto, "agua")
        dni = self.beto.dni
        self.conn.execute(f"delete from realiza_agua where dni = '{dni}' and id_actividadagua = {agua['id_actividadagua']}")
        self.conn.execute(f"insert into conexion_garmin (dni, id_usuario_garmin, token_acceso, token_refresco, caduca_acceso) "
                          f"values ('{dni}', 'g-beto', 'a', 'r', now()) on conflict (dni) do nothing")

        def importar(id_g, tipo, fecha, km=10.5):
            return self.conn.execute(
                f"select importar_actividad_garmin('g-beto', '{id_g}', '{tipo}', date '{fecha}', {km}, 11.2, 15.0, null)").scalar()

        self.assertEqual(importar("act-1", "KAYAKING", s["fecha"]), "importada_agua")
        r = servicios.detalle_sesion(self.beto, s["id_sesion"])["realizadas"][agua["id_actividad"]]
        self.assertEqual(float(r["distancia_km"]), 10.5)
        self.assertEqual(importar("act-1", "KAYAKING", s["fecha"]), "repetida")
        self.assertEqual(importar("act-2", "YOGA", s["fecha"]), "tipo_no_usado")
        self.assertEqual(importar("act-3", "KAYAKING", "2020-01-01"), "sin_actividad_planificada")
        self.assertEqual(self.conn.execute(
            "select importar_actividad_garmin('nadie', 'x', 'RUNNING', current_date, 1, 1, 1, '5:00')").scalar(), "usuario_desconocido")
        from barbell import repositorio
        completo = repositorio.deportista_por_usuario(self.conn, self.beto.id)
        self.assertEqual((completo["dni"], completo["sexo"]), (dni, "hombre"))   # el inicio de sesión necesita la ficha completa
        estado = servicios.garmin_estado(self.beto)
        self.assertTrue(estado["conectado"])
        self.assertNotIn("token_acceso", estado)                 # los tokens nunca salen del servidor
        self.assertEqual(estado["importadas"][0]["tipo"], "agua")
        servicios.garmin_desconectar(self.beto)                  # Garmin no responde en las pruebas: se borra igual
        self.assertFalse(servicios.garmin_estado(self.beto)["conectado"])
        n = self.conn.execute(f"select count(*) from realiza_agua where dni = '{dni}' and id_actividad_garmin = 'act-1'").scalar()
        self.assertEqual(n, 1, "lo ya importado se conserva al desconectar")

    # --- planificación ------------------------------------------------
    def test_generar_microciclos_no_duplica(self):
        meso = self.conn.execute("select id_mesociclo from mesociclo order by id_mesociclo limit 1").scalar()
        self.assertEqual(servicios.generar_microciclos(self.entrenador, meso), 0)   # ya existían

    def test_planificacion_cuelga_de_categoria(self):
        cat = self.ana.deportista["id_categoria"]
        for tabla in ("mesociclo", "microciclo", "sesion"):
            filas = servicios.listar(self.entrenador, tabla, cat)
            self.assertTrue(filas)
            self.assertTrue(all(f["id_categoria"] == cat for f in filas))
        s = self._sesion_hoy(self.ana)        # la semana y los ciclos se deducen por la fecha
        self.assertTrue(s["num_semana"] and s["mesociclo"] and s["macrociclo"])
        dep = servicios.dependientes(self.entrenador, "categoria", {"id_categoria": cat})
        self.assertTrue(dep["sesiones"] > 0 and dep["mesociclos"] > 0 and dep["microciclos"] > 0)
        t = servicios.temporada(self.ana, cat)
        self.assertTrue(any(f["id_mesociclo"] and f["id_microciclo"] for f in t["ciclos"]))

    def test_validacion_fechas_planificacion(self):
        with self.assertRaises(ErrorValidacion):
            servicios.guardar(self.entrenador, "temporada", {"nombre": "Mal", "fecha_inicio": date(2027, 1, 1), "fecha_fin": date(2026, 1, 1)})
        with self.assertRaises(ErrorValidacion):   # la sesión ahora exige categoría
            servicios.guardar(self.entrenador, "sesion", {"fecha": date.today(), "objetivo": "X"})

    def test_crear_editar_borrar_actividad(self):
        s = self._sesion_hoy(self.ana)
        antes = len(servicios.actividades_planificadas(self.entrenador, s["id_sesion"]))
        servicios.guardar_actividad(self.entrenador, s["id_sesion"], "carrera", {"tiempo_min": 30})
        servicios.guardar_actividad(self.entrenador, s["id_sesion"], "agua",
                                    {"series": 3, "descanso": "2 min", "ritmo": "70 pal/min", "distancia_estimada_km": "6,5"})
        servicios.guardar_actividad(self.entrenador, s["id_sesion"], "gimnasio",
                                    {"ejercicio": "Press banca", "series": 4, "repeticiones": 6, "porcentaje": 80})
        with self.assertRaises(ErrorValidacion):
            servicios.guardar_actividad(self.entrenador, s["id_sesion"], "gimnasio", {"ejercicio": "X", "porcentaje": 120})
        acts = servicios.actividades_planificadas(self.entrenador, s["id_sesion"])
        nueva = [a for a in acts if a["tipo"] == "carrera"][-1]
        servicios.guardar_actividad(self.entrenador, s["id_sesion"], "carrera", {"tiempo_min": 35}, nueva["id_actividad"])
        acts = servicios.actividades_planificadas(self.entrenador, s["id_sesion"])
        self.assertEqual(float(next(a for a in acts if a["id_actividad"] == nueva["id_actividad"])["tiempo_min"]), 35)
        agua = [a for a in acts if a["tipo"] == "agua"][-1]
        self.assertEqual((agua["series"], float(agua["distancia_estimada_km"])), (3, 6.5))
        for a in acts[-3:]:
            servicios.borrar_actividad(self.entrenador, a["id_actividad"])
        self.assertEqual(len(servicios.actividades_planificadas(self.entrenador, s["id_sesion"])), antes)

    def test_importacion_reintento_sin_duplicados(self):
        csv = ("fecha;categoria;objetivo;rpe_planificado;duracion\n"
               "2026-12-20;Juvenil;Importada de prueba;4;60\n"
               "2026-12-20;Juvenil;Importada de prueba;4;60\n"
               "2026-12-20;Infantil;X;4;60\n").encode()
        filas = servicios.previsualizar_importacion(self.entrenador, csv)
        self.assertEqual([f.estado for f in filas], ["nueva", "existe", "error"])
        r1 = servicios.guardar_importacion(self.entrenador, filas)
        self.assertEqual(r1["guardadas"], 1)
        r2 = servicios.guardar_importacion(self.entrenador, filas)     # reintento con la misma vista previa
        self.assertEqual(r2["guardadas"], 0)
        filas2 = servicios.previsualizar_importacion(self.entrenador, csv)
        self.assertEqual(filas2[0].estado, "existe")

    def test_temporada_y_ficha(self):
        t = servicios.temporada(self.ana, self.ana.deportista["id_categoria"])
        self.assertTrue(t["temporadas"] and t["ciclos"] and t["competiciones"])
        f = servicios.ficha(self.entrenador, self.ana.dni)
        self.assertEqual(f["deportista"]["dni"], self.ana.dni)
        servicios.inicio_deportista(self.ana)
        for tabla in servicios.TABLAS:
            servicios.listar(self.entrenador, tabla)


if __name__ == "__main__":
    unittest.main()
