CREATE TABLE IF NOT EXISTS telegram_chat_processing_locks (
  chat_key TEXT PRIMARY KEY,
  update_id TEXT NOT NULL,
  lease_until INTEGER NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_telegram_chat_processing_locks_expiry
  ON telegram_chat_processing_locks(expires_at);
