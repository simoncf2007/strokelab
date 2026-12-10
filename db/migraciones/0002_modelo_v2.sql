-- =====================================================================
--  Migración 0002 · Modelo E-C versión 2 de StrokeLab
--
--  Se ejecuta UNA vez sobre una base que ya tiene la 0001.
--  CONSERVA los datos: primero guarda una COPIA de las tablas afectadas en
--  el esquema `copia_0001` y después transforma las tablas.
--
--  Cambios del modelo:
--   · Mesociclo, Microciclo y Sesión dependen directamente de Categoría
--     (antes: Macro → Meso → Micro → Sesión). La semana, el mesociclo y el
--     macrociclo de una sesión se deducen ahora por las FECHAS (vista v_sesion).
--   · Sesión: foco_objetivo → objetivo; se quita comentarios.
--   · Subtipos de actividad con clave propia (id_actividadagua, …) y nuevos
--     atributos planificados:
--       agua      → series, descanso, ritmo, distancia estimada (km)
--       gimnasio  → ejercicio, series, repeticiones, descanso, porcentaje
--       carrera   → tiempo (min)
--   · La relación única actividad_realizada se sustituye por tres N:M:
--       realiza_agua      (distancia, velocidades, cadencias, datos GPS)
--       realiza_gimnasio  (peso)
--       realiza_carrera   (distancia, ritmo)
--   · Deportista: se quitan peso y altura (no están en el modelo).
--     La contraseña sigue en Supabase Auth (no en nuestras tablas).
--
--  Si algo falla, toda la migración se deshace (va en una transacción).
-- =====================================================================
begin;

do $$
begin
  if not exists (select 1 from public.migraciones_aplicadas where version = '0001') then
    raise exception 'Falta la migración 0001. No se ha cambiado nada.';
  end if;
  if exists (select 1 from public.migraciones_aplicadas where version = '0002') then
    raise exception 'La migración 0002 ya está aplicada en esta base. No se ha cambiado nada.';
  end if;
end $$;

-- ---------------------------------------------------------------------
-- 1. COPIA RECUPERABLE de todo lo que se va a transformar
-- ---------------------------------------------------------------------
create schema if not exists copia_0001;
revoke all on schema copia_0001 from public, anon, authenticated;
create table copia_0001.deportista          as table public.deportista;
create table copia_0001.mesociclo           as table public.mesociclo;
create table copia_0001.microciclo          as table public.microciclo;
create table copia_0001.sesion              as table public.sesion;
create table copia_0001.actividad_agua      as table public.actividad_agua;
create table copia_0001.actividad_gimnasio  as table public.actividad_gimnasio;
create table copia_0001.actividad_carrera   as table public.actividad_carrera;
create table copia_0001.actividad_realizada as table public.actividad_realizada;

drop view public.v_sesion;

-- ---------------------------------------------------------------------
-- 2. SESIÓN, MICROCICLO y MESOCICLO cuelgan de CATEGORÍA
--    (se rellena id_categoria siguiendo la cadena antigua antes de cortarla)
-- ---------------------------------------------------------------------
alter table public.sesion add column id_categoria bigint references public.categoria on delete cascade;
update public.sesion s set id_categoria = ma.id_categoria
from public.microciclo mi
join public.mesociclo me using (id_mesociclo)
join public.macrociclo ma using (id_macrociclo)
where mi.id_microciclo = s.id_microciclo;

alter table public.microciclo add column id_categoria bigint references public.categoria on delete cascade;
update public.microciclo mi set id_categoria = ma.id_categoria
from public.mesociclo me
join public.macrociclo ma using (id_macrociclo)
where me.id_mesociclo = mi.id_mesociclo;

alter table public.mesociclo add column id_categoria bigint references public.categoria on delete cascade;
update public.mesociclo me set id_categoria = ma.id_categoria
from public.macrociclo ma where ma.id_macrociclo = me.id_macrociclo;

alter table public.sesion alter column id_categoria set not null;
alter table public.sesion drop column id_microciclo;          -- quita también su unique
alter table public.sesion rename column foco_objetivo to objetivo;
alter table public.sesion drop column comentarios;
alter table public.sesion add constraint sesion_unica unique (id_categoria, fecha, objetivo);

alter table public.microciclo alter column id_categoria set not null;
alter table public.microciclo drop column id_mesociclo;
alter table public.microciclo add constraint microciclo_unico unique (id_categoria, fecha_inicio);

alter table public.mesociclo alter column id_categoria set not null;
alter table public.mesociclo drop column id_macrociclo;
alter table public.mesociclo add constraint mesociclo_unico unique (id_categoria, nombre);

create index on public.sesion (id_categoria, fecha);
create index on public.microciclo (id_categoria, fecha_inicio);
create index on public.mesociclo (id_categoria, fecha_inicio);

-- ---------------------------------------------------------------------
-- 3. SUBTIPOS DE ACTIVIDAD con clave propia y atributos del modelo nuevo
-- ---------------------------------------------------------------------
-- Agua: series, descanso, ritmo, distancia estimada (km)
alter table public.actividad_agua drop constraint actividad_agua_pkey;
alter table public.actividad_agua add column id_actividadagua bigint generated always as identity primary key;
alter table public.actividad_agua add constraint actividad_agua_actividad_unica unique (id_actividad);
alter table public.actividad_agua rename column distancia_km to distancia_estimada_km;
alter table public.actividad_agua add column series   int check (series > 0);
alter table public.actividad_agua add column descanso text;
alter table public.actividad_agua add column ritmo    text;
alter table public.actividad_agua
  drop column tiempo, drop column velocidad_media, drop column velocidad_punta,
  drop column cadencia_palada_media, drop column cadencia_palada_punta;

-- Gimnasio: ejercicio, series, repeticiones, descanso, porcentaje
alter table public.actividad_gimnasio drop constraint actividad_gimnasio_pkey;
alter table public.actividad_gimnasio add column id_actividadgimnasio bigint generated always as identity primary key;
alter table public.actividad_gimnasio add constraint actividad_gimnasio_actividad_unica unique (id_actividad);
alter table public.actividad_gimnasio add column porcentaje numeric(5,1) check (porcentaje between 0 and 100);
alter table public.actividad_gimnasio drop column peso_kg;

-- Carrera: tiempo (min)
alter table public.actividad_carrera drop constraint actividad_carrera_pkey;
alter table public.actividad_carrera add column id_actividadcarrera bigint generated always as identity primary key;
alter table public.actividad_carrera add constraint actividad_carrera_actividad_unica unique (id_actividad);
alter table public.actividad_carrera drop column distancia_km, drop column ritmo;

-- ---------------------------------------------------------------------
-- 4. Deportista "realiza" cada tipo de actividad (tres N:M)
-- ---------------------------------------------------------------------
create table public.realiza_agua (
  dni                   text   not null references public.deportista on delete cascade on update cascade,
  id_actividadagua      bigint not null references public.actividad_agua on delete cascade,
  distancia_km          numeric(6,2) check (distancia_km >= 0),
  velocidad_media       numeric(5,2) check (velocidad_media >= 0),        -- km/h
  velocidad_punta       numeric(5,2) check (velocidad_punta >= 0),
  cadencia_palada_media numeric(5,1) check (cadencia_palada_media >= 0),  -- paladas/min
  cadencia_palada_punta numeric(5,1) check (cadencia_palada_punta >= 0),
  datos_gps             text,       -- ruta del archivo en el bucket privado "archivos"
  primary key (dni, id_actividadagua)
);

create table public.realiza_gimnasio (
  dni                  text   not null references public.deportista on delete cascade on update cascade,
  id_actividadgimnasio bigint not null references public.actividad_gimnasio on delete cascade,
  peso_kg              numeric(6,2) check (peso_kg >= 0),
  primary key (dni, id_actividadgimnasio)
);

create table public.realiza_carrera (
  dni                 text   not null references public.deportista on delete cascade on update cascade,
  id_actividadcarrera bigint not null references public.actividad_carrera on delete cascade,
  distancia_km        numeric(6,2) check (distancia_km >= 0),
  ritmo               text,
  primary key (dni, id_actividadcarrera)
);

insert into public.realiza_agua (dni, id_actividadagua, distancia_km, velocidad_media, velocidad_punta,
                                 cadencia_palada_media, cadencia_palada_punta, datos_gps)
select ar.dni, ag.id_actividadagua, ar.distancia_km, ar.velocidad_media, ar.velocidad_punta,
       ar.cadencia_palada_media, ar.cadencia_palada_punta, ar.archivo_gps
from public.actividad_realizada ar join public.actividad_agua ag using (id_actividad);

insert into public.realiza_gimnasio (dni, id_actividadgimnasio, peso_kg)
select ar.dni, gi.id_actividadgimnasio, ar.peso_kg
from public.actividad_realizada ar join public.actividad_gimnasio gi using (id_actividad);

insert into public.realiza_carrera (dni, id_actividadcarrera, distancia_km, ritmo)
select ar.dni, ca.id_actividadcarrera, ar.distancia_km, ar.ritmo
from public.actividad_realizada ar join public.actividad_carrera ca using (id_actividad);

drop table public.actividad_realizada;

-- ---------------------------------------------------------------------
-- 5. Deportista: sin peso ni altura
-- ---------------------------------------------------------------------
alter table public.deportista drop column peso, drop column altura;

-- ---------------------------------------------------------------------
-- 6. VISTA de apoyo: la semana, el mesociclo y el macrociclo de cada
--    sesión se deducen por fecha dentro de su categoría
-- ---------------------------------------------------------------------
create view public.v_sesion with (security_invoker = true) as
select s.id_sesion, s.fecha, s.objetivo, s.rpe_planificado, s.duracion,
       c.id_categoria, c.nombre as categoria,
       mi.id_microciclo, mi.num_semana, mi.fecha_inicio as micro_inicio, mi.fecha_fin as micro_fin,
       me.id_mesociclo, me.nombre as mesociclo,
       ma.id_macrociclo, ma.nombre as macrociclo
from public.sesion s
join public.categoria c on c.id_categoria = s.id_categoria
left join lateral (select * from public.microciclo x where x.id_categoria = s.id_categoria
                   and s.fecha between x.fecha_inicio and x.fecha_fin order by x.fecha_inicio limit 1) mi on true
left join lateral (select * from public.mesociclo x where x.id_categoria = s.id_categoria
                   and s.fecha between x.fecha_inicio and x.fecha_fin order by x.fecha_inicio limit 1) me on true
left join lateral (select * from public.macrociclo x where x.id_categoria = s.id_categoria
                   and s.fecha between x.fecha_inicio and x.fecha_fin order by x.fecha_inicio limit 1) ma on true;

-- ---------------------------------------------------------------------
-- 7. SEGURIDAD: igual que en la 0001 (API pública cerrada)
-- ---------------------------------------------------------------------
do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname in ('public') loop
    execute format('alter table public.%I enable row level security', t);
  end loop;
  for t in select tablename from pg_tables where schemaname = 'copia_0001' loop
    execute format('alter table copia_0001.%I enable row level security', t);
  end loop;
end $$;

revoke all on all tables in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
revoke all on all tables in schema copia_0001 from anon, authenticated;

insert into public.migraciones_aplicadas (version, descripcion)
values ('0002', 'Modelo E-C v2: planificación por categoría y realiza_agua/gimnasio/carrera');

commit;
