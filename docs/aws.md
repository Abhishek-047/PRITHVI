# AWS Infrastructure (`infra/`)

## Target Architecture
- **Storage**: S3 buckets for DEM/weather/hazard rasters and static web assets.
- **Compute**: AWS Lambda (container image) or ECS Fargate for FastAPI backend.
- **API & CDN**: API Gateway + CloudFront distribution.
- **Tagging**: All resources tagged with `Project=PRITHVI` and `Environment=<env>`.

## Safety & Governance
- AWS Budgets alert configured for cost thresholds.
- Least-privilege IAM deploy role; never commit AWS keys or account secrets.
