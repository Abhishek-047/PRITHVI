# Operations Runbook

## Local Verification (Current Environment)
1. Run unit tests: `python3.12 -m unittest discover -s tests/unit -v` (31/31 passing).
2. Run hardcode check: `python3.12 scripts/check_no_hardcode.py` (0 violations).
3. Run probe dry-runs: `python3.12 scripts/probes/probe_open_meteo.py --dry-run` (and `probe_stac.py`, `probe_overpass.py`, `probe_cap.py`).

## Deployment (Blocked Until AWS CLI Installed)
1. Install `aws` CLI and `aws-cdk`, and configure credentials (`aws sts get-caller-identity`).
2. `cdk synth` and `cdk deploy` from `infra/` (or `scripts/deploy.sh`).
3. Verify `/v1/health` and run Playwright smoke tests against staging URL.
