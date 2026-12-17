#!/usr/bin/env python3
"""AWS CDK application entry point for PRITHVI."""

from __future__ import annotations

import os

import aws_cdk as cdk

from stacks.api import ApiStack
from stacks.budgets import BudgetsStack
from stacks.data import DataStack
from stacks.observability import ObservabilityStack
from stacks.web import WebStack


def main() -> None:
    app = cdk.App()
    env = cdk.Environment(
        account=os.getenv("CDK_DEFAULT_ACCOUNT"),
        region=os.getenv("CDK_DEFAULT_REGION", "ap-south-1"),
    )

    cdk.Tags.of(app).add("project", "prithvi")
    cdk.Tags.of(app).add("managed_by", "cdk")

    BudgetsStack(app, "PrithviBudgetsStack", env=env)
    DataStack(app, "PrithviDataStack", env=env)
    ApiStack(app, "PrithviApiStack", env=env)
    WebStack(app, "PrithviWebStack", env=env)
    ObservabilityStack(app, "PrithviObservabilityStack", env=env)

    app.synth()


if __name__ == "__main__":
    main()
