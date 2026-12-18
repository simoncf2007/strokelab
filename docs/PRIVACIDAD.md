# StrokeLab – Privacy Policy / Política de privacidad

*Last updated / Última actualización: 18 December 2026*

[English](#english) · [Español](#español)

---

## English

### 1. Who we are
StrokeLab is a **free, non-commercial training application** developed as a university student project (Bachelor's degree in Physical Activity and Sport Sciences – CCAFYD) for a small canoe/kayak training group. It is used only by the athletes of that group and their coach.

- Application: https://strokelab-ih6x8pkxjbdwrredcmchf8.streamlit.app
- Source code: https://github.com/simoncf2007/strokelab
- Contact: open an issue at https://github.com/simoncf2007/strokelab/issues (or ask the coach directly).

### 2. What data we collect
- **Account data:** email address (the password is managed by our authentication provider and is never stored in our tables).
- **Athlete profile:** national ID number (DNI/NIE, used only as an internal identifier), name, surname, sex, date of birth, training goal and category.
- **Training feedback entered by the athlete:** perceived exertion (RPE), fatigue, sleep quality, stress, general state, recovery notes and, for female athletes who choose to use it, menstrual period dates.
- **Training data:** distance, speed, stroke rate, weight lifted, running pace and GPS/activity files (.FIT, .GPX, .TCX).
- **Garmin data (only if the athlete connects their Garmin account):** activity summaries and activity files from the Garmin Connect Activity API (e.g. distance, duration, speed, cadence/stroke rate, heart rate and GPS track of each activity).

### 3. How we use the data
Only to plan and follow the training of the group:
- show each athlete their sessions and their own data;
- show the coach the evolution of each athlete (training load, RPE, a traffic-light fatigue status and charts);
- with Garmin connected, import completed activities automatically so the athlete does not have to type them in.

We do **not** sell, rent or share the data, we do **not** use it for advertising or profiling, and we do **not** send it to analytics or AI providers.

### 4. Legal basis
The athlete's **explicit consent**, given when creating the account and, for Garmin, when authorizing the connection on Garmin's own page. Health-related data (RPE, fatigue, sleep, menstrual dates, heart rate) is processed only with that explicit consent.

### 5. Who can see the data
- The **athlete** sees only their own data.
- The **coach** of the group sees the data of the athletes in the group.
- Nobody else. Permissions are checked on the server; the public database API is closed.

### 6. Where the data is stored (service providers)
- **Supabase** – PostgreSQL database and private file storage (EU region, Paris, France).
- **Streamlit Community Cloud** – hosts the web application that displays the data.
- **GitHub** – hosts only the source code; no personal data.
- **Garmin** – only if the athlete connects their account; governed by Garmin's own privacy policy.

All connections use HTTPS. Activity files are kept in a private storage bucket that is not publicly accessible.

### 7. How long we keep it
While the athlete is part of the group and uses the app. Data is deleted when the athlete asks for it or leaves the group, and in any case when the project ends.

### 8. Garmin connection
Connecting Garmin is **optional**. The athlete can disconnect StrokeLab at any time from the app or from Garmin Connect (*Settings → Connected Apps*). After disconnecting, no new Garmin data is received, and the athlete can ask for the Garmin data already imported to be deleted.

### 9. Your rights
Under the EU General Data Protection Regulation (GDPR) you can ask to access, correct, delete or export your data, to restrict or object to its processing, and to withdraw your consent at any time. Contact us through the channel in section 1. You can also complain to the Spanish Data Protection Agency (www.aepd.es).

### 10. Minors
The app is intended for athletes of the group. Athletes under 14 may only use it with the consent of their parent or legal guardian.

### 11. Changes
Changes to this policy will be published on this page with a new date.

---

## Español

### 1. Quiénes somos
StrokeLab es una **aplicación de entrenamiento gratuita y sin ánimo de lucro**, desarrollada como proyecto universitario de estudiantes del Grado en Ciencias de la Actividad Física y del Deporte (CCAFYD) para un grupo de entrenamiento de piragüismo. Solo la usan los deportistas de ese grupo y su entrenador.

- Aplicación: https://strokelab-ih6x8pkxjbdwrredcmchf8.streamlit.app
- Código: https://github.com/simoncf2007/strokelab
- Contacto: abre una incidencia en https://github.com/simoncf2007/strokelab/issues (o díselo directamente al entrenador).

### 2. Qué datos recogemos
- **Cuenta:** email (la contraseña la gestiona el proveedor de autenticación y nunca se guarda en nuestras tablas).
- **Perfil del deportista:** DNI/NIE (solo como identificador interno), nombre, apellidos, sexo, fecha de nacimiento, objetivo y categoría.
- **Feedback del entrenamiento:** RPE, fatiga, calidad del sueño, estrés, estado general, notas de recuperación y, en las deportistas que decidan usarlo, las fechas del periodo menstrual.
- **Datos de entrenamiento:** distancia, velocidad, cadencia de palada, peso levantado, ritmo de carrera y archivos de actividad/GPS (.FIT, .GPX, .TCX).
- **Datos de Garmin (solo si el deportista conecta su cuenta):** resúmenes y archivos de sus actividades a través de la Activity API de Garmin Connect (distancia, duración, velocidad, cadencia, frecuencia cardiaca y recorrido GPS).

### 3. Para qué los usamos
Solo para planificar y seguir el entrenamiento del grupo: que cada deportista vea sus sesiones y sus datos, que el entrenador vea la evolución de cada uno (carga, RPE, semáforo de fatiga y gráficas) y, con Garmin conectado, importar las actividades automáticamente.

**No** vendemos, alquilamos ni compartimos los datos, **no** los usamos para publicidad ni para elaborar perfiles y **no** los enviamos a proveedores de analítica ni de inteligencia artificial.

### 4. Base legal
El **consentimiento explícito** del deportista al crear su cuenta y, para Garmin, al autorizar la conexión en la página de Garmin. Los datos relacionados con la salud solo se tratan con ese consentimiento.

### 5. Quién puede ver los datos
El **deportista** solo ve los suyos; el **entrenador** del grupo ve los de sus deportistas; nadie más. Los permisos se comprueban en el servidor y la API pública de la base de datos está cerrada.

### 6. Dónde se guardan (proveedores)
**Supabase** (base de datos y almacenamiento privado, región UE, París), **Streamlit Community Cloud** (aloja la aplicación), **GitHub** (solo el código, sin datos personales) y **Garmin** (solo si el deportista conecta su cuenta, según su propia política de privacidad). Todas las conexiones van cifradas (HTTPS) y los archivos se guardan en un almacenamiento privado.

### 7. Cuánto tiempo los guardamos
Mientras el deportista forme parte del grupo y use la app. Se borran cuando lo pida o deje el grupo y, en todo caso, al terminar el proyecto.

### 8. Conexión con Garmin
Es **opcional**. Se puede desconectar en cualquier momento desde la app o desde Garmin Connect (*Configuración → Aplicaciones conectadas*); a partir de ahí no llegan datos nuevos y se puede pedir que se borren los ya importados.

### 9. Tus derechos
Según el Reglamento General de Protección de Datos (RGPD) puedes pedir acceder, rectificar, suprimir o llevarte tus datos, limitar u oponerte a su tratamiento y retirar tu consentimiento en cualquier momento, por el canal del apartado 1. También puedes reclamar ante la Agencia Española de Protección de Datos (www.aepd.es).

### 10. Menores
Los deportistas menores de 14 años solo pueden usar la app con el consentimiento de su madre, padre o tutor legal.

### 11. Cambios
Cualquier cambio se publicará en esta página con una nueva fecha.
