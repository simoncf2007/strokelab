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


if __name__ == "__main__":
    unittest.main()
