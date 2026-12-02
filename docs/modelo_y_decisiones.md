# Modelo de datos y decisiones

## Del diagrama E-C a las tablas

| Entidad / relación del diagrama | Tabla | Notas |
|---|---|---|
| Categoría | `categoria` | nombre único; edad mínima ≤ edad máxima |
| Temporada | `temporada` | fecha inicio ≤ fecha fin |
| Categoría *realiza* Temporada (N:M) | `categoria_temporada` | |
| Competición *se celebra* en Temporada (N:1) | `competicion` | + `estado` provisional/confirmada |
| Categoría *tiene* Macrociclo (1:N) | `macrociclo` | `#id_equipo` del diagrama → `id_categoria` |
| Macrociclo *se divide en* Mesociclo (1:N) | `mesociclo` | |
| Mesociclo *comprende* Microciclo (1:N) | `microciclo` | una semana; nº de semana único en cada mesociclo |
| Microciclo *incluye* Sesión (1:N) | `sesion` | (microciclo, fecha, foco) único → importar no duplica |
| Sesión *contiene* Actividad (1:N) | `actividad` | tipo: agua / gimnasio / carrera |
| Actividad *es de tipo* … (1:1) | `actividad_agua`, `actividad_gimnasio`, `actividad_carrera` | valores **planificados** |
| Deportista *forma parte* de Categoría (N:1) | `deportista` | DNI con letra de control comprobada |
| Deportista *tiene* Periodo menstrual (1:N) | `periodo_menstrual` | fecha fin vacía = en curso |
| Deportista *realiza* Sesión (N:M) | `realiza` | feedback: RPE real, fatiga, sueño, estrés, estado, color, indicadores, notas |
| **NUEVA** · Deportista *realiza* Actividad (N:M) | `actividad_realizada` | datos **reales** (manuales o Garmin) + archivo GPS |

## Ambigüedades detectadas y cómo se han resuelto

1. **Entrenador sin tabla.** Decisión del grupo (una tabla con una sola fila no tiene sentido). El entrenador se reconoce por su email, que está en los secretos (`[app] entrenadores`). Su cuenta se crea desde Supabase, no desde la app, para que nadie pueda apropiarse de ese email.
2. **Contraseña en Deportista.** No se guarda en nuestras tablas: la gestiona **Supabase Auth** (cifrada, con recuperación de contraseña). `deportista.user_id` enlaza la persona con su cuenta.
3. **`#id_equipo` en Macrociclo.** No existe la entidad Equipo; la relación sale de Categoría, así que es `id_categoria`.
4. **Actividades planificadas vs. reales.** En el diagrama, las actividades cuelgan de la sesión (comunes a todo el grupo), así que no había dónde guardar lo que hizo cada deportista. Decisión del grupo: **plan + datos reales**. Se añade la relación N:M `actividad_realizada`. El atributo «datos gps» pasa aquí, como archivo del deportista en un bucket privado.
5. **Datos desconocidos o provisionales.** Un campo vacío significa *desconocido* (nunca se inventa). Las competiciones tienen `estado` (*provisional* / *confirmada*). Los datos reales que no se conocen se dejan vacíos. El botón «Hecho tal cual lo planificado» copia el plan solo cuando el deportista lo pulsa.
6. **Color del estado e indicadores.** Se calculan en la app (`barbell/reglas.py`) al guardar el feedback y se guardan para conservar el historial.
7. **Gimnasio.** Cada fila de `actividad_gimnasio` es un ejercicio. Una sesión con 3 ejercicios tiene 3 actividades de tipo gimnasio.
8. **Competiciones por temporada, no por categoría.** Así está en el diagrama: todas las categorías de una temporada ven sus competiciones.

## Seguridad y permisos

| Rol | Puede ver | Puede modificar |
|---|---|---|
| **Entrenador** | Todo | Planificación completa; categoría de cada deportista |
| **Deportista** | La planificación de **su** categoría y **sus** datos | Su feedback, sus datos reales, sus archivos GPS, su periodo, peso/altura/objetivo |

- Los permisos se comprueban **en el servidor** (`barbell/servicios.py`), no ocultando botones. El DNI de quien escribe sale siempre de su sesión, nunca del formulario.
- La API pública de Supabase está **cerrada**: RLS activado sin políticas y sin privilegios para `anon`/`authenticated`. Solo el servidor de Streamlit accede a la base de datos.
- Los archivos GPS van a un **bucket privado** (`archivos`). Solo el servidor los sube y descarga, con la clave secreta.
- Las consultas son **parametrizadas**. Las escrituras van en **transacciones**. Los errores nunca muestran valores ni secretos (`hide_parameters=True`, `showErrorDetails = false`).

## Mejoras posibles (no incluidas en la versión 1)

- Rol de **consulta** (solo lectura), por ejemplo para el profesor.
- Usuario de base de datos propio con permisos mínimos, en lugar del usuario `postgres`.
- Importar actividades directamente desde la **API de Garmin** (hace falta la aprobación de Garmin).
- La sesión de la app se pierde al recargar la página: hay que volver a iniciar sesión.
