# Security & Compliance

## Guardrails
- **Zero Secrets in Repo**: Never commit `.env`, AWS keys, or API tokens.
- **Config Validation**: All external inputs validated via Pydantic (`packages/core`) and TypeScript strict types (`apps/web`).
- **CORS & Headers**: Restrict CORS origins in production via `config/deploy.yaml`.
- **IAM**: Least-privilege roles for CI/CD and runtime services.
- **Static Checks**: `scripts/check_no_hardcode.py` (with `config/hardcode_allowlist.txt`) scans `packages/` and `apps/` for AKIA keys, 12-digit AWS account IDs, hardcoded URLs, S3 bucket URIs, and lat/lon literals (currently 0 violations, 3/3 unit tests passing).
- **AWS Blockers**: `aws` CLI and `cdk` are not installed locally; IAM deploy role and SNS budget alert email must be configured before live deployment.
