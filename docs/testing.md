# Testing Strategy

## Test Pyramid
- **Unit Tests** (`tests/unit/`): Fast, isolated tests for `core`, `hazards`, `twin`, `safepath`, and `api` schemas.
- **Integration Tests** (`tests/integration/`): End-to-end pipeline tests using synthetic/fixture GeoTIFFs and road graphs (`tests/fixtures/`).
- **E2E Tests** (`tests/e2e/`): Playwright browser tests against `apps/web` + `packages/api`.

## Commands
- Python: `pytest` (with `ruff check` and `mypy`)
- Frontend: `npm test` / `npx playwright test`
- Hardcode check: `python scripts/check_no_hardcode.py`
