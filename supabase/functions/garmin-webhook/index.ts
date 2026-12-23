// Edge Function «garmin-webhook» · recibe lo que Garmin envía (push).
//
// Dirección que se pone en el portal de Garmin (Activity API → Push, y también
// Deregistrations y User Permissions Change):
//   https://<proyecto>.supabase.co/functions/v1/garmin-webhook?secreto=<GARMIN_WEBHOOK_SECRET>
//
// GARMIN_WEBHOOK_SECRET se guarda en Supabase → Edge Functions → Secrets (nunca en GitHub).
// SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY los pone Supabase automáticamente.
// La función responde enseguida con 200 (si no, Garmin reintenta) y procesa después.
import { createClient } from "jsr:@supabase/supabase-js@2";

const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, {
  auth: { persistSession: false },
});

type Actividad = Record<string, unknown>;

function mismoTexto(a: string, b: string): boolean {
  // comparación en tiempo constante
  const x = new TextEncoder().encode(a), y = new TextEncoder().encode(b);
  let d = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) d |= (x[i] ?? 0) ^ (y[i] ?? 0);
  return d === 0;
}

const num = (v: unknown): number | null => (typeof v === "number" && isFinite(v) ? v : null);

function ritmo(minPorKm: number | null): string | null {
  if (minPorKm === null || minPorKm <= 0) return null;
  let m = Math.floor(minPorKm), s = Math.round((minPorKm - m) * 60);
  if (s === 60) { m += 1; s = 0; }
  return `${m}:${String(s).padStart(2, "0")}`;
}

async function importar(a: Actividad) {
  const inicio = num(a.startTimeInSeconds);
  if (inicio === null || !a.userId) return;
  // fecha LOCAL del deportista (Garmin da el desfase horario aparte)
  const fecha = new Date((inicio + (num(a.startTimeOffsetInSeconds) ?? 0)) * 1000).toISOString().slice(0, 10);
  const metros = num(a.distanceInMeters), vMedia = num(a.averageSpeedInMetersPerSecond),
    vPunta = num(a.maxSpeedInMetersPerSecond);
  const { data, error } = await db.rpc("importar_actividad_garmin", {
    p_usuario_garmin: String(a.userId),
    p_id_garmin: String(a.summaryId ?? a.activityId),
    p_tipo_garmin: String(a.activityType ?? ""),
    p_fecha: fecha,
    p_distancia_km: metros === null ? null : metros / 1000,
    p_velocidad_media: vMedia === null ? null : vMedia * 3.6,
    p_velocidad_punta: vPunta === null ? null : vPunta * 3.6,
    p_ritmo: ritmo(num(a.averagePaceInMinutesPerKilometer)),
  });
  console.log("garmin actividad", a.activityType, fecha, error ? "error " + error.code : data);
}

async function procesar(cuerpo: Record<string, unknown>) {
  const lista = (k: string) => (Array.isArray(cuerpo[k]) ? (cuerpo[k] as Actividad[]) : []);
  for (const a of [...lista("activities"), ...lista("manuallyUpdatedActivities")]) {
    await importar(a);
  }
  for (const d of lista("deregistrations")) {
    if (d.userId) await db.from("conexion_garmin").delete().eq("id_usuario_garmin", String(d.userId));
    console.log("garmin baja de usuario");
  }
  for (const p of lista("userPermissionsChange")) {
    if (p.userId && Array.isArray(p.permissions)) {
      await db.from("conexion_garmin").update({ permisos: p.permissions }).eq("id_usuario_garmin", String(p.userId));
    }
  }
}

Deno.serve(async (req) => {
  const secreto = Deno.env.get("GARMIN_WEBHOOK_SECRET") ?? "";
  const recibido = new URL(req.url).searchParams.get("secreto") ?? "";
  if (!secreto || !mismoTexto(secreto, recibido)) return new Response("no autorizado", { status: 401 });
  if (req.method !== "POST") return new Response("ok");
  let cuerpo: Record<string, unknown>;
  try {
    cuerpo = await req.json();
  } catch {
    return new Response("json no válido", { status: 400 });
  }
  const tarea = procesar(cuerpo).catch((e) => console.error("garmin error", e?.message ?? e));
  // deno-lint-ignore no-explicit-any
  const rt = (globalThis as any).EdgeRuntime;
  if (rt?.waitUntil) rt.waitUntil(tarea); else await tarea;
  return new Response("ok");
});
