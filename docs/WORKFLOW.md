# ShelfSight Development Workflow

Every task follows this strict document-driven loop:

1. Read `docs/RULES.md`, `docs/ARCHITECTURE.md`, and `docs/TASKS.md` before changing files.
2. Pick the next task and mark it `[~]` in `docs/TASKS.md`.
3. Write a concise 3-line plan before editing.
4. Implement the change cleanly, keeping edits small and localized.
5. Run the quality self-check:
   - Matches `RULES.md` and `ARCHITECTURE.md`
   - No duplicate code, dead code, or hardcoded secrets
   - Clear naming, small functions, proper error handling
   - Handles edge cases (empty/invalid/large inputs) and validates inputs safely
6. Run tests, lint, and build checks; fix any failures.
7. Mark the task `[x]` in `docs/TASKS.md` and add any newly discovered tasks.
8. Update affected docs (`DESIGN.md`, `ARCHITECTURE.md`, `SYSTEM_DESIGN.md`, `DECISIONS.md`, `CLOUD_DEPLOYMENT.md` if applicable).
9. Report a concise, plain-language progress update.
