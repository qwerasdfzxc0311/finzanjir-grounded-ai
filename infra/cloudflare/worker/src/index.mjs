const WORK_WINDOW_MS = 60 * 60 * 1000;
const REST_WINDOW_MS = 10 * 60 * 1000;
const LEASE_MS = 4 * 60 * 1000;

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff",
      "referrer-policy": "no-referrer",
    },
  });
}

function iso(ms) {
  return new Date(ms).toISOString();
}

export async function runSupervisorTick(env, nowMs = Date.now()) {
  if (!env?.DB) throw new Error("D1 binding is not configured");
  const now = iso(nowMs);
  try {
    await env.DB.batch([
      env.DB.prepare("DELETE FROM telegram_chat_memory WHERE expires_at <= ?").bind(now),
      env.DB.prepare("DELETE FROM telegram_update_guard WHERE expires_at <= ?").bind(nowMs),
      env.DB.prepare("DELETE FROM telegram_chat_rate_limits WHERE expires_at <= ?").bind(nowMs),
      env.DB.prepare("DELETE FROM telegram_chat_processing_locks WHERE expires_at <= ?").bind(nowMs),
      env.DB.prepare("DELETE FROM telegram_audit_events WHERE expires_at <= ?").bind(nowMs),
    ]);
  } catch (error) {
    // Keep the supervisor available during staged rollout before Telegram migrations are applied.
    console.error("Telegram state expiry cleanup unavailable", error?.message || "unknown error");
  }
  const leaseOwner = crypto.randomUUID();
  const leaseUntil = iso(nowMs + LEASE_MS);

  await env.DB.prepare(
    "INSERT OR IGNORE INTO runtime_state(id, mode, updated_at) VALUES (1, 'work', ?)"
  ).bind(now).run();

  const lease = await env.DB.prepare(`
    UPDATE runtime_state
       SET lease_owner = ?, lease_expires_at = ?, updated_at = ?
     WHERE id = 1
       AND (lease_expires_at IS NULL OR lease_expires_at < ? OR lease_owner = ?)
  `).bind(leaseOwner, leaseUntil, now, now, leaseOwner).run();

  if ((lease?.meta?.changes ?? 0) < 1) return { acquired: false, reason: "lease_held" };

  const row = await env.DB.prepare(
    "SELECT mode, work_started_at, work_deadline, rest_until FROM runtime_state WHERE id = 1"
  ).first();

  let eventType = "supervisor_checkpoint";
  let nextMode = row?.mode || "work";
  if (row?.mode === "paused") {
    eventType = "supervisor_paused";
  } else if (row?.mode === "rest" && row.rest_until && Date.parse(row.rest_until) > nowMs) {
    eventType = "rest_window";
  } else if (row?.mode === "rest") {
    nextMode = "work";
    eventType = "work_window_started";
    await env.DB.prepare(`
      UPDATE runtime_state
         SET mode = 'work', work_started_at = ?, work_deadline = ?,
             rest_until = NULL, last_checkpoint = ?, lease_owner = NULL,
             lease_expires_at = NULL, updated_at = ?
       WHERE id = 1 AND lease_owner = ?
    `).bind(now, iso(nowMs + WORK_WINDOW_MS), now, now, leaseOwner).run();
  } else if (row?.work_deadline && Date.parse(row.work_deadline) <= nowMs) {
    nextMode = "rest";
    eventType = "rest_window_started";
    await env.DB.prepare(`
      UPDATE runtime_state
         SET mode = 'rest', rest_until = ?, lease_owner = NULL,
             lease_expires_at = NULL, updated_at = ?
       WHERE id = 1 AND lease_owner = ?
    `).bind(iso(nowMs + REST_WINDOW_MS), now, leaseOwner).run();
  } else {
    await env.DB.prepare(`
      UPDATE runtime_state
         SET last_checkpoint = ?, lease_owner = NULL,
             lease_expires_at = NULL, updated_at = ?
       WHERE id = 1 AND lease_owner = ?
    `).bind(now, now, leaseOwner).run();
  }

  await env.DB.prepare(`
    INSERT INTO runtime_audit(event_id, event_type, details_json, created_at)
    VALUES (?, ?, ?, ?)
  `).bind(crypto.randomUUID(), eventType, JSON.stringify({ mode: nextMode }), now).run();

  return { acquired: true, mode: nextMode, event: eventType };
}

const TELEGRAM_CHAT_KEY_RE = /^[a-f0-9]{64}$/;
const MAX_CIPHERTEXT_LENGTH = 64 * 1024;
const MEMORY_TTL_MS = 24 * 60 * 60 * 1000;

function safeTokenEqual(provided, expected) {
  if (typeof provided !== "string" || typeof expected !== "string" || provided.length !== expected.length) return false;
  let mismatch = 0;
  for (let i = 0; i < provided.length; i++) mismatch |= provided.charCodeAt(i) ^ expected.charCodeAt(i);
  return mismatch === 0;
}

async function telegramGuardRoute(request, env, url) {
  const match = url.pathname.match(/^\/v1\/telegram\/guard\/([a-f0-9]{64})$/);
  if (!match) return null;
  if (request.method !== "POST") return json({ error: "method_not_allowed" }, 405);
  if (!env?.DB || !env?.TELEGRAM_STORE_TOKEN) return json({ error: "not_configured" }, 503);
  const authorization = request.headers.get("authorization") || "";
  const provided = authorization.startsWith("Bearer ") ? authorization.slice(7) : "";
  if (!safeTokenEqual(provided, env.TELEGRAM_STORE_TOKEN)) return json({ error: "unauthorized" }, 401);

  let body;
  try { body = await request.json(); } catch { return json({ error: "invalid_json" }, 400); }
  const action = body?.action;
  const updateId = body?.update_id;
  if (!["reserve", "complete", "release"].includes(action) ||
      !Number.isSafeInteger(updateId) || updateId < 0) {
    return json({ error: "invalid_guard_request" }, 400);
  }

  const chatKey = match[1];
  const updateKey = String(updateId);
  const now = Date.now();
  if (action === "complete") {
    await env.DB.batch([
      env.DB.prepare(
        "UPDATE telegram_update_guard SET status = 'completed', lease_until = 0, expires_at = ? WHERE update_id = ? AND chat_key = ?"
      ).bind(now + 24 * 60 * 60 * 1000, updateKey, chatKey),
      env.DB.prepare(
        "DELETE FROM telegram_chat_processing_locks WHERE chat_key = ? AND update_id = ?"
      ).bind(chatKey, updateKey),
    ]);
    return json({ completed: true });
  }
  if (action === "release") {
    await env.DB.batch([
      env.DB.prepare(
        "DELETE FROM telegram_update_guard WHERE update_id = ? AND chat_key = ? AND status = 'processing'"
      ).bind(updateKey, chatKey),
      env.DB.prepare(
        "DELETE FROM telegram_chat_processing_locks WHERE chat_key = ? AND update_id = ?"
      ).bind(chatKey, updateKey),
    ]);
    return json({ released: true });
  }

  const reserve = await env.DB.prepare(`
    INSERT INTO telegram_update_guard(update_id, chat_key, status, lease_until, expires_at)
    VALUES (?, ?, 'processing', ?, ?)
    ON CONFLICT(update_id) DO UPDATE SET
      chat_key = excluded.chat_key,
      status = 'processing',
      lease_until = excluded.lease_until,
      expires_at = excluded.expires_at
    WHERE telegram_update_guard.status != 'completed'
      AND telegram_update_guard.lease_until <= ?
  `).bind(updateKey, chatKey, now + 4 * 60 * 1000, now + 24 * 60 * 60 * 1000, now).run();

  if ((reserve?.meta?.changes ?? 0) < 1) {
    const existing = await env.DB.prepare(
      "SELECT status, lease_until FROM telegram_update_guard WHERE update_id = ?"
    ).bind(updateKey).first();
    if (existing?.status === "completed") return json({ acquired: false, duplicate: true });
    return json({ acquired: false, pending: true });
  }

  const lock = await env.DB.prepare(`
    INSERT INTO telegram_chat_processing_locks(chat_key, update_id, lease_until, expires_at)
    VALUES (?, ?, ?, ?)
    ON CONFLICT(chat_key) DO UPDATE SET
      update_id = excluded.update_id,
      lease_until = excluded.lease_until,
      expires_at = excluded.expires_at
    WHERE telegram_chat_processing_locks.lease_until <= ?
  `).bind(chatKey, updateKey, now + 4 * 60 * 1000, now + 24 * 60 * 60 * 1000, now).run();
  if ((lock?.meta?.changes ?? 0) < 1) {
    await env.DB.prepare(
      "DELETE FROM telegram_update_guard WHERE update_id = ? AND chat_key = ? AND status = 'processing'"
    ).bind(updateKey, chatKey).run();
    return json({ acquired: false, pending: true });
  }

  if (body?.count_rate === true) {
    const windowMs = 60 * 1000;
    await env.DB.prepare(`
      INSERT INTO telegram_chat_rate_limits(chat_key, window_started_at, request_count, expires_at)
      VALUES (?, ?, 1, ?)
      ON CONFLICT(chat_key) DO UPDATE SET
        window_started_at = CASE
          WHEN telegram_chat_rate_limits.window_started_at <= ? THEN excluded.window_started_at
          ELSE telegram_chat_rate_limits.window_started_at END,
        request_count = CASE
          WHEN telegram_chat_rate_limits.window_started_at <= ? THEN 1
          ELSE telegram_chat_rate_limits.request_count + 1 END,
        expires_at = excluded.expires_at
    `).bind(chatKey, now, now + 2 * windowMs, now - windowMs, now - windowMs).run();
    const bucket = await env.DB.prepare(
      "SELECT request_count FROM telegram_chat_rate_limits WHERE chat_key = ?"
    ).bind(chatKey).first();
    if ((bucket?.request_count ?? 0) > 8) {
      await env.DB.batch([
        env.DB.prepare(
          "UPDATE telegram_update_guard SET status = 'completed', lease_until = 0 WHERE update_id = ?"
        ).bind(updateKey),
        env.DB.prepare(
          "DELETE FROM telegram_chat_processing_locks WHERE chat_key = ? AND update_id = ?"
        ).bind(chatKey, updateKey),
      ]);
      return json({ acquired: true, limited: true });
    }
  }
  return json({ acquired: true, limited: false });
}

async function telegramMemoryRoute(request, env, url) {
  const match = url.pathname.match(/^\/v1\/telegram\/chats\/([a-f0-9]{64})$/);
  if (!match) return null;
  if (!env?.DB || !env?.TELEGRAM_STORE_TOKEN) return json({ error: "not_configured" }, 503);
  const authorization = request.headers.get("authorization") || "";
  const provided = authorization.startsWith("Bearer ") ? authorization.slice(7) : "";
  if (!safeTokenEqual(provided, env.TELEGRAM_STORE_TOKEN)) return json({ error: "unauthorized" }, 401);

  const chatKey = match[1];
  const now = Date.now();
  const nowIso = iso(now);
  if (request.method === "GET") {
    const row = await env.DB.prepare(
      "SELECT history_ciphertext FROM telegram_chat_memory WHERE chat_key = ? AND expires_at > ?"
    ).bind(chatKey, nowIso).first();
    if (!row) {
      await env.DB.prepare("DELETE FROM telegram_chat_memory WHERE chat_key = ? AND expires_at <= ?")
        .bind(chatKey, nowIso).run();
      return json({ found: false });
    }
    return json({ found: true, ciphertext: row.history_ciphertext });
  }
  if (request.method === "PUT") {
    let body;
    try { body = await request.json(); } catch { return json({ error: "invalid_json" }, 400); }
    const ciphertext = body?.ciphertext;
    if (typeof ciphertext !== "string" || !ciphertext.length || ciphertext.length > MAX_CIPHERTEXT_LENGTH) {
      return json({ error: "invalid_ciphertext" }, 400);
    }
    await env.DB.prepare(`
      INSERT INTO telegram_chat_memory(chat_key, history_ciphertext, updated_at, expires_at)
      VALUES (?, ?, ?, ?)
      ON CONFLICT(chat_key) DO UPDATE SET
        history_ciphertext = excluded.history_ciphertext,
        updated_at = excluded.updated_at,
        expires_at = excluded.expires_at
    `).bind(chatKey, ciphertext, nowIso, iso(now + MEMORY_TTL_MS)).run();
    return json({ saved: true });
  }
  if (request.method === "DELETE") {
    await env.DB.prepare("DELETE FROM telegram_chat_memory WHERE chat_key = ?").bind(chatKey).run();
    return json({ deleted: true });
  }
  return json({ error: "method_not_allowed" }, 405);
}


async function telegramAuditRoute(request, env, url) {
  if (url.pathname !== "/v1/telegram/audit") return null;
  if (!env?.DB || !env?.TELEGRAM_STORE_TOKEN) return json({ error: "not_configured" }, 503);
  const authorization = request.headers.get("authorization") || "";
  const provided = authorization.startsWith("Bearer ") ? authorization.slice(7) : "";
  if (!safeTokenEqual(provided, env.TELEGRAM_STORE_TOKEN)) return json({ error: "unauthorized" }, 401);
  const now = Date.now();
  if (request.method === "POST") {
    let body;
    try { body = await request.json(); } catch { return json({ error: "invalid_json" }, 400); }
    const e = body?.event;
    if (!e || typeof e !== "object" ||
        !Number.isSafeInteger(e.user_id) ||
        typeof e.action !== "string" || e.action.length > 48 ||
        typeof e.outcome !== "string" || e.outcome.length > 48 ||
        typeof e.display_name !== "string" || e.display_name.length > 160 ||
        typeof e.username !== "string" || e.username.length > 64) {
      return json({ error: "invalid_event" }, 400);
    }
    await env.DB.prepare(`
      INSERT INTO telegram_audit_events(user_id, username, display_name, action, outcome, created_at, expires_at)
      VALUES (?, ?, ?, ?, ?, ?, ?)
    `).bind(e.user_id, e.username, e.display_name, e.action, e.outcome, now, now + 30 * 24 * 60 * 60 * 1000).run();
    return json({ saved: true });
  }
  if (request.method === "GET") {
    const rows = await env.DB.prepare(`
      SELECT user_id, username, display_name, action, outcome, created_at
      FROM telegram_audit_events WHERE expires_at > ?
      ORDER BY id DESC LIMIT 20
    `).bind(now).all();
    return json({ events: rows?.results || [] });
  }
  return json({ error: "method_not_allowed" }, 405);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const auditResponse = await telegramAuditRoute(request, env, url);
    if (auditResponse) return auditResponse;
    const guardResponse = await telegramGuardRoute(request, env, url);
    if (guardResponse) return guardResponse;
    const memoryResponse = await telegramMemoryRoute(request, env, url);
    if (memoryResponse) return memoryResponse;
    if (request.method === "GET" && (url.pathname === "/" || url.pathname === "/health")) {
      try {
        await env.DB.prepare("SELECT 1 AS ok").first();
        return json({
          status: "ok",
          service: "finzanjir-runtime",
          durable_metadata: "d1_connected",
          object_storage: "r2_not_enabled",
          scheduler: "cron_configured",
          personal_data_import: "disabled_until_encryption_backup_and_auth_are_ready",
        });
      } catch {
        return json({ status: "degraded", service: "finzanjir-runtime", durable_metadata: "unavailable" }, 503);
      }
    }
    return json({ error: "not_found" }, 404);
  },

  async scheduled(_controller, env, ctx) {
    ctx.waitUntil(runSupervisorTick(env).catch((error) => {
      console.error("FINZANJIR supervisor tick failed", error?.message || "unknown error");
    }));
  },
};
