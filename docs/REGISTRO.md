# Registro de trabajo

## Decisiones tomadas (no se vuelven a preguntar)

- Tecnologías: Supabase (PostgreSQL, Auth, Storage) + GitHub + Streamlit Community Cloud + Python/SQLAlchemy.
- La app Streamlit **sustituye** a la versión PWA. El artefact queda como prototipo de diseño.
- Accesos: **entrenador** (ve todo y planifica) y **deportistas** (sus datos y la planificación de su categoría).
- Actividades: **plan del entrenador + datos reales de cada deportista** (v1: `actividad_realizada`; v2: `realiza_agua`, `realiza_gimnasio`, `realiza_carrera`).
- Sin tabla Entrenador; la contraseña la gestiona Supabase Auth; `#id_equipo` → `id_categoria`.
- Python 3.12 en Streamlit Cloud. Conexión por *Session pooler* (IPv4, puerto 5432).
- Registro de deportistas sin confirmación por email (para evitar el límite de correos del plan gratuito). La cuenta del entrenador se crea a mano en Supabase.

## Completado

- [x] Revisión del modelo E-C y de sus ambigüedades (`docs/modelo_y_decisiones.md`).
- [x] Migración 0001, script de creación y datos ficticios. Probados en PostgreSQL 16 local: idempotencia, restricciones, API pública cerrada y bucket privado.
- [x] App Streamlit: acceso, perfil, sesiones, feedback con semáforo, datos reales, GPS privado, periodo, temporada, grupo, ficha, planificación, actividades e importación CSV con vista previa.
- [x] 33 pruebas automáticas (reglas, importación, permisos, reintentos, archivos) superadas contra PostgreSQL local.
- [x] Prueba de humo de todas las pantallas para cada rol (sin errores de código).

- [x] GitHub: repositorio público `strokelab`, subido por la web (el entorno de Claude no tiene acceso de escritura a GitHub). La carpeta `.streamlit/config.toml` se creó a mano porque la subida web omite las carpetas que empiezan por punto.
- [x] Supabase: proyecto `barbell` (ref `rzooihjoafiuhzritmwp`, región eu-west-3 París, plan gratuito) creado por Claude con el conector. Migración 0001 y datos de prueba aplicados (106 microciclos, 120 sesiones, 280 actividades). Bucket `archivos` privado y RLS en todas las tablas. El asesor de seguridad solo da avisos informativos «RLS sin políticas», que es lo buscado: la API pública queda cerrada.
- [x] Supabase: *Confirm email* desactivado y cuenta del entrenador creada a mano.
- [x] Streamlit Community Cloud: app desplegada con Python 3.12 y los secretos. Nombre visible: **StrokeLab**.
- [x] Conexión con la base de datos comprobada en los registros de Supabase («Connection authenticated», 03/12/2026).
- [x] Verificación en internet hecha por el usuario el 03/12/2026: inicio y cierre de sesión del entrenador y de un deportista, registro y perfil, feedback con semáforo, datos reales con archivo GPS, panel del grupo y ficha, uso desde el móvil.

- [x] Publicación automática de cambios (09/12/2026): Claude edita la carpeta local `strokelab` y hace el commit y el push con GitHub Desktop; Streamlit publica la nueva versión en 1-2 minutos.
- [x] Cambios por prompt sin tocar el ordenador (10/12/2026): Claude edita el archivo directamente en github.com desde el navegador integrado y hace el commit; Streamlit lo publica solo. Probado (título en naranja y vuelta a blanco).
- [x] Modelo E-C versión 2 (10/12/2026): JSON del Editor E-R (`docs/modelo_EC_strokelab_v2.json`, sin avisos), migración `0002_modelo_v2.sql` (conserva los datos y guarda copia en `copia_0001`), código, datos de prueba y pruebas adaptados. 37 pruebas automáticas correctas en una base nueva y en una copia migrada; todas las pantallas comprobadas para cada rol.

## Incidencias resueltas

- **ModuleNotFoundError: barbell.** Solo se habían subido los archivos sueltos. Se resolvió subiendo las carpetas.
- **"Problema con la base de datos".** El registro de Supabase decía *password authentication failed*: la contraseña de la base de datos estaba escrita entre corchetes `[ ]` en `[database] url`. Se resolvió quitando los corchetes.

## Pendiente / mejoras

- [ ] Cuando se empiece a usar con datos reales: borrar los datos de prueba «(prueba)» (avisando antes de qué se borra).
- [ ] Opcional: rol de solo consulta (profesor), integración con la API de Garmin y usuario de base de datos con permisos mínimos.

---

## Pasos manuales detallados

### 0. GitHub: crear el repositorio y subir el código (3 min)
*(El entorno de Claude no puede autenticarse en GitHub, así que la subida la haces tú desde el navegador.)*
1. Descomprime `strokelab.zip` en tu ordenador.
2. Abre https://github.com/new. **Repository name:** `strokelab`. Elige **Public** (podrá verlo el profesor; no contiene datos ni secretos) o **Private** (también funciona con Streamlit). **No** marques «Add a README». Pulsa **Create repository**.
3. En la página del repositorio vacío, pulsa el enlace **uploading an existing file**.
4. Abre la carpeta descomprimida, selecciona **todo su contenido** (incluida la carpeta `.streamlit`) y arrástralo a la página. Espera a que termine la lista de archivos.
5. En *Commit changes* escribe `StrokeLab v1` → **Commit changes**.
   ✔ Comprobación: en el repositorio ves `app.py`, `requirements.txt` y las carpetas `barbell`, `paginas`, `db` y `.streamlit`.

### A y B. Supabase: proyecto y tablas — ✅ HECHO por Claude (no hace falta repetirlo)

### A. Supabase: crear el proyecto (5 min)
1. Abre https://supabase.com/dashboard y pulsa **New project**.
2. **Name:** `barbell`. En **Database Password**, pulsa **Generate a password** y **guárdala en tu gestor de contraseñas** (es la contraseña de la *base de datos*, no la de tu cuenta). **Region:** una de Europa, por ejemplo *West EU (Ireland)* o *Central EU (Frankfurt)*. Plan **Free**.
3. Pulsa **Create new project** y espera 1-2 minutos.
   ✔ Sabrás que ha terminado cuando el panel del proyecto deje de mostrar «Setting up project».

### B. Supabase: crear las tablas (2 min)
1. Menú izquierdo → **SQL Editor** → **New query**.
2. Pega el contenido de `db/crear_base.sql` → **Run**. ✔ Debe salir *Success*.
3. *(Opcional, para probar con planificación de ejemplo)* Repite con `db/datos_prueba.sql`.
4. ✔ Comprobación: en **Table Editor** deben aparecer `categoria`, `deportista`, `sesion`, etc. En **Storage** debe aparecer el bucket `archivos` marcado como privado.

### C. Supabase: acceso de usuarios (2 min)
1. **Authentication → Sign In / Providers → Email**: desactiva **Confirm email** → **Save**.
2. **Authentication → Users → Add user → Create new user**: el email del entrenador y una contraseña. Marca **Auto Confirm User** → **Create user**.

### D. Streamlit Community Cloud (5 min)
1. Abre https://share.streamlit.io e inicia sesión con **Continue with GitHub** (autoriza el acceso).
2. **Create app** → «Yup, I have an app». Repositorio: `TU-USUARIO/strokelab`, rama `main`, archivo `app.py`. En **App URL** puedes poner, por ejemplo, `strokelab-piraguismo`.
3. **Advanced settings** → **Python version: 3.12**. En **Secrets** pega el contenido de `.streamlit/secrets.toml.example` y sustituye cada valor ficticio:
   - `[database] url`: Supabase → botón **Connect** (arriba) → **Session pooler** → copia la URI y cambia `[YOUR-PASSWORD]` por la contraseña de la base de datos del paso A.
   - `[supabase] url`, `clave_publica` y `clave_secreta`: Supabase → **Settings → API Keys**.
   - `[app] entrenadores`: el email del paso C.2.
4. **Save** → **Deploy**. ✔ En 2-4 minutos aparece la pantalla «STROKELAB · Entrar».
