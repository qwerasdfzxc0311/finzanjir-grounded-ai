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
