# ShelfSight Engineering Rules

## Coding Standards
- **Python (`server/`):** Target Python 3.12 (`py312`), `ruff` line length 105, lint rules `E, F, I, B, UP, S` (ignoring `S101`, `B008`). Use type annotations, Pydantic strict schemas (`extra="forbid"`), and small single-purpose functions.
- **Dart / Flutter (`app/`):** Follow `package:flutter_lints/flutter.yaml`. Route all rendered text through `tr(context, ...)` and ARB files (`app/assets/l10n/`). Keep theme colors/spacing in `app/lib/core/theme.dart` and business defaults in `app/assets/defaults.json`.
- **PowerShell (`scripts/`):** Use `$ErrorActionPreference = 'Stop'`, parameter validation, and explicit `$LASTEXITCODE` checks on external commands.

## Naming & Configuration
- Backend environment variables use the `SHELFSIGHT_` prefix (with documented aliases in `server/shelfsight/config.py`).
- Business rules and defaults reside solely in `app/assets/defaults.json`; never duplicate defaults in widgets or handlers.

## Testing Rules
- Run `cd server && uv run pytest` (targeted suites during iteration, full suite + `uv run ruff check shelfsight tests` before completion).
- Run `flutter analyze` and `flutter test` when modifying Flutter code.
- Validate container/deploy changes against ignore rules, syntax, and cloud tests (`tests/test_cloud.py`, `tests/test_cloud_entrypoint.py`).

## Never Do List
- **Never** hardcode or bake API keys, Supabase service-role secrets, `.env` files, certificates, or runtime SQLite databases into Docker images, Cloud Build uploads, or client bundles.
- **Never** include `app/.dart_tool`, `app/build`, `runtime/`, or `.env` in `.dockerignore` or `.gcloudignore` build contexts.
- **Never** fabricate observations, pickup/put-back/sales metrics, or unverified test results.
- **Never** bypass owner authentication or rate limits, or echo sensitive inputs in validation/error responses.
