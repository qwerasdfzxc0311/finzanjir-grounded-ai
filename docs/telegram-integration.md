# FINZANJIR Telegram bot integration

This integration adds a Telegram webhook adapter to the existing FastAPI service. It forwards ordinary text questions to the existing `/api/ai/answer` endpoint. It does not add bank connectivity, change risk evaluation, or make authoritative financial decisions.

## Render environment variables

Add these variables to the existing FINZANJIR API web service in Render:

- `TELEGRAM_BOT_TOKEN`: the current token issued by @BotFather. Never commit it to GitHub or paste it into chat.
- `TELEGRAM_WEBHOOK_SECRET`: a random string containing only letters, digits, underscores, or hyphens (1–256 characters). Telegram sends this in its webhook header.
- `TELEGRAM_SETUP_SECRET`: a second, different random string with the same format. Used only to authorize the one-time webhook registration endpoint. Never reuse the webhook secret or bot token.
- `FINZANJIR_PUBLIC_URL`: `https://finzanjir-grounded-ai-api.onrender.com` for the current API service. If omitted, the adapter can use Render's `RENDER_EXTERNAL_URL` value.
- `TELEGRAM_FILE_CHANNEL_ID`: numeric chat ID of the private channel used as the file vault (normally a negative ID beginning with `-100`).
- `TELEGRAM_FILE_ACCESS_CODE`: a separate random access phrase of at least 16 characters. It is not a Telegram user ID and can be used from any Telegram account/device. Never reuse an account password.
- `TELEGRAM_HISTORY_ACCESS_CODE`: a different random phrase of at least 10 characters, used only for the protected `tarix <code>` command. Never reuse the file-channel code.

Do not add either secret to source files, `.env` files committed to Git, or screenshots. After rotating a bot token, update `TELEGRAM_BOT_TOKEN` in Render and register the webhook again.

## Register the webhook

After the branch has been reviewed and deployed to the existing API service, register the webhook by calling the command below. The endpoint also asks Telegram to publish the supported command list (including `/privacy` and `/reset`) in the bot command menu:

```bash
curl -X POST "https://finzanjir-grounded-ai-api.onrender.com/api/telegram/register" \
  -H "X-Finzanjir-Setup-Secret: $TELEGRAM_SETUP_SECRET"
```

Run this from a trusted terminal where the setup secret is held locally, or use an API client that can send the header securely. Do not put the bot token in the URL or command. The server calls Telegram's `setWebhook` API using the token stored in Render.

Webhook endpoint: `POST /api/telegram/webhook`

Telegram must send the `X-Telegram-Bot-Api-Secret-Token` header. The adapter verifies it before processing updates.

## Supported bot commands

- `/start`
- `/help`
- `/about`
- `/project`
- `/signals`
- `/status`
- `/reset` — clear the temporary conversation context for the current chat.
- `/privacy` — explain what is sent to the AI API and the current temporary storage behavior.
- `/kanal <maxfiy_kod>` — create a single-use invite link to the configured private file channel. The link expires after 10 minutes and admits one account only.
- `/tarix <maxfiy_kod>` or `tarix <maxfiy_kod>` — show the latest 20 audit events after checking the separate history code. Sending `tarix` without a code only displays instructions.

Other text messages are sent to the existing FINZANJIR AI answer API. The adapter now passes up to 12 recent user/assistant exchanges to the answer endpoint, allowing short follow-up questions to use recent context. The history is process-local, limited to 500 chats, expires after 24 hours of inactivity, and is cleared by `/reset`. It is not durable: it is lost when the process restarts or the service is redeployed.

## Private file-channel access

The /kanal <maxfiy_kod> command creates a Telegram invite link with a 10-minute expiry and a one-member limit. It does not bind access to a Telegram user ID, so the owner can use the code from another phone or Telegram account. The bot must be an administrator of the private channel and have permission to manage invite links.

Configure both TELEGRAM_FILE_CHANNEL_ID and TELEGRAM_FILE_ACCESS_CODE in the Render API service before using the command. The access code must contain at least 16 characters. Anyone who knows the access code can request an invite link, so keep it private and do not reuse a personal account password. The generated invite link is a bearer credential: whoever uses it first can join. After joining and downloading files, remove the temporary account from the channel if it should no longer have access. The command does not automatically remove members.

This feature only creates channel access links; it does not index, search, or send channel files through the bot. Telegram channel storage and download limits still apply.
## Initial abuse and reliability safeguards

- Per-chat text-question limit: 8 requests per 60 seconds.
- Duplicate Telegram update IDs are ignored for a short process-local window.
- Long AI responses are split into Telegram-sized messages instead of silently truncated.
- Incoming question text sent to the AI endpoint is limited to 1,200 characters.
- The assistant processes private chats only; group and supergroup messages are ignored to avoid shared conversation context.
- The adapter does not intentionally log chat contents or credentials.

When the optional Cloudflare D1 service is configured, update de-duplication and per-chat rate limits use shared durable state across API instances. Without that configuration, both protections remain process-local and reset on restart. The four-minute processing lease gives normal AI responses and multi-part Telegram replies more time to finish before a failed webhook update can be retried; completed update IDs are retained for 24 hours. These controls still need load testing, operational monitoring, and a documented retention/deletion policy before broad public release.

## Safety and deployment

- Keep the bot clearly labeled as a prototype; do not claim access to banks or customer accounts.
- A risk signal is not proof of guilt. The bot must not make authoritative financial or account-blocking decisions.
- Keep the existing API health check at `/api/health`.
- The webhook and setup endpoint use different secret headers and fail closed when configuration is missing or the secrets are identical.

## Optional durable encrypted conversation memory

The default remains process-local memory. Durable storage is **opt-in** and is not active until every setting below is configured and the Cloudflare migration is applied.

1. Apply the D1 migration from `infra/cloudflare/worker`:
   `wrangler d1 migrations apply finzanjir-memory-v1 --remote`
2. Deploy the Worker after setting its service credential:
   `wrangler secret put TELEGRAM_STORE_TOKEN`
   Use a newly generated random value; do not put it in Git or chat.
3. In the Render API service, set:
   - `FINZANJIR_MEMORY_URL`: the deployed HTTPS base URL of the `finzanjir-runtime` Worker.
   - `FINZANJIR_MEMORY_SERVICE_TOKEN`: the same random service credential configured as the Worker secret.
   - `TELEGRAM_MEMORY_ENCRYPTION_KEY`: a Fernet key generated on a trusted device with Python `Fernet.generate_key()`.
   - `TELEGRAM_MEMORY_HASH_KEY`: a separate random secret of at least 32 characters.
4. Restart/redeploy the API service after configuration.

The API encrypts the conversation JSON with Fernet before sending it to the Worker. D1 stores only ciphertext, a keyed HMAC chat identifier, and timestamps; the Telegram chat ID and plaintext conversation are not sent to D1. The Worker accepts only an authenticated service token, enforces a 64 KiB ciphertext limit, and expires records after 24 hours. `/reset` deletes the durable record. The encryption and HMAC keys must be kept separately from the database and never committed.

If the durable-memory settings are absent, the bot uses bounded process-local memory. If only some durable settings are present, the adapter fails closed rather than silently switching storage modes. This feature is not enabled by this code change alone: D1 migration, Worker deployment and Render secrets are separate operator steps. Backups, key rotation/recovery, retention verification, load testing and operational monitoring remain future work. The optional D1 configuration also enables shared update de-duplication and per-chat rate limiting through migrations `0003_telegram_guard_state.sql` and `0004_telegram_chat_serialization.sql`. The Worker also serializes processing per chat so two distinct updates cannot concurrently overwrite the same conversation history. These controls are not active until all pending D1 migrations and Worker/Render secrets are configured.


## Protected Telegram activity history

The audit journal stores Telegram account ID, username, display name, a short action label (not message contents), outcome and timestamp. It retains records for 30 days and returns at most the latest 20 events. The bot never stores the supplied access code or invite URL in the journal.

This requires Cloudflare D1 migrations `0002`–`0005`, a deployed Worker with the `/v1/telegram/audit` endpoint, and separate Render settings `FINZANJIR_AUDIT_URL` (the Worker HTTPS base URL) and `FINZANJIR_AUDIT_SERVICE_TOKEN` (matching the Worker secret `TELEGRAM_STORE_TOKEN`). These audit settings are independent of optional encrypted conversation memory. Set `TELEGRAM_HISTORY_ACCESS_CODE` in Render to a separate value of at least 10 characters. After applying the migration and deploying the Worker/API, register the webhook again so Telegram's command menu includes `/tarix`.

The history code is a shared bearer secret: anyone who knows it can view the journal from any Telegram account. Keep it separate from the channel code, restrict sharing, and rotate it if exposed. Failed/wrong history-code attempts are subject to the bot's per-chat rate limit but do not yet have a separate durable lockout, and channel join/leave events are not yet included; the current journal records bot message activity only.
