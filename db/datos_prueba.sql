-- =====================================================================
--  DATOS FICTICIOS DE PRUEBA · StrokeLab  (modelo E-C v2: necesita la migración 0002)
--  Solo planificación (sin personas): categorías, una temporada de prueba,
--  competiciones PROVISIONALES sin lugar, macro/meso/microciclos y sesiones
--  con actividades planificadas. Todo lo creado lleva "(prueba)" en el nombre.
--
--  Se puede ejecutar varias veces: si ya existe la temporada de prueba no
--  vuelve a crear nada.  NO lo ejecutes en la base de producción si ya hay
--  una planificación real (solo añade datos, nunca borra).
-- =====================================================================
do $$
declare
  t_id  bigint;
  cat   record;
  me    record;
  wk    date;
  s     record;
  a_id  bigint;
  ej    record;
  lunes_inicial date := date '2026-08-31';   -- lunes de la semana del 1-sep-2026
begin
  if exists (select 1 from temporada where nombre = 'Temporada 2026-27 (prueba)') then
    raise notice 'Los datos de prueba ya estaban cargados. No se ha creado nada.';
    return;
  end if;

  insert into categoria (nombre, edad_minima, edad_maxima) values
    ('Cadete', 15, 16), ('Juvenil', 17, 18)
  on conflict (nombre) do nothing;

  insert into temporada (nombre, fecha_inicio, fecha_fin)
  values ('Temporada 2026-27 (prueba)', date '2026-09-01', date '2027-08-31')
  returning id_temporada into t_id;

  -- Fechas orientativas: quedan como PROVISIONALES y sin lugar (desconocido)
  insert into competicion (nombre, fecha, lugar, distancia, estado, id_temporada) values
    ('Regata autonómica de fondo (prueba)',    date '2027-01-24', null, '5000 m', 'provisional', t_id),
    ('Campeonato de España de Fondo (prueba)', date '2027-03-13', null, '5000 m', 'provisional', t_id),
    ('Campeonato de España de pista (prueba)', date '2027-07-17', null, '200/500/1000 m', 'provisional', t_id);

  for cat in select * from categoria where nombre in ('Cadete', 'Juvenil') loop
    insert into categoria_temporada values (cat.id_categoria, t_id) on conflict do nothing;

    -- Categoría "tiene" Macrociclo, Mesociclo, Microciclo y Sesión (1:N cada una)
    insert into macrociclo (nombre, objetivo, fecha_inicio, fecha_fin, id_categoria) values
      ('Macro 1 · Fondo (prueba)', 'Llegar en forma al Cto. de España de Fondo', date '2026-09-01', date '2027-03-14', cat.id_categoria),
      ('Macro 2 · Pista (prueba)', 'Velocidad y ritmo de competición',           date '2027-03-15', date '2027-08-31', cat.id_categoria);

    insert into mesociclo (nombre, objetivo, fecha_inicio, fecha_fin, id_categoria) values
      ('Introductorio (prueba)',       'Adaptación general y técnica',      date '2026-09-01', date '2026-09-27', cat.id_categoria),
      ('Básico I (prueba)',            'Volumen aeróbico, fuerza general',  date '2026-09-28', date '2026-10-25', cat.id_categoria),
      ('Básico II (prueba)',           'Aeróbico extensivo, fuerza máxima', date '2026-10-26', date '2026-12-20', cat.id_categoria),
      ('Desarrollo (prueba)',          'Umbral y fuerza-resistencia',       date '2026-12-21', date '2027-02-14', cat.id_categoria),
      ('Competitivo · Fondo (prueba)', 'Puesta a punto',                    date '2027-02-15', date '2027-03-14', cat.id_categoria),
      ('Específico pista (prueba)',    'Potencia aeróbica y velocidad',     date '2027-03-15', date '2027-05-30', cat.id_categoria),
      ('Competitivo · Pista (prueba)', 'Campeonatos de pista',              date '2027-05-31', date '2027-08-31', cat.id_categoria);
  end loop;

  -- Un microciclo por semana (lunes-domingo) dentro de cada mesociclo de prueba
  for me in
    select m.* from mesociclo m where m.nombre like '%(prueba)'
  loop
    wk := date_trunc('week', me.fecha_inicio)::date;
    while wk <= me.fecha_fin loop
      insert into microciclo (num_semana, fecha_inicio, fecha_fin, id_categoria)
      values ((wk - lunes_inicial) / 7 + 1, greatest(wk, me.fecha_inicio), least(wk + 6, me.fecha_fin), me.id_categoria);
      wk := wk + 7;
    end loop;
  end loop;

  -- Sesiones de lunes a sábado del 23-nov-2026 al 31-ene-2027
  insert into sesion (fecha, objetivo, rpe_planificado, duracion, id_categoria)
  select d::date, p.objetivo, p.rpe - case when c.nombre = 'Cadete' then 1 else 0 end, p.dur, c.id_categoria
  from categoria c
  cross join generate_series(date '2026-11-23', date '2027-01-31', interval '1 day') d
  join (values
    (1, 'Aeróbico extensivo + fuerza', 6, 110),
    (2, 'Técnica de palada',           5,  90),
    (3, 'Carrera + fuerza',            6,  90),
    (4, 'Umbral anaeróbico',           7, 100),
    (5, 'Fuerza máxima',               6,  75),
    (6, 'Tirada larga',                7, 120)
  ) p(dow, objetivo, rpe, dur) on p.dow = extract(isodow from d)
  where c.nombre in ('Cadete', 'Juvenil')
  on conflict do nothing;

  for s in
    select se.id_sesion, extract(isodow from se.fecha)::int as dow
    from sesion se join v_sesion v using (id_sesion) where v.macrociclo like '%(prueba)'
  loop
    if s.dow in (1, 2, 4, 6) then
      insert into actividad (id_sesion, tipo) values (s.id_sesion, 'agua') returning id_actividad into a_id;
      insert into actividad_agua (id_actividad, series, descanso, ritmo, distancia_estimada_km)
      values (a_id, case s.dow when 2 then 6 when 4 then 4 else 1 end,
              case s.dow when 2 then '1 min' when 4 then '3 min' else null end,
              case s.dow when 4 then '72 pal/min' else '62 pal/min' end,
              case s.dow when 1 then 12 when 2 then 8 when 4 then 10 else 16 end);
    end if;
    if s.dow = 3 then
      insert into actividad (id_sesion, tipo) values (s.id_sesion, 'carrera') returning id_actividad into a_id;
      insert into actividad_carrera (id_actividad, tiempo_min) values (a_id, 40);
    end if;
    if s.dow in (1, 3, 5) then
      for ej in select * from (values ('Press banca', 4, 8, '2 min', 75), ('Remo tumbado', 4, 8, '2 min', 75), ('Dominadas', 4, 6, '2 min', null))
                e(nombre, series, reps, descanso, pct) loop
        insert into actividad (id_sesion, tipo) values (s.id_sesion, 'gimnasio') returning id_actividad into a_id;
        insert into actividad_gimnasio (id_actividad, ejercicio, series, repeticiones, descanso, porcentaje)
        values (a_id, ej.nombre, ej.series, ej.reps, ej.descanso, ej.pct);
      end loop;
    end if;
  end loop;

  raise notice 'Datos de prueba cargados.';
end $$;
