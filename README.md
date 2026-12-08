# finzanjir-grounded-ai

FINZANJIR Grounded AI is an early, synthetic-data-only prototype. It combines a FastAPI backend, a responsive web interface, a canonical project-knowledge corpus, local retrieval, optional hosted language-model providers, and a separate public-web research path.

## Run locally

Use Python 3.11 or later and Node.js for the JavaScript checks. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[test]"
uvicorn finzanjir_api.app:app --reload
```

Open <http://127.0.0.1:8000>. The UI and API are served by the same FastAPI origin, so API requests use the current page's origin and work locally without a separately hard-coded API hostname. The health endpoint is <http://127.0.0.1:8000/api/health>.

Run the test suites with:

```bash
PYTHONPATH=src python -m pytest -q
node --check frontend/app.js
node --check frontend/google-cloud.js
node --check frontend/research.js
node --check infra/cloudflare/worker/src/index.mjs
node --test tests/cloudflare_worker.test.mjs
```

## AI configuration

The prototype works without external AI credentials. Select **Mahalliy** in the AI panel to keep requests on the local grounded path. In **Avtomatik** mode, Gemini and OpenRouter can be enabled as server-side answer providers; the public-research functions can use Tavily and Wikimedia fallbacks. Configure optional keys only in the backend environment (for example, Render service environment settings), never in `frontend/` or browser code:

- `GEMINI_API_KEY`
- `OPENROUTER_API_KEY`
- `TAVILY_API_KEY` (public-web research only)
- `FINZANJIR_LLM_PROVIDER=auto|gemini|openrouter|offline`

Model-generated project answers must cite record IDs from the retrieved context. A response without an allowlisted source ID is discarded in favor of the local grounded fallback, which may abstain when the available evidence is insufficient. Public-web results remain external research and are not written into the canonical knowledge corpus.

## What this prototype does and does not do

The transaction and detector flows accept synthetic scenarios only. The interface can demonstrate the connected synthetic flow, display run history, and answer questions from project knowledge. Cross-bank exchange is disabled in the public prototype. The prototype does not connect to live bank systems, handle real customer/card data, block transactions, or make authoritative fraud or legal decisions. A signal, risk score, or Case is not proof of guilt.

Some integrations (including Google Workspace) require their own server-side OAuth configuration. If the frontend is hosted on a different origin from the API, configure both the backend CORS allowlist and Content Security Policy deliberately; same-origin hosting is the supported default.

## Deployment

`render.yaml` defines a Render web service that installs the package and starts `uvicorn`. Deploy the repository root as one service so the same-origin frontend and API remain connected. Keep optional credentials in the hosting provider's secret environment settings. A successful deployment or passing synthetic tests is not a production-readiness, bank-integration, legal-compliance, or security-audit certification.
