CREATE TABLE IF NOT EXISTS telegram_chat_memory (
  chat_key TEXT PRIMARY KEY,
  history_ciphertext TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_telegram_chat_memory_expiry
  ON telegram_chat_memory(expires_at);
