# Troubleshooting Guide

## Common Issues
- **GDAL / Rasterio import errors**: Ensure system GDAL libraries are installed (`brew install gdal` on macOS) and Python 3.12 virtualenv is active.
- **No-hardcode check fails**: Move region bounds, thresholds, or URLs into `config/*.yaml` and load via `packages/core`.
- **AWS CLI auth errors**: Run `aws sts get-caller-identity` to verify active profile; never hardcode credentials.
