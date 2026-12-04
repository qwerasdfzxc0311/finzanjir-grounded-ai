CREATE TABLE IF NOT EXISTS telegram_update_guard (
  update_id TEXT PRIMARY KEY,
  chat_key TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('processing', 'completed')),
  lease_until INTEGER NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_telegram_update_guard_expiry
  ON telegram_update_guard(expires_at);

CREATE TABLE IF NOT EXISTS telegram_chat_rate_limits (
  chat_key TEXT PRIMARY KEY,
  window_started_at INTEGER NOT NULL,
  request_count INTEGER NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_telegram_chat_rate_limits_expiry
  ON telegram_chat_rate_limits(expires_at);
