# FINZANJIR Telegram bot integration

This integration adds a Telegram webhook adapter to the existing FastAPI service. It forwards ordinary text questions to the existing `/api/ai/answer` endpoint. It does not add bank connectivity, change risk evaluation, or make authoritative financial decisions.

## Render environment variables

Add these variables to the existing FINZANJIR API web service in Render:

- `TELEGRAM_BOT_TOKEN`: the current token issued by @BotFather. Never commit it to GitHub or paste it into chat.
- `TELEGRAM_WEBHOOK_SECRET`: a random string containing only letters, digits, underscores, or hyphens (1–256 characters). Telegram sends this in its webhook header.
- `TELEGRAM_SETUP_SECRET`: a second, different random string with the same format. Used only to authorize the one-time webhook registration endpoint. Never reuse the webhook secret or bot token.
- `FINZANJIR_PUBLIC_URL`: `https://finzanjir-grounded-ai-api.onrender.com` for the current API service. If omitted, the adapter can use Render's `RENDER_EXTERNAL_URL` value.

Do not add either secret to source files, `.env` files committed to Git, or screenshots. After rotating a bot token, update `TELEGRAM_BOT_TOKEN` in Render and register the webhook again.

## Register the webhook

After the branch has been reviewed and deployed to the existing API service, register the webhook by calling:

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

Other text messages are sent to the existing FINZANJIR AI answer API. The adapter now passes up to 12 recent user/assistant exchanges to the answer endpoint, allowing short follow-up questions to use recent context. The history is process-local, limited to 500 chats, expires after 24 hours of inactivity, and is cleared by `/reset`. It is not durable: it is lost when the process restarts or the service is redeployed.

## Initial abuse and reliability safeguards

- Per-chat text-question limit: 8 requests per 60 seconds.
- Duplicate Telegram update IDs are ignored for a short process-local window.
- Long AI responses are split into Telegram-sized messages instead of silently truncated.
- Incoming question text sent to the AI endpoint is limited to 1,200 characters.
- The adapter does not intentionally log chat contents or credentials.

These safeguards are process-local and reset on restart. They are not sufficient for a high-volume public launch or multiple service instances. Before broad public release, move conversation state, rate-limit counters, and update de-duplication to a durable shared store (for example, managed Redis or PostgreSQL), add monitoring and a documented retention/deletion policy, and test abuse controls under load.

## Safety and deployment

- Keep the bot clearly labeled as a prototype; do not claim access to banks or customer accounts.
- A risk signal is not proof of guilt. The bot must not make authoritative financial or account-blocking decisions.
- Keep the existing API health check at `/api/health`.
- The webhook and setup endpoint use different secret headers and fail closed when configuration is missing or the secrets are identical.
