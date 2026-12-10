# Modelo de datos y decisiones

## Del diagrama E-C (versión 2) a las tablas

El modelo en formato del Editor E-R está en `docs/modelo_EC_strokelab_v2.json` (13 entidades, 16 correspondencias, sin avisos).
La base se pasa de la versión 1 a la 2 con `db/migraciones/0002_modelo_v2.sql`, que conserva los datos y guarda antes una copia en el esquema `copia_0001`.

| Entidad / relación del diagrama | Tabla | Notas |
|---|---|---|
| Categoría | `categoria` | nombre único; edad mínima ≤ edad máxima |
| Temporada | `temporada` | fecha inicio ≤ fecha fin |
| Categoría *realiza* Temporada (N:M) | `categoria_temporada` | |
| Competición *se celebran* en Temporada (N:1) | `competicion` | + `estado` provisional/confirmada |
| Categoría *tiene* Macrociclo (1:N) | `macrociclo` | |
| Categoría *tiene* Mesociclo (1:N) | `mesociclo` | nombre único en cada categoría |
| Categoría *tiene* Microciclo (1:N) | `microciclo` | una semana; una sola por categoría y fecha de inicio |
| Categoría *tiene* Sesión (1:N) | `sesion` | (categoría, fecha, objetivo) único → importar no duplica |
| Sesión *contiene* Actividad (1:N) | `actividad` | tipo: agua / gimnasio / carrera |
| Actividad *es de tipo* … (1:1) | `actividad_agua`, `actividad_gimnasio`, `actividad_carrera` | valores **planificados**; clave propia (`id_actividadagua`, …) |
| Deportista *forma parte* de Categoría (N:1) | `deportista` | DNI con letra de control comprobada |
| Deportista *tiene* Periodo menstrual (1:N) | `periodo_menstrual` | fecha fin vacía = en curso |
| Deportista *realiza* Sesión (N:M) | `realiza` | feedback: RPE real, fatiga, sueño, estrés, estado, color, indicadores, notas |
| Deportista *realiza* Actividad agua (N:M) | `realiza_agua` | distancia, velocidades, cadencias y **datos GPS** (archivo en bucket privado) |
| Deportista *realiza* Actividad gimnasio (N:M) | `realiza_gimnasio` | peso |
| Deportista *realiza* Actividad carrera (N:M) | `realiza_carrera` | distancia y ritmo |

**¿Y la semana de cada sesión?** En la versión 2, macro, meso, microciclo y sesión dependen solo de la categoría. La app los relaciona por **fechas**: la vista `v_sesion` busca, dentro de la misma categoría, el microciclo, el mesociclo y el macrociclo que incluyen la fecha de la sesión. Así se sigue mostrando «Macro 1 · Básico II · Semana 12».

## Ambigüedades detectadas y cómo se han resuelto

1. **Entrenador sin tabla.** Decisión del grupo (una tabla con una sola fila no tiene sentido). El entrenador se reconoce por su email, que está en los secretos (`[app] entrenadores`). Su cuenta se crea desde Supabase, no desde la app, para que nadie pueda apropiarse de ese email.
2. **Contraseña en Deportista.** No se guarda en nuestras tablas: la gestiona **Supabase Auth** (cifrada, con recuperación de contraseña). `deportista.user_id` enlaza la persona con su cuenta.
3. **`#id_categoria` en Temporada.** Categoría–Temporada es N:M, así que la clave va en la tabla de la correspondencia (`categoria_temporada`), no en Temporada. El Editor E-R lo marca como aviso; se ha quitado.
4. **Actividades planificadas vs. reales.** Las actividades cuelgan de la sesión (comunes a todo el grupo) con los valores planificados. Lo que hace cada deportista va en las tres N:M `realiza_agua`, `realiza_gimnasio` y `realiza_carrera`. «Datos gps» es el archivo del deportista, guardado en un bucket privado.
5. **Datos desconocidos o provisionales.** Un campo vacío significa *desconocido* (nunca se inventa). Las competiciones tienen `estado` (*provisional* / *confirmada*). Los datos reales que no se conocen se dejan vacíos. El botón «Hecho tal cual lo planificado» copia el plan solo cuando el deportista lo pulsa.
6. **Color del estado e indicadores.** Se calculan en la app (`barbell/reglas.py`) al guardar el feedback y se guardan para conservar el historial.
7. **Gimnasio.** Cada fila de `actividad_gimnasio` es un ejercicio. Una sesión con 3 ejercicios tiene 3 actividades de tipo gimnasio.
8. **Competiciones por temporada, no por categoría.** Así está en el diagrama: todas las categorías de una temporada ven sus competiciones.

## Seguridad y permisos

| Rol | Puede ver | Puede modificar |
|---|---|---|
| **Entrenador** | Todo | Planificación completa; categoría de cada deportista |
| **Deportista** | La planificación de **su** categoría y **sus** datos | Su feedback, sus datos reales, sus archivos GPS, su periodo, su objetivo |

- Los permisos se comprueban **en el servidor** (`barbell/servicios.py`), no ocultando botones. El DNI de quien escribe sale siempre de su sesión, nunca del formulario.
- La API pública de Supabase está **cerrada**: RLS activado sin políticas y sin privilegios para `anon`/`authenticated`. Solo el servidor de Streamlit accede a la base de datos.
- Los archivos GPS van a un **bucket privado** (`archivos`). Solo el servidor los sube y descarga, con la clave secreta.
- Las consultas son **parametrizadas**. Las escrituras van en **transacciones**. Los errores nunca muestran valores ni secretos (`hide_parameters=True`, `showErrorDetails = false`).

## Mejoras posibles (no incluidas en la versión 1)

- Rol de **consulta** (solo lectura), por ejemplo para el profesor.
- Usuario de base de datos propio con permisos mínimos, en lugar del usuario `postgres`.
- Importar actividades directamente desde la **API de Garmin** (hace falta la aprobación de Garmin).
- La sesión de la app se pierde al recargar la página: hay que volver a iniciar sesión.
