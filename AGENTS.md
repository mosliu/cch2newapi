# Repository Commands

## Backend

- Install/update Python deps: `uv sync`
- Run tests: `uv run pytest`
- Start Web UI/API: `uv run cch2newapi serve --host 127.0.0.1 --port 8000`
- Run sync dry-run: `uv run cch2newapi sync --dry-run`
- Run sync write path: `uv run cch2newapi sync --no-dry-run`

## Config

- Secrets and DSNs belong in `.env`
- Less sensitive UI/testing defaults belong in `config.yaml`
- Runtime logs are written to `logs/cch2newapi.log`

## Frontend

- Vue UI is served as static assets from `src/cch2newapi/web/`
- The page talks to the FastAPI backend on the same origin under `/api/*`

## Testing Notes

- Default test suite stays mock-friendly and does not require live databases
- Live PG/MySQL integration tests require:
  - `CCH2NEWAPI_RUN_INTEGRATION_TESTS=1`
  - `CCH2NEWAPI_TEST_SOURCE_DSN=...`
  - `CCH2NEWAPI_TEST_TARGET_DSN=...`
