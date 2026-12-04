# FINZANJIR Telegram bot integration

This integration adds a Telegram webhook adapter to the existing FastAPI service. It forwards ordinary text questions to the existing `/api/ai/answer` endpoint. It does not add bank connectivity, change risk evaluation, or make authoritative financial decisions.

## Render environment variables

Add these variables to the existing FINZANJIR API web service in Render:

- `TELEGRAM_BOT_TOKEN`: the current token issued by @BotFather. Never commit it to GitHub or paste it into chat.
- `TELEGRAM_WEBHOOK_SECRET`: a random string containing only letters, digits, underscores, or hyphens (1–256 characters). Telegram sends this in its webhook header.
- `TELEGRAM_SETUP_SECRET`: a second, different random string with the same format. Used only to authorize the one-time webhook registration endpoint. Never reuse the webhook secret or bot token.
- `FINZANJIR_PUBLIC_URL`: `https://finzanjir-grounded-ai-api.onrender.com` for the current API service. If omitted, the adapter can use Render's `RENDER_EXTERNAL_URL` value.

Do not add either secret to source files, `.env` files committed to Git, or screenshots.

## Register the webhook

After the branch has been reviewed and deployed to the existing API service, register the webhook by calling:

```bash
curl -X POST "https://finzanjir-grounded-ai-api.onrender.com/api/telegram/register" \
  -H "X-Finzanjir-Setup-Secret: $TELEGRAM_SETUP_SECRET"
```

Run this from a trusted terminal where `TELEGRAM_WEBHOOK_SECRET` is set locally, or use an API client that can send the header securely. Do not put the bot token in the URL or command. The server calls Telegram's `setWebhook` API using the token stored in Render.

Webhook endpoint: `POST /api/telegram/webhook`

Telegram must send the `X-Telegram-Bot-Api-Secret-Token` header. The adapter verifies it before processing updates.

## Supported bot commands

- `/start`
- `/help`
- `/about`
- `/project`
- `/signals`
- `/status`

Other text messages are sent to the existing FINZANJIR AI answer API. The current adapter does not persist Telegram chat history between messages.

## Safety and deployment

- Work on branch `feat/telegram-bot-integration`; do not deploy or merge to `main` until CI and review pass.
- Keep the existing API health check at `/api/health`.
- The webhook and setup endpoint use different secret headers and fail closed when configuration is missing or the secrets are identical.
- The bot describes FINZANJIR as a prototype and does not claim access to banks or customer accounts.
- This is an initial integration. Before broad public release, add durable update de-duplication, abuse/rate controls, operational monitoring, and privacy/retention rules.
