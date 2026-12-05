CREATE TABLE IF NOT EXISTS telegram_audit_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  username TEXT NOT NULL DEFAULT '',
  display_name TEXT NOT NULL DEFAULT '',
  action TEXT NOT NULL,
  outcome TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_telegram_audit_events_created
  ON telegram_audit_events(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_telegram_audit_events_expiry
  ON telegram_audit_events(expires_at);
