# FINZANJIR Cloudflare runtime

This Worker is the first durable coordination layer. It is deliberately fail-closed:
- D1 stores runtime state, queue metadata, audit events and backup manifests.
- The Cron supervisor advances a persisted 60-minute work / 10-minute rest state machine in short invocations. It does not run one continuous 60-minute process.
- It does not import personal content, process bank data, call external AI services, or expose job payloads.
- R2 is not yet enabled in the owner account. No media import or backup mirror is enabled until R2, encryption/key recovery, authenticated API integration and restore tests are complete.
- The public health route returns service readiness only and no personal information.

Apply the migration before deploying:
```sh
wrangler d1 migrations apply finzanjir-memory-v1 --remote
wrangler deploy
```

Free-plan execution is only a scheduler/coordinator. OCR, transcription, media understanding, web research and model inference require separate bounded providers/compute and explicit configuration.

## Telegram encrypted memory API

An optional authenticated API stores encrypted Telegram conversation blobs in D1. The API does not receive plaintext chat IDs or conversation text.

Before enabling it:
- Apply all D1 migrations with `wrangler d1 migrations apply finzanjir-memory-v1 --remote`.
- Configure a strong random Worker secret with `wrangler secret put TELEGRAM_STORE_TOKEN`.
- Deploy the Worker.
- Configure the matching service token, Fernet encryption key, HMAC key and deployed Worker HTTPS URL in the Render API environment as documented in `docs/telegram-integration.md`.

Routes:
- `GET /v1/telegram/chats/{64-char-lowercase-hmac}`
- `PUT /v1/telegram/chats/{64-char-lowercase-hmac}` with JSON `{"ciphertext":"..."}`
- `DELETE /v1/telegram/chats/{64-char-lowercase-hmac}`

All routes require `Authorization: Bearer <TELEGRAM_STORE_TOKEN>`. The Worker stores ciphertext only and expires records after 24 hours. The same optional service exposes authenticated update de-duplication, shared per-chat rate limiting and a per-chat processing lease; apply migrations `0003_telegram_guard_state.sql` and `0004_telegram_chat_serialization.sql` before enabling those controls. This API is not enabled for personal data until the operator completes the separate configuration steps.
