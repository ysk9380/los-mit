# Contract: Settings

## Project `.env` (added keys; `.env.example` gets the same with safe defaults)

| Key | Default | Meaning |
|---|---|---|
| `LOSS_MIT_TRACING` | `off` | `on` sends traces to the workbench. Any other value means off. Ignored, and treated as off, when `LOSS_MIT_EVALUATION_MODE=on`. |
| `LOSS_MIT_LANGFUSE_URL` | `http://127.0.0.1:3000` | Workbench address. Must be a loopback address (`127.0.0.1`, `localhost` or `::1`). Any other address turns tracing off with a warning, and the evaluation script refuses to start (FR-017). |
| `LOSS_MIT_LANGFUSE_PUBLIC_KEY` | empty | Project public key. Empty means tracing off, and the evaluation script refuses to start. |
| `LOSS_MIT_LANGFUSE_SECRET_KEY` | empty | Project secret key. Never committed, never logged. |
| `LOSS_MIT_LANGFUSE_TIMEOUT_S` | `2` | Client request timeout. Bounds the shutdown flush. |

Rules:
- The runtime never reads the `LANGFUSE_*` variables the client would pick up by itself. The client is built with explicit arguments, and only when tracing is on.
- `serve.py` still refuses to start without the model settings. Tracing settings never stop it: bad tracing settings turn tracing off with one warning.

## Workbench env file `deploy/langfuse/.env` (git-ignored; `.env.example` committed)

| Key | Meaning |
|---|---|
| `LANGFUSE_IMAGE_TAG` | exact pinned 4.x tag |
| `POSTGRES_PASSWORD`, `CLICKHOUSE_PASSWORD`, `REDIS_AUTH`, `MINIO_ROOT_PASSWORD`, `SALT`, `ENCRYPTION_KEY` (64 hex), `NEXTAUTH_SECRET` | local secrets; `.env.example` says how to generate each one |
| `LANGFUSE_INIT_ORG_ID`, `LANGFUSE_INIT_ORG_NAME`, `LANGFUSE_INIT_PROJECT_ID`, `LANGFUSE_INIT_PROJECT_NAME` | headless set-up of one org and one project (`loss-mit`) |
| `LANGFUSE_INIT_PROJECT_PUBLIC_KEY`, `LANGFUSE_INIT_PROJECT_SECRET_KEY` | must equal `LOSS_MIT_LANGFUSE_PUBLIC_KEY` / `SECRET_KEY` |
| `LANGFUSE_INIT_USER_EMAIL`, `LANGFUSE_INIT_USER_NAME`, `LANGFUSE_INIT_USER_PASSWORD` | the developer's local login to the UI |

Fixed in `compose.yml` (not settable):
- `TELEMETRY_ENABLED=false`
- every published port bound to `127.0.0.1`
- no AI gateway service
