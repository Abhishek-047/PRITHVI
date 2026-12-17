# Tooling & Developer Environment

## Required Tools
- **Python**: 3.12+ (`ruff`, `mypy`, `pytest`, `rasterio`, `geopandas`, `fastapi`)
- **Node.js**: LTS (`npm`, `typescript`, `next`, `playwright`)
- **Cloud & Infra**: `aws` CLI, `aws-cdk`, `docker`
- **VCS & Review**: `gh` CLI, `coderabbit` CLI

## CI/CD
- GitHub Actions (`.github/workflows/ci.yml`) runs lint, type-check, `check_no_hardcode.py`, and unit/integration tests.
