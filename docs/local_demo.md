# Local Demo Guide — PRITHVI

## Starting the Stack
Run the unified dev script from the repository root:
```bash
./scripts/dev.sh
```
This starts:
- **FastAPI Backend**: `http://127.0.0.1:8000` (`uvicorn`)
- **Vite Frontend**: `http://127.0.0.1:5173` (`apps/web/`)

## Verification Commands
- Unit tests: `.venv/bin/pytest tests/unit -q`
- Hardcode check: `.venv/bin/python scripts/check_no_hardcode.py`
- Frontend build: `npm run build` (inside `apps/web/`)
- E2E check: `node tests/e2e/test_no_hardcoded_panels.mjs`

## Guided Tour
Click the **Guided Tour** button in the top bar to step through `config/tour.yaml` across the command-centre panels.
