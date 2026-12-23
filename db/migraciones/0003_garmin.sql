-- =====================================================================
--  Migración 0003 · Conexión con Garmin Connect
--
--  SOLO AÑADE (no borra ni cambia datos existentes):
--   · Nueva entidad «Conexión Garmin» (1:1 con Deportista): el usuario de
--     Garmin y los permisos (tokens OAuth 2.0) de cada deportista conectado.
--   · Nuevo atributo «id_actividad_garmin» en realiza_agua, realiza_gimnasio
--     y realiza_carrera: la actividad de Garmin de la que vienen los datos
--     (único: así la misma actividad nunca se importa dos veces).
--   · Función importar_actividad_garmin(): coloca una actividad que envía
--     Garmin en la actividad planificada de ese día. Solo la puede llamar
--     el servidor (Edge Function con la clave secreta).
--
--  Si algo falla, toda la migración se deshace (va en una transacción).
-- =====================================================================
begin;

do $$
begin
  if not exists (select 1 from public.migraciones_aplicadas where version = '0002') then
    raise exception 'Falta la migración 0002. No se ha cambiado nada.';
  end if;
  if exists (select 1 from public.migraciones_aplicadas where version = '0003') then
    raise exception 'La migración 0003 ya estaba aplicada. No se ha cambiado nada.';
  end if;
end $$;

-- ---------------------------------------------------------------------
-- 1. Entidad «Conexión Garmin» (Deportista 1 —— 1 Conexión Garmin)
-- ---------------------------------------------------------------------
create table public.conexion_garmin (
  dni               text primary key references public.deportista on delete cascade on update cascade,
  id_usuario_garmin text not null unique,          -- «API User ID» de Garmin (no cambia)
  token_acceso      text not null,                 -- secreto: solo lo lee el servidor
  token_refresco    text not null,                 -- secreto: solo lo lee el servidor
  caduca_acceso     timestamptz not null,
  caduca_refresco   timestamptz,
  permisos          text[] not null default '{}',  -- p. ej. {ACTIVITY_EXPORT}
  fecha_conexion    timestamptz not null default now()
);

-- ---------------------------------------------------------------------
-- 2. De qué actividad de Garmin vienen los datos reales
-- ---------------------------------------------------------------------
alter table public.realiza_agua     add column id_actividad_garmin text unique;
alter table public.realiza_gimnasio add column id_actividad_garmin text unique;
alter table public.realiza_carrera  add column id_actividad_garmin text unique;

-- ---------------------------------------------------------------------
-- 3. Importar una actividad que envía Garmin
--    Busca, en la categoría del deportista, una sesión del mismo día con una
--    actividad del mismo tipo y guarda ahí los datos. Devuelve qué ha hecho.
-- ---------------------------------------------------------------------
create or replace function public.importar_actividad_garmin(
  p_usuario_garmin  text,
  p_id_garmin       text,
  p_tipo_garmin     text,
  p_fecha           date,
  p_distancia_km    numeric,
  p_velocidad_media numeric,
  p_velocidad_punta numeric,
  p_ritmo           text
) returns text
language plpgsql
set search_path = public
as $$
declare
  v_dni  text;
  v_cat  bigint;
  v_tipo text;
  v_id   bigint;
  t      text := upper(coalesce(p_tipo_garmin, ''));
begin
  select c.dni, d.id_categoria into v_dni, v_cat
  from conexion_garmin c join deportista d using (dni)
  where c.id_usuario_garmin = p_usuario_garmin;
  if v_dni is null then
    return 'usuario_desconocido';
  end if;

  v_tipo := case
    when t ~ '(KAYAK|PADDL|CANOE|ROW)'                     then 'agua'
    when t ~ 'RUN'                                         then 'carrera'
    when t ~ '(STRENGTH|FITNESS_EQUIPMENT|GYM|HIIT|CARDIO)' then 'gimnasio'
  end;
  if v_tipo is null then
    return 'tipo_no_usado';
  end if;

  if exists (select 1 from realiza_agua     where id_actividad_garmin = p_id_garmin)
  or exists (select 1 from realiza_gimnasio where id_actividad_garmin = p_id_garmin)
  or exists (select 1 from realiza_carrera  where id_actividad_garmin = p_id_garmin) then
    return 'repetida';
  end if;

  if v_tipo = 'agua' then
    select x.id_actividadagua into v_id
    from sesion s join actividad a using (id_sesion) join actividad_agua x using (id_actividad)
    left join realiza_agua r on r.id_actividadagua = x.id_actividadagua and r.dni = v_dni
    where s.id_categoria = v_cat and s.fecha = p_fecha and r.id_actividad_garmin is null
    order by (r.dni is not null), x.id_actividadagua
    limit 1;
    if v_id is null then return 'sin_actividad_planificada'; end if;
    insert into realiza_agua (dni, id_actividadagua, distancia_km, velocidad_media, velocidad_punta, id_actividad_garmin)
    values (v_dni, v_id, round(p_distancia_km, 2), round(p_velocidad_media, 2), round(p_velocidad_punta, 2), p_id_garmin)
    on conflict (dni, id_actividadagua) do update
      set distancia_km = excluded.distancia_km, velocidad_media = excluded.velocidad_media,
          velocidad_punta = excluded.velocidad_punta, id_actividad_garmin = excluded.id_actividad_garmin;

  elsif v_tipo = 'carrera' then
    select x.id_actividadcarrera into v_id
    from sesion s join actividad a using (id_sesion) join actividad_carrera x using (id_actividad)
    left join realiza_carrera r on r.id_actividadcarrera = x.id_actividadcarrera and r.dni = v_dni
    where s.id_categoria = v_cat and s.fecha = p_fecha and r.id_actividad_garmin is null
    order by (r.dni is not null), x.id_actividadcarrera
    limit 1;
    if v_id is null then return 'sin_actividad_planificada'; end if;
    insert into realiza_carrera (dni, id_actividadcarrera, distancia_km, ritmo, id_actividad_garmin)
    values (v_dni, v_id, round(p_distancia_km, 2), p_ritmo, p_id_garmin)
    on conflict (dni, id_actividadcarrera) do update
      set distancia_km = excluded.distancia_km, ritmo = excluded.ritmo, id_actividad_garmin = excluded.id_actividad_garmin;

  else  -- gimnasio: Garmin no envía el peso; se marca como hecha y el peso lo pone el deportista
    select x.id_actividadgimnasio into v_id
    from sesion s join actividad a using (id_sesion) join actividad_gimnasio x using (id_actividad)
    left join realiza_gimnasio r on r.id_actividadgimnasio = x.id_actividadgimnasio and r.dni = v_dni
    where s.id_categoria = v_cat and s.fecha = p_fecha and r.id_actividad_garmin is null
    order by (r.dni is not null), x.id_actividadgimnasio
    limit 1;
    if v_id is null then return 'sin_actividad_planificada'; end if;
    insert into realiza_gimnasio (dni, id_actividadgimnasio, id_actividad_garmin)
    values (v_dni, v_id, p_id_garmin)
    on conflict (dni, id_actividadgimnasio) do update set id_actividad_garmin = excluded.id_actividad_garmin;
  end if;

  return 'importada_' || v_tipo;
end $$;

-- ---------------------------------------------------------------------
-- 4. SEGURIDAD: API pública cerrada; la función solo para el servidor
-- ---------------------------------------------------------------------
alter table public.conexion_garmin enable row level security;
revoke all on public.conexion_garmin from anon, authenticated;
revoke all on function public.importar_actividad_garmin(text, text, text, date, numeric, numeric, numeric, text)
  from public, anon, authenticated;
grant execute on function public.importar_actividad_garmin(text, text, text, date, numeric, numeric, numeric, text)
  to service_role;

insert into public.migraciones_aplicadas (version, descripcion)
values ('0003', 'Conexión con Garmin: entidad conexion_garmin e id_actividad_garmin en realiza_*');

commit;
