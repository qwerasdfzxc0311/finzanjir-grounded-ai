import test from "node:test";
import assert from "node:assert/strict";
import worker from "../infra/cloudflare/worker/src/index.mjs";

test("health endpoint checks D1 and reports import gate closed", async () => {
  const env = {
    DB: { prepare: (sql) => ({ first: async () => {
      assert.equal(sql, "SELECT 1 AS ok");
      return { ok: 1 };
    }}) },
  };
  const response = await worker.fetch(new Request("https://runtime.example/health"), env);
  assert.equal(response.status, 200);
  const body = await response.json();
  assert.equal(body.status, "ok");
  assert.equal(body.durable_metadata, "d1_connected");
  assert.equal(body.personal_data_import, "disabled_until_encryption_backup_and_auth_are_ready");
});

test("unknown routes fail closed", async () => {
  const response = await worker.fetch(new Request("https://runtime.example/private"), { DB: {} });
  assert.equal(response.status, 404);
});


function memoryDb() {
  const rows = new Map();
  return {
    rows,
    prepare(sql) {
      return {
        bind(...args) {
          return {
            async first() {
              if (sql.includes("SELECT history_ciphertext")) {
                const [key, now] = args;
                const row = rows.get(key);
                return row && row.expires_at > now ? { history_ciphertext: row.history_ciphertext } : null;
              }
              return null;
            },
            async run() {
              if (sql.includes("INSERT INTO telegram_chat_memory")) {
                const [chat_key, history_ciphertext, updated_at, expires_at] = args;
                rows.set(chat_key, { history_ciphertext, updated_at, expires_at });
              } else if (sql.includes("DELETE FROM telegram_chat_memory WHERE chat_key = ? AND expires_at")) {
                const [key] = args;
                const row = rows.get(key);
                if (row && row.expires_at <= args[1]) rows.delete(key);
              } else if (sql.includes("DELETE FROM telegram_chat_memory WHERE chat_key = ?")) {
                rows.delete(args[0]);
              }
              return { success: true };
            },
          };
        },
      };
    },
  };
}

test("Telegram memory API requires its separate service token", async () => {
  const env = { DB: memoryDb(), TELEGRAM_STORE_TOKEN: "a-long-test-token" };
  const key = "a".repeat(64);
  const response = await worker.fetch(new Request(`https://runtime.example/v1/telegram/chats/${key}`), env);
  assert.equal(response.status, 401);
});

test("Telegram memory API stores ciphertext and supports read and delete", async () => {
  const env = { DB: memoryDb(), TELEGRAM_STORE_TOKEN: "a-long-test-token" };
  const key = "b".repeat(64);
  const headers = { authorization: "Bearer a-long-test-token", "content-type": "application/json" };
  const put = await worker.fetch(new Request(`https://runtime.example/v1/telegram/chats/${key}`, {
    method: "PUT", headers, body: JSON.stringify({ ciphertext: "fernet-encrypted-payload" }),
  }), env);
  assert.equal(put.status, 200);
  assert.deepEqual(await put.json(), { saved: true });

  const get = await worker.fetch(new Request(`https://runtime.example/v1/telegram/chats/${key}`, {
    headers: { authorization: "Bearer a-long-test-token" },
  }), env);
  assert.equal(get.status, 200);
  assert.deepEqual(await get.json(), { found: true, ciphertext: "fernet-encrypted-payload" });

  const del = await worker.fetch(new Request(`https://runtime.example/v1/telegram/chats/${key}`, {
    method: "DELETE", headers: { authorization: "Bearer a-long-test-token" },
  }), env);
  assert.equal(del.status, 200);
  assert.deepEqual(await del.json(), { deleted: true });
});

test("Telegram memory API rejects malformed keys and oversized ciphertext", async () => {
  const env = { DB: memoryDb(), TELEGRAM_STORE_TOKEN: "a-long-test-token" };
  const headers = { authorization: "Bearer a-long-test-token", "content-type": "application/json" };
  const badKey = await worker.fetch(new Request("https://runtime.example/v1/telegram/chats/not-a-hash", { headers }), env);
  assert.equal(badKey.status, 404);
  const key = "c".repeat(64);
  const oversized = await worker.fetch(new Request(`https://runtime.example/v1/telegram/chats/${key}`, {
    method: "PUT", headers, body: JSON.stringify({ ciphertext: "x".repeat(65537) }),
  }), env);
  assert.equal(oversized.status, 400);
});


function guardDb() {
  const updates = new Map();
  const limits = new Map();
  const locks = new Map();
  return {
    async batch(statements) {
      return Promise.all(statements.map((statement) => statement.run()));
    },
    prepare(sql) {
      return {
        bind(...args) {
          return {
            async first() {
              if (sql.includes("SELECT status, lease_until")) {
                const row = updates.get(args[0]);
                return row ? { status: row.status, lease_until: row.lease_until } : null;
              }
              if (sql.includes("SELECT request_count")) {
                const row = limits.get(args[0]);
                return row ? { request_count: row.request_count } : null;
              }
              return null;
            },
            async run() {
              if (sql.includes("INSERT INTO telegram_chat_processing_locks")) {
                const [chat, updateId, lease, expiry, now] = args;
                const existing = locks.get(chat);
                if (!existing || existing.lease_until <= now) {
                  locks.set(chat, { update_id: updateId, lease_until: lease, expires_at: expiry });
                  return { meta: { changes: 1 } };
                }
                return { meta: { changes: 0 } };
              }
              if (sql.includes("DELETE FROM telegram_chat_processing_locks")) {
                const [chat, updateId] = args;
                const existing = locks.get(chat);
                if (existing && existing.update_id === updateId) locks.delete(chat);
                return { meta: { changes: 1 } };
              }
              if (sql.includes("INSERT INTO telegram_update_guard")) {
                const [id, chat, lease, expiry, now] = args;
                const row = updates.get(id);
                if (!row || (row.status !== "completed" && row.lease_until <= now)) {
                  updates.set(id, { chat_key: chat, status: "processing", lease_until: lease, expires_at: expiry });
                  return { meta: { changes: 1 } };
                }
                return { meta: { changes: 0 } };
              }
              if (sql.includes("INSERT INTO telegram_chat_rate_limits")) {
                const [chat, now, expiry, thresholdA, thresholdB] = args;
                const row = limits.get(chat);
                if (!row) limits.set(chat, { window_started_at: now, request_count: 1, expires_at: expiry });
                else if (row.window_started_at <= thresholdA) {
                  limits.set(chat, { window_started_at: now, request_count: 1, expires_at: expiry });
                } else {
                  limits.set(chat, { ...row, request_count: row.request_count + 1, expires_at: expiry });
                }
                return { meta: { changes: 1 } };
              }
              if (sql.includes("SET status = 'completed', lease_until = 0, expires_at = ?")) {
                const row = updates.get(args[1]);
                if (row && row.chat_key === args[2]) { row.status = "completed"; row.lease_until = 0; row.expires_at = args[0]; }
              } else if (sql.includes("SET status = 'completed', lease_until = 0 WHERE update_id = ?")) {
                const row = updates.get(args[0]);
                if (row) { row.status = "completed"; row.lease_until = 0; }
              } else if (sql.includes("DELETE FROM telegram_update_guard")) {
                const row = updates.get(args[0]);
                if (row && row.chat_key === args[1] && row.status === "processing") updates.delete(args[0]);
              }
              return { meta: { changes: 1 } };
            },
          };
        },
      };
    },
  };
}

test("Telegram durable guard requires the service token", async () => {
  const env = { DB: guardDb(), TELEGRAM_STORE_TOKEN: "guard-test-token" };
  const response = await worker.fetch(new Request(
    `https://runtime.example/v1/telegram/guard/${"d".repeat(64)}`,
    { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ action: "reserve", update_id: 1 }) },
  ), env);
  assert.equal(response.status, 401);
});

test("Telegram durable guard deduplicates updates and applies a shared per-chat limit", async () => {
  const env = { DB: guardDb(), TELEGRAM_STORE_TOKEN: "guard-test-token" };
  const chat = "e".repeat(64);
  const url = `https://runtime.example/v1/telegram/guard/${chat}`;
  const headers = { authorization: "Bearer guard-test-token", "content-type": "application/json" };
  const reserve = async (updateId) => worker.fetch(new Request(url, {
    method: "POST", headers, body: JSON.stringify({ action: "reserve", update_id: updateId, count_rate: true }),
  }), env);

  for (let id = 1; id <= 8; id++) {
    const response = await reserve(id);
    assert.deepEqual(await response.json(), { acquired: true, limited: false });
    const completed = await worker.fetch(new Request(url, {
      method: "POST", headers, body: JSON.stringify({ action: "complete", update_id: id }),
    }), env);
    assert.deepEqual(await completed.json(), { completed: true });
  }
  const ninth = await reserve(9);
  assert.deepEqual(await ninth.json(), { acquired: true, limited: true });

  const duplicate = await reserve(9);
  assert.deepEqual(await duplicate.json(), { acquired: false, duplicate: true });
});

test("Telegram durable guard reports an active reservation as pending", async () => {
  const env = { DB: guardDb(), TELEGRAM_STORE_TOKEN: "guard-test-token" };
  const chat = "f".repeat(64);
  const url = `https://runtime.example/v1/telegram/guard/${chat}`;
  const headers = { authorization: "Bearer guard-test-token", "content-type": "application/json" };
  const request = () => worker.fetch(new Request(url, {
    method: "POST", headers, body: JSON.stringify({ action: "reserve", update_id: 77 }),
  }), env);
  assert.deepEqual(await (await request()).json(), { acquired: true, limited: false });
  assert.deepEqual(await (await request()).json(), { acquired: false, pending: true });
});


test("Telegram durable guard serializes distinct updates from the same chat", async () => {
  const env = { DB: guardDb(), TELEGRAM_STORE_TOKEN: "guard-test-token" };
  const chat = "a".repeat(64);
  const url = `https://runtime.example/v1/telegram/guard/${chat}`;
  const headers = { authorization: "Bearer guard-test-token", "content-type": "application/json" };
  const send = (updateId, action = "reserve") => worker.fetch(new Request(url, {
    method: "POST", headers, body: JSON.stringify({ action, update_id: updateId }),
  }), env);

  assert.deepEqual(await (await send(101)).json(), { acquired: true, limited: false });
  assert.deepEqual(await (await send(102)).json(), { acquired: false, pending: true });
  assert.deepEqual(await (await send(101, "complete")).json(), { completed: true });
  assert.deepEqual(await (await send(102)).json(), { acquired: true, limited: false });
  assert.deepEqual(await (await send(102, "release")).json(), { released: true });
  assert.deepEqual(await (await send(103)).json(), { acquired: true, limited: false });
});
