#!/usr/bin/env python3
import os

import aws_cdk as cdk
from stacks.rien_stack import RienStack

app = cdk.App()
region = app.node.try_get_context("region") or os.environ.get("CDK_DEFAULT_REGION", "us-east-1")
RienStack(
    app,
    app.node.try_get_context("stack_name") or "rien",
    env=cdk.Environment(account=os.environ.get("CDK_DEFAULT_ACCOUNT"), region=region),
)
app.synth()
