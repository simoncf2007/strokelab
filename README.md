# StrokeLab · App de entrenamiento de piragüismo (Streamlit + Supabase)

App web para que el **entrenador** planifique la temporada por categorías y siga el **semáforo**
de cada deportista, y para que cada **deportista** consulte sus sesiones, envíe su feedback y
registre sus datos reales (incluido el archivo GPS).

| Pieza | Para qué |
|---|---|
| **Supabase** | Base de datos PostgreSQL, inicio de sesión (Supabase Auth) y archivos privados (Storage) |
| **GitHub** | Código e historial de cambios |
| **Streamlit Community Cloud** | Publica la app en internet (gratis) |
| **Python + SQLAlchemy** | Lógica de la app y acceso a la base de datos |

## Estructura

```
app.py                     ← entrada de la app (menú según el rol)
barbell/                   ← lógica (sin interfaz)
  config.py                  lectura de secretos
  db.py                      conexión SQLAlchemy (Session pooler de Supabase)
  supabase_http.py           inicio de sesión y archivos privados
  auth.py                    usuario y rol
  reglas.py                  semáforo, carga, DNI, semanas… (reglas de negocio)
  importacion.py             lectura y validación del CSV de sesiones
  esquema.py                 descripción de las tablas para los formularios
  repositorio.py             consultas SQL parametrizadas
  servicios.py               permisos + reglas + transacciones
paginas/                   ← interfaz Streamlit (acceso, deportista, entrenador, planificación, temporada)
db/
  migraciones/000N_….sql     migraciones (fuente de verdad): 0001 inicial, 0002 modelo E-C v2
  crear_base.sql             base nueva = todas las migraciones (generado)
  datos_prueba.sql           datos FICTICIOS de planificación
tests/                     ← pruebas (reglas, importación, servicios con base de datos)
docs/                      ← modelo, decisiones y registro de trabajo
.streamlit/secrets.toml.example  ← ejemplo de secretos (valores ficticios)
```

## Puesta en marcha (resumen)

1. **Supabase:** crear el proyecto → SQL Editor → ejecutar `db/crear_base.sql` (y, si quieres datos de ejemplo, `db/datos_prueba.sql`).
2. **Supabase Auth:** desactivar *Confirm email* y crear a mano la cuenta del entrenador.
3. **Streamlit Cloud:** *Create app* → este repositorio, rama `main`, archivo `app.py`, Python **3.12** → pegar los secretos.

Los pasos detallados, con enlaces, están en `docs/REGISTRO.md`.

## Secretos (nunca en GitHub)

| Secreto | Qué es | Dónde se consigue |
|---|---|---|
| `[database] url` | Cadena de conexión a PostgreSQL **con la contraseña de la base de datos** | Supabase → botón **Connect** → *Session pooler* |
| `[supabase] url` | URL del proyecto (pública) | Supabase → Settings → API Keys / Data API |
| `[supabase] clave_publica` | Clave publicable `sb_publishable_…` (o `anon`). Solo se usa para iniciar sesión | Supabase → Settings → API Keys |
| `[supabase] clave_secreta` | Clave secreta `sb_secret_…` (o `service_role`). **Solo servidor**: archivos privados | Supabase → Settings → API Keys |
| `[app] entrenadores` | Lista de emails con rol de entrenador | Tú decides |

La **contraseña de tu cuenta de Supabase** (con la que entras en supabase.com) **no** va en ningún sitio de la app.
La **contraseña de la base de datos** solo va dentro de `[database] url`.

## Desarrollo en tu ordenador (opcional)

```bash
python -m venv .venv && .venv\Scripts\activate          # Windows
pip install -r requirements.txt
copy .streamlit\secrets.toml.example .streamlit\secrets.toml   # y rellénalo
streamlit run app.py
```

## Pruebas

```bash
python -m unittest discover -s tests -v
```
Las pruebas con base de datos se activan con `BARBELL_TEST_PSQL` y deben apuntar a una base **de pruebas**, nunca a la de producción.

## Cambios en la base de datos

No edites tablas a mano en producción. Crea una migración nueva `db/migraciones/0003_descripcion.sql`, con su comprobación de «ya aplicada» y su `insert into migraciones_aplicadas`. Después ejecuta `python scripts/generar_crear_base.py` y aplica solo la migración nueva en Supabase.
Antes de una migración que borre datos, descarga una copia (Supabase → Database → Backups o `pg_dump`).

Más detalles del modelo: `docs/modelo_y_decisiones.md`.

> Nota: el nombre de la app es **StrokeLab**. La carpeta de código `barbell/` y el proyecto de Supabase conservan el nombre interno original (cambiarlos no aporta nada y obligaría a migrar).
