# PRITHVI AWS Cost Estimate (vs US$100 Credit Budget)

| Resource | Configuration | Est. Monthly Cost (USD) |
|---|---|---:|
| Amazon S3 (Data + Web) | ~5 GB COGs/graphs + SPA | $0.15 |
| Amazon CloudFront | OAC + SPA/tile caching | $1.00 |
| AWS Lambda (Container) | 1024 MB, on-demand | $4.50 |
| Amazon API Gateway HTTP API | Throttled, 100k req/mo | $0.10 |
| Amazon DynamoDB | On-demand, <1 GB | $0.25 |
| Amazon SNS + CloudWatch | Budget & 5xx alarms | $2.50 |
| **Total estimated monthly cost** | **Serverless-only** | **$8.50** |
