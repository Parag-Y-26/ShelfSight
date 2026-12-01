# ShelfSight System Design

## Database Schema
- **Server SQLite (`server/shelfsight/db.py`, WAL mode, foreign keys on):**
  - `objects(id PK, kind, owner, store_id, parent_id, data JSON)` indexed by `(owner, store_id, kind)` — stores `store`, `floor`, `shelf`, `product`, `item`, `calibration`, `monitoring`.
  - `events(id PK, owner, store_id, kind, at, data JSON)` indexed by `(owner, store_id, at)` with `events_immutable` `BEFORE UPDATE` trigger — append-only `visit`, `coverage`, and `inventory_adjustment` ledger.
  - `device_sessions(token_hash PK, owner, expires_at, data JSON)` — hashed opaque session tokens.
  - `pairing(secret_hash PK, expires_at, consumed)` — single-use LAN pairing codes.
  - `product_cache(barcode PK, cached_at, data JSON)` — public Open Food Facts lookup cache.
- **Standalone Mobile SQLite (`shelfsight_standalone_v1.db`):** 10 normalized tables (`stores`, `floors`, `shelves`, `products`, `shelf_items`, `inventory_events`, `camera_calibrations`, `monitoring_sessions`, `visit_events`, `autonomous_decisions`).

## APIs
- **Health & Config:** `GET /health`, `GET /v1/public-config`, `GET /v1/config` (auth).
- **Auth & Sessions:** `POST /v1/pair`, `POST /v1/cloud-session`, `POST /v1/sandbox-session` (when `sandbox_mode=True`), `GET /v1/session`, `DELETE /v1/session`.
- **Stores & Inventory (owner-scoped):** `/v1/stores`, `/v1/stores/{id}/snapshot`, `/v1/stores/{id}/floors`, `/v1/floors/{id}`, `/v1/stores/{id}/shelves`, `/v1/shelves/{id}`, `/v1/shelves/{id}/planogram`, `/v1/stores/{id}/products`, `/v1/products/{id}`, `/v1/products/lookup`, `/v1/shelves/{id}/items`, `/v1/items/{id}`.
- **Vision, Monitoring & Analytics:** `POST /v1/stores/{id}/scan`, `POST /v1/stores/{id}/shelves/{shelf_id}/audit-diff`, `POST /v1/stores/{id}/copilot`, `POST /v1/stores/{id}/calibrations`, `POST /v1/stores/{id}/monitoring`, `POST /v1/monitoring/{id}/stream/ticket`, `WebSocket /v1/monitoring/{id}/stream`, `POST /v1/monitoring/{id}/stop`, `GET /v1/stores/{id}/events`, `GET /v1/stores/{id}/analytics`, `GET /v1/stores/{id}/analytics/export`, `POST /v1/stores/{id}/decisions`.
- **Web App Hosting:** In `cloud_mode` when `settings.web_dir` exists (`/workspace/app/build/web`), FastAPI mounts `StaticFiles(directory=settings.web_dir, html=True)` at `/`.

## Auth & Security
- **Supabase Verification:** `SupabaseVerifier` verifies bearer JWTs over HTTPS against `${SUPABASE_URL}/auth/v1/user`; no dev auth bypass exists.
- **Owner Isolation:** Every store, shelf, item, event, and session query filters by `owner`.
- **Sandbox Isolation:** Each `POST /v1/sandbox-session` mints a random `sandbox_<16-hex>` owner ID and isolated seeded store.
- **Rate Limiting (`RateLimiter`):** IP-keyed sliding window bounds pairing/cloud-session (10/min), sandbox creation (5/min), and AI scan/decision endpoints (10/min), with bounded peer map (4096 keys).
- **Payload & Container Safety:** `BoundedBody` ASGI middleware caps request bodies before parsing; non-root container user `shelfsight` (uid `10001`); `.dockerignore` and `.gcloudignore` exclude `.env`, keys, DBs, and build caches.

## Scaling & Persistence
- Cloud Run runs `workers=1` with `--concurrency=20`, `--max-instances=1`, `--cpu=2`, `--memory=1Gi`.
- SQLite in `SHELFSIGHT_RUNTIME_DIR=/tmp/shelfsight` is ephemeral on Cloud Run restarts/scale-to-zero unless backed by a durable single-writer volume.

## Error Handling
- `RequestValidationError` returns structured 422 field errors without echoing uploaded images or secrets.
- Unhandled server errors return `500 {"detail": "Local server operation failed"}` without stack traces.
- AI provider failures/invalid schemas fail over across configured providers, falling back to `deterministic_policy` for decisions when eligible evidence exists.
