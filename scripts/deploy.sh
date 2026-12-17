#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INFRA_DIR="${ROOT_DIR}/infra"

if ! command -v cdk >/dev/null 2>&1; then
  echo "ERROR: aws-cdk CLI ('cdk') is not installed." >&2
  exit 1
fi
if ! command -v aws >/dev/null 2>&1; then
  echo "ERROR: AWS CLI ('aws') is not installed." >&2
  exit 1
fi

cd "${INFRA_DIR}"
cdk bootstrap
cdk deploy --all --require-approval never
