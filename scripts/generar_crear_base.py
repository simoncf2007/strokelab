"""Genera db/crear_base.sql uniendo todas las migraciones en orden.

Así el script de creación de una base nueva y las migraciones nunca se
desalinean: la única fuente de verdad son los archivos de db/migraciones/.

Uso:  python scripts/generar_crear_base.py
"""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
MIGRACIONES = sorted((RAIZ / "db" / "migraciones").glob("*.sql"))

cabecera = (
    "-- =====================================================================\n"
    "--  CREAR UNA BASE NUEVA DE STROKELAB (archivo generado automáticamente)\n"
    "--  Une todas las migraciones de db/migraciones/ en orden.\n"
    "--  No lo edites a mano: edita las migraciones y vuelve a ejecutar\n"
    "--  python scripts/generar_crear_base.py\n"
    "-- =====================================================================\n\n"
)
partes = [cabecera]
for m in MIGRACIONES:
    partes.append(f"\n-- >>>>> {m.name}\n")
    partes.append(m.read_text(encoding="utf-8"))
(RAIZ / "db" / "crear_base.sql").write_text("".join(partes), encoding="utf-8")
print(f"db/crear_base.sql generado con {len(MIGRACIONES)} migración(es).")
