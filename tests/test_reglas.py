"""Pruebas de las reglas de negocio y de la importación (no necesitan base de datos).

Ejecutar:  python -m unittest discover -s tests -v
"""
import unittest
from datetime import date, timedelta

import apoyo  # noqa: F401  (prepara el entorno)
from barbell import importacion, reglas
from barbell.reglas import ErrorValidacion


class Semaforo(unittest.TestCase):
    def test_verde_si_todo_va_bien(self):
        s = reglas.calcular_semaforo(6, 6, 2, 4, 2, 4)
        self.assertEqual(s.color, "verde")
        self.assertEqual(s.indicadores, [])

    def test_ambar_si_rpe_supera_en_2(self):
        self.assertEqual(reglas.calcular_semaforo(8, 6, 3, 3, 2, 4).color, "ambar")

    def test_rojo_si_rpe_supera_en_3(self):
        s = reglas.calcular_semaforo(9, 6, 3, 3, 2, 4)
        self.assertEqual(s.color, "rojo")
        self.assertIn("RPE real +3 sobre lo planificado", s.indicadores)

    def test_rojo_por_malestar_aunque_rpe_sea_el_previsto(self):
        s = reglas.calcular_semaforo(6, 6, 5, 1, 5, 1)   # malestar 5+5+5+5 = 20
        self.assertEqual(s.color, "rojo")
        self.assertEqual(len(s.indicadores), 4)

    def test_sin_rpe_planificado_solo_cuenta_el_bienestar(self):
        s = reglas.calcular_semaforo(10, None, 2, 4, 2, 4)
        self.assertEqual(s.color, "verde")
        self.assertIsNone(s.diferencia_rpe)

    def test_valores_fuera_de_rango(self):
        with self.assertRaises(ErrorValidacion):
            reglas.calcular_semaforo(11, 6, 3, 3, 3, 3)
        with self.assertRaises(ErrorValidacion):
            reglas.calcular_semaforo(5, 6, 0, 3, 3, 3)

    def test_carga(self):
        self.assertEqual(reglas.carga_sesion(7, 110), 770)
        self.assertIsNone(reglas.carga_sesion(7, None))


class Dni(unittest.TestCase):
    def test_dni_valido_se_normaliza(self):
        self.assertEqual(reglas.normalizar_dni(" 12345678-z "), "12345678Z")

    def test_nie_valido(self):
        self.assertEqual(reglas.normalizar_dni("X1234567L"), "X1234567L")

    def test_letra_incorrecta(self):
        with self.assertRaises(ErrorValidacion):
            reglas.normalizar_dni("12345678A")

    def test_formato_incorrecto(self):
        with self.assertRaises(ErrorValidacion):
            reglas.normalizar_dni("1234")


class Tiempos(unittest.TestCase):
    def test_formatos(self):
        self.assertEqual(reglas.tiempo_a_texto_intervalo("1:05:00"), "01:05:00")
        self.assertEqual(reglas.tiempo_a_texto_intervalo("65"), "01:05:00")
        self.assertEqual(reglas.tiempo_a_texto_intervalo("50:30"), "00:50:30")
        self.assertIsNone(reglas.tiempo_a_texto_intervalo(""))
        with self.assertRaises(ErrorValidacion):
            reglas.tiempo_a_texto_intervalo("una hora")

    def test_ida_y_vuelta(self):
        self.assertEqual(reglas.intervalo_a_texto(timedelta(hours=1, minutes=5)), "1:05:00")


class Semanas(unittest.TestCase):
    def test_semanas_lunes_a_domingo(self):
        s = reglas.semanas(date(2026, 10, 26), date(2026, 11, 8), date(2026, 9, 1))
        self.assertEqual(s, [(9, date(2026, 10, 26), date(2026, 11, 1)), (10, date(2026, 11, 2), date(2026, 11, 8))])

    def test_extremos_recortados(self):
        s = reglas.semanas(date(2026, 9, 1), date(2026, 9, 9), date(2026, 9, 1))   # martes a miércoles
        self.assertEqual(s[0], (1, date(2026, 9, 1), date(2026, 9, 6)))
        self.assertEqual(s[-1], (2, date(2026, 9, 7), date(2026, 9, 9)))

    def test_fechas_al_reves(self):
        with self.assertRaises(ErrorValidacion):
            reglas.semanas(date(2026, 10, 1), date(2026, 9, 1), date(2026, 9, 1))


class Importacion(unittest.TestCase):
    CSV = ("fecha;categoria;objetivo;rpe_planificado;duracion\n"
           "2026-12-14;Juvenil;Aeróbico;6;110\n"
           "14/12/2026;juvenil;Aeróbico;6;110\n"          # repetida en el archivo
           "2026-12-15;Juvenil;Técnica;5;90\n"            # ya guardada
           "2026-12-16;Infantil;Fuerza;5;60\n"            # categoría inexistente
           "2026-12-17;Juvenil;Umbral;12;60\n"            # RPE mal
           "2026-12-18;Juvenil;;6;60\n"                   # sin objetivo
           "fecha mala;Juvenil;X;6;60\n")

    def test_estados(self):
        filas = importacion.validar_sesiones(
            importacion.leer_csv(self.CSV.encode("utf-8")),
            {"juvenil": 1},
            lambda c, f, objetivo: objetivo == "Técnica",
        )
        estados = [(f.numero, f.estado) for f in filas]
        self.assertEqual(estados, [(2, "nueva"), (3, "existe"), (4, "existe"), (5, "error"), (6, "error"), (7, "error"), (8, "error")])
        self.assertEqual(filas[0].id_categoria, 1)
        self.assertIn("Infantil", filas[3].mensaje)
        self.assertIn("RPE", filas[4].mensaje)
        self.assertIn("objetivo", filas[5].mensaje)
        self.assertTrue(filas[6].mensaje.startswith("Fila 8"))

    def test_falta_columna(self):
        with self.assertRaises(ValueError):
            importacion.leer_csv("fecha;objetivo\n2026-12-14;x\n")

    def test_coma_como_separador(self):
        filas = importacion.leer_csv("fecha,categoria,objetivo\n2026-12-14,Juvenil,Aeróbico\n")
        self.assertEqual(filas[0]["categoria"], "Juvenil")

    def test_cabecera_antigua_foco_objetivo(self):
        filas = importacion.leer_csv("fecha;categoria;foco_objetivo\n2026-12-14;Juvenil;Aeróbico\n")
        self.assertEqual(filas[0]["objetivo"], "Aeróbico")


class CargaAgudaCronica(unittest.TestCase):
    HOY = date(2026, 12, 18)

    def _cargas(self, por_dia_antes, por_dia_ultima_semana):
        c = {}
        for i in range(28):
            c[self.HOY - timedelta(days=i)] = por_dia_ultima_semana if i < 7 else por_dia_antes
        return c

    def test_carga_estable_da_1(self):
        self.assertEqual(reglas.acwr(self._cargas(300, 300), self.HOY), 1.0)
        self.assertEqual(reglas.zona_acwr(1.0), "optima")

    def test_subida_brusca_es_riesgo_alto(self):
        v = reglas.acwr(self._cargas(200, 600), self.HOY)   # aguda 4200 / crónica (4200+4200)/4 = 2100 → 2,0
        self.assertGreater(v, 1.5)
        self.assertEqual(reglas.zona_acwr(v), "alto")

    def test_sin_historial_no_hay_acwr(self):
        self.assertIsNone(reglas.acwr({}, self.HOY))
        self.assertIsNone(reglas.zona_acwr(None))

    def test_menos_de_3_semanas_de_historial_no_da_acwr(self):
        cargas = {self.HOY - timedelta(days=i): 400 for i in range(14)}
        self.assertIsNone(reglas.acwr(cargas, self.HOY))
        self.assertEqual(reglas.acwr_txt(1.345), "1,34")

    def test_limites_de_zona(self):
        self.assertEqual([reglas.zona_acwr(x) for x in (0.79, 0.8, 1.29, 1.3, 1.49, 1.5)],
                         ["baja", "optima", "optima", "precaucion", "precaucion", "alto"])


class Alertas(unittest.TestCase):
    HOY = date(2026, 12, 18)

    def _fb(self, dias, color="verde", rpe=6, plan=6, fatiga=2, sueno=4):
        return {"fecha": self.HOY - timedelta(days=dias), "color_estado": color, "rpe_real": rpe, "rpe_planificado": plan,
                "valoracion_fatiga": fatiga, "calidad_sueno": sueno}

    def test_sin_problemas_no_hay_alertas(self):
        self.assertEqual(reglas.alertas([self._fb(0), self._fb(1), self._fb(2)], 0, 1.0, self.HOY), [])

    def test_rojo_reciente_y_fatiga_seguida(self):
        fbs = [self._fb(0, "rojo", fatiga=4), self._fb(1, fatiga=5), self._fb(2, fatiga=4)]
        textos = [a.texto for a in reglas.alertas(fbs, 0, None, self.HOY)]
        self.assertIn("Semáforo rojo el 18/12", textos)
        self.assertIn("Fatiga alta en sus 3 últimos feedbacks", textos)

    def test_rojo_antiguo_no_avisa(self):
        self.assertEqual(reglas.alertas([self._fb(5, "rojo")], 0, None, self.HOY), [])

    def test_rpe_por_encima_y_pendientes_y_acwr(self):
        fbs = [self._fb(0, rpe=9, plan=6), self._fb(1, rpe=8, plan=6), self._fb(2)]
        al = reglas.alertas(fbs, 2, 1.6, self.HOY)
        self.assertEqual(al[0].gravedad, 0)                       # lo más grave primero (ACWR alto)
        self.assertEqual({a.gravedad for a in al}, {0, 1, 2})
        self.assertTrue(any("2 de sus 3" in a.texto for a in al))
        self.assertTrue(any("sin feedback" in a.texto for a in al))


class ConexionGarmin(unittest.TestCase):
    """El «state» firmado del botón Conectar con Garmin (sin contactar con Garmin)."""

    def setUp(self):
        from unittest import mock
        from barbell import garmin
        self.garmin = garmin
        conf = {"client_id": "id-de-prueba", "client_secret": "secreto-de-prueba", "redirect_uri": "https://app.test/"}
        self.parche = mock.patch.object(garmin, "_conf", lambda k, d=None: conf.get(k, d))
        self.parche.start()

    def tearDown(self):
        self.parche.stop()

    def _estado(self, url):
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(url).query)
        return q["state"][0], q["code_challenge"][0], q

    def test_enlace_y_vuelta(self):
        url = self.garmin.enlace("uuid-ana", ahora=1000)
        estado, reto, q = self._estado(url)
        self.assertTrue(url.startswith("https://connect.garmin.com/oauth2Confirm?"))
        self.assertEqual(q["code_challenge_method"], ["S256"])
        self.assertNotIn("uuid-ana", url)                      # el id va codificado y firmado
        usuario, verificador = self.garmin.leer_estado(estado, ahora=1100)
        self.assertEqual(usuario, "uuid-ana")
        self.assertTrue(43 <= len(verificador) <= 128)
        import base64, hashlib
        calc = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(calc, reto)                            # PKCE S256 correcto

    def test_estado_manipulado_o_caducado(self):
        estado, _, _ = self._estado(self.garmin.enlace("uuid-ana", ahora=1000))
        with self.assertRaises(ErrorValidacion):
            self.garmin.leer_estado(estado[:-2] + "xx", ahora=1100)
        with self.assertRaises(ErrorValidacion):
            self.garmin.leer_estado(estado, ahora=1000 + 16 * 60)
        with self.assertRaises(ErrorValidacion):
            self.garmin.leer_estado("basura", ahora=1100)


if __name__ == "__main__":
    unittest.main()
