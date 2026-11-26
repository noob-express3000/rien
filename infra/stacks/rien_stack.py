"""rien — AWS stack. Serverless only: no NAT, no always-on compute, no provisioned concurrency.

Build the Lambda bundle first:  scripts/build-lambda.sh   (creates build/lambda; no Docker needed)
"""

from __future__ import annotations

from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Duration,
    RemovalPolicy,
    Stack,
    Tags,
)
from aws_cdk import (
    aws_apigatewayv2 as apigw,
)
from aws_cdk import (
    aws_apigatewayv2_integrations as integrations,
)
from aws_cdk import (
    aws_budgets as budgets,
)
from aws_cdk import (
    aws_cloudwatch as cw,
)
from aws_cdk import (
    aws_cloudwatch_actions as cw_actions,
)
from aws_cdk import (
    aws_dynamodb as ddb,
)
from aws_cdk import (
    aws_events as events,
)
from aws_cdk import (
    aws_events_targets as targets,
)
from aws_cdk import (
    aws_iam as iam,
)
from aws_cdk import (
    aws_lambda as _lambda,
)
from aws_cdk import (
    aws_sns as sns,
)
from aws_cdk import (
    aws_sns_subscriptions as subs,
)
from aws_cdk import (
    aws_logs as logs,
)
from aws_cdk import (
    aws_s3 as s3,
)
from aws_cdk import (
    aws_secretsmanager as secrets,
)
from constructs import Construct

ROOT = Path(__file__).resolve().parents[2]


class RienStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        ctx = self.node.try_get_context
        project = ctx("project") or "rien"
        provider = ctx("provider") or "fake"
        bedrock_region = ctx("bedrock_region") or self.region
        Tags.of(self).add("Project", project)

        # ---- storage (AWS-managed encryption; customer-managed KMS only if time permits) ----
        session_table = ddb.Table(
            self, "Sessions", partition_key=ddb.Attribute(name="pk", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="sk", type=ddb.AttributeType.STRING),
            billing_mode=ddb.BillingMode.PAY_PER_REQUEST, time_to_live_attribute="ttl",
            encryption=ddb.TableEncryption.AWS_MANAGED, removal_policy=RemovalPolicy.DESTROY)
        event_table = ddb.Table(
            self, "Events", partition_key=ddb.Attribute(name="session_id", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="ordinal", type=ddb.AttributeType.NUMBER),
            billing_mode=ddb.BillingMode.PAY_PER_REQUEST, time_to_live_attribute="ttl",
            encryption=ddb.TableEncryption.AWS_MANAGED, removal_policy=RemovalPolicy.DESTROY)

        def private_bucket(name: str, **kw) -> s3.Bucket:
            return s3.Bucket(
                self, name, block_public_access=s3.BlockPublicAccess.BLOCK_ALL, enforce_ssl=True,
                encryption=s3.BucketEncryption.S3_MANAGED, removal_policy=RemovalPolicy.DESTROY,
                auto_delete_objects=True, **kw)

        report_bucket = private_bucket(
            "Reports", versioned=True,  # versioning keeps a history of the integrity anchors
            lifecycle_rules=[
                s3.LifecycleRule(prefix="reports/", expiration=Duration.days(3)),
                s3.LifecycleRule(prefix="anchors/", expiration=Duration.days(7),
                                 noncurrent_version_expiration=Duration.days(7)),
            ])
        knowledge_bucket = private_bucket("Knowledge")

        pepper = secrets.Secret(
            self, "InvitePepper", description="HMAC pepper for invite-code hashing",
            generate_secret_string=secrets.SecretStringGenerator(password_length=48, exclude_punctuation=True))

        # ---- compute ----
        log_group = logs.LogGroup(self, "ApiLogs", retention=logs.RetentionDays.ONE_WEEK,
                                  removal_policy=RemovalPolicy.DESTROY)
        bundle = ROOT / "build" / "lambda"
        # Background turns (spec rien-engine-v2, R1): the API function starts a second, asynchronous invocation of itself that thinks
        # for up to ~22 s; API Gateway still cuts a synchronous request at 30 s, so the function's own limit only matters to the
        # worker. The name is fixed so the self-invoke permission needs no circular reference.
        async_turns = ctx("async_turns") or "1"
        fn_name = f"{project}-api"
        fn = _lambda.Function(
            self, "Api", function_name=fn_name, runtime=_lambda.Runtime.PYTHON_3_12, architecture=_lambda.Architecture.ARM_64,
            handler="app.main.handler", code=_lambda.Code.from_asset(str(bundle)),
            # 120 s: a long Analyse runs in a background invocation of this function (ANALYSE_BUDGET_SECONDS 100 + the last step).
            # API requests are still cut at 30 s by API Gateway, and every turn keeps its own 22 to 26 s budget.
            memory_size=1024, timeout=Duration.seconds(120), log_group=log_group,
            environment={
                "ASYNC_TURNS": async_turns, "CANDIDATES": ctx("candidates") or "4",
                "TURN_BUDGET_SECONDS": "22", "MIN_CALL_SECONDS": "6",
                "PROVIDER": provider, "STORAGE": "aws",
                "BEDROCK_REGION": bedrock_region,
                "BEDROCK_ENTITY_MODEL_ID": ctx("entity_model_id") or "",
                "BEDROCK_SMALL_MODEL_ID": ctx("small_model_id") or "",
                "BEDROCK_ANALYSIS_MODEL_ID": ctx("analysis_model_id") or "",
                "BEDROCK_PLAN_MODEL_ID": ctx("plan_model_id") or "",
                # same-turn susceptibility read (DECISIONS #41): off unless the context turns it on
                "SUSCEPTIBILITY_PREREAD": str(ctx("susceptibility_preread") or "0"),
                "BEDROCK_SUSCEPTIBILITY_MODEL_ID": ctx("susceptibility_model_id") or "",
                "BEDROCK_WRITER_MODEL_ID": ctx("writer_model_id") or "",
                "BEDROCK_BACKUP_WRITER_MODEL_ID": ctx("backup_writer_model_id") or "",
                "EXA_SECRET_NAME": ctx("exa_secret_name") or "",
                "BEDROCK_GUARDRAIL_ID": ctx("guardrail_id") or "",
                "BEDROCK_GUARDRAIL_VERSION": ctx("guardrail_version") or "",
                "SESSION_TABLE_NAME": session_table.table_name, "EVENT_TABLE_NAME": event_table.table_name,
                "REPORT_BUCKET_NAME": report_bucket.bucket_name, "KNOWLEDGE_BUCKET_NAME": knowledge_bucket.bucket_name,
                "INVITE_PEPPER_SECRET_ARN": pepper.secret_arn,
                "REQUIRE_INVITE": ctx("require_invite") or "1",  # owner, 2026-11-21: invite codes open everything
                "ALLOWED_ORIGINS": ctx("allowed_origins") or "",
                "MAX_TURNS": "500", "WARNING_TURN": "490", "MAX_INPUT_CHARS": "4000",
                "MAX_OUTPUT_TOKENS": "700", "MAX_CONTEXT_TOKENS": "6000", "RETENTION_HOURS": "72",
                "MODEL_PRICES": ctx("model_prices") or "{}",
                # site-wide estimated model spend per UTC day (backend/app/spend.py); the master code is never stopped
                "DAILY_CAP_USD": str(ctx("daily_cap_usd") or "3"),
            })
        # least privilege: invoke exactly this function, asynchronously (background turns and Analyse)
        fn.add_to_role_policy(iam.PolicyStatement(
            actions=["lambda:InvokeFunction"],
            resources=[f"arn:{self.partition}:lambda:{self.region}:{self.account}:function:{fn_name}"]))
        session_table.grant_read_write_data(fn)
        event_table.grant_read_write_data(fn)
        report_bucket.grant_read_write(fn)
        knowledge_bucket.grant_read(fn)
        pepper.grant_read(fn)
        if ctx("exa_secret_name"):  # least privilege: read exactly this one secret (the suffix is AWS's random tail)
            fn.add_to_role_policy(iam.PolicyStatement(
                actions=["secretsmanager:GetSecretValue"],
                resources=[f"arn:{self.partition}:secretsmanager:{self.region}:{self.account}:secret:{ctx('exa_secret_name')}-*"]))
        if provider == "bedrock":
            guardrail_id = ctx("guardrail_id") or "*"
            fn.add_to_role_policy(iam.PolicyStatement(
                actions=["bedrock:InvokeModel"],
                resources=[f"arn:{self.partition}:bedrock:*::foundation-model/*",
                           f"arn:{self.partition}:bedrock:*:{self.account}:inference-profile/*"]))
            fn.add_to_role_policy(iam.PolicyStatement(
                actions=["bedrock:ApplyGuardrail"],
                resources=[f"arn:{self.partition}:bedrock:{bedrock_region}:{self.account}:guardrail/{guardrail_id}"]))
        if provider == "mantle":
            guardrail_id = ctx("guardrail_id") or "*"
            # OpenAI-compatible inference on bedrock-mantle (only in bedrock_region; data stays there)
            fn.add_to_role_policy(iam.PolicyStatement(
                actions=["bedrock-mantle:CreateInference"], resources=["*"],
                conditions={"StringEquals": {"aws:RequestedRegion": bedrock_region}}))
            # the app refuses to start unless the account's retention mode is "none"
            fn.add_to_role_policy(iam.PolicyStatement(
                actions=["bedrock:GetAccountDataRetention"], resources=["*"]))
            fn.add_to_role_policy(iam.PolicyStatement(
                actions=["bedrock:ApplyGuardrail"],
                resources=[f"arn:{self.partition}:bedrock:{bedrock_region}:{self.account}:guardrail/{guardrail_id}"]))

        # ---- API: HTTP API, throttled; every route needs a session token except create/consent ----
        api = apigw.HttpApi(self, "Http", create_default_stage=False)
        api.add_routes(path="/{proxy+}", methods=[apigw.HttpMethod.ANY],
                       integration=integrations.HttpLambdaIntegration("Lambda", fn))
        api.add_routes(path="/", methods=[apigw.HttpMethod.ANY],
                       integration=integrations.HttpLambdaIntegration("LambdaRoot", fn))
        # The whole site shares a generous limit: a chat polls once a second while a turn runs, so 5 per second (the old limit)
        # throttled everyone once five people were waiting at the same time. The routes that start model work, or check an invite
        # code, get their own small limits, so one script cannot crowd out the chats or guess codes.
        tight = {  # route -> (requests per second, burst)
            "POST /v1/access": (1, 3),
            "POST /v1/study": (1, 3),
            "POST /v1/sessions": (2, 5),
            "POST /v1/sessions/{session_id}/consent": (2, 5),
            "POST /v1/sessions/{session_id}/analyse": (2, 4),
            "POST /v1/sessions/{session_id}/tutor": (2, 4),
            "POST /v1/sessions/{session_id}/quiz/round": (2, 4),
        }
        tight_routes = []
        for i, key in enumerate(tight):
            method, path = key.split(" ", 1)
            tight_routes += api.add_routes(path=path, methods=[apigw.HttpMethod(method)],
                                           integration=integrations.HttpLambdaIntegration(f"LambdaTight{i}", fn))
        stage = apigw.HttpStage(self, "Stage", http_api=api, stage_name="$default", auto_deploy=True,
                                throttle=apigw.ThrottleSettings(rate_limit=50, burst_limit=100))
        for r in tight_routes:  # route settings name routes by key, so the routes must exist before the stage is updated
            stage.node.add_dependency(r)
        stage.node.default_child.add_property_override("RouteSettings", {
            key: {"ThrottlingRateLimit": rate, "ThrottlingBurstLimit": burst} for key, (rate, burst) in tight.items()})
        fn.add_environment("PUBLIC_BASE_URL", stage.url or "")

        # ---- retention: scheduled purge keeps the "up to N hours" promise (DynamoDB TTL can lag days) ----
        purge_minutes = 30
        fn.add_environment("PURGE_INTERVAL_MINUTES", str(purge_minutes))
        events.Rule(self, "PurgeSchedule", description="Delete session data at the end of its retention window",
                    schedule=events.Schedule.rate(Duration.minutes(purge_minutes)),
                    targets=[targets.LambdaFunction(fn, retry_attempts=0)])

        # ---- alarms: failures should be seen, not discovered. They email `budget_email` (set it at deploy time); with no email
        # they still show as ALARM in the CloudWatch console. See docs/RUNBOOK.md. ----
        alert_email = ctx("budget_email") or ""
        alerts = sns.Topic(self, "Alerts", display_name=f"{project} alarms")
        if alert_email:
            alerts.add_subscription(subs.EmailSubscription(alert_email))
        five = Duration.minutes(5)
        for alarm_id, metric, threshold, why in [
            ("LambdaErrors", fn.metric_errors(period=five, statistic="Sum"), 3, "the API function raised 3 or more errors in 5 minutes"),
            ("Api5xx", api.metric_server_error(period=five, statistic="Sum"), 5, "the API returned 5 or more server errors in 5 minutes"),
            ("Throttled", fn.metric_throttles(period=five, statistic="Sum"), 1, "requests were throttled (the account runs out of concurrency)"),
            # API requests only: background turns and analyses run in their own invocations and are allowed to take longer
            ("SlowTurns", api.metric_integration_latency(period=five, statistic="p99"), 27000,
             "the slowest API requests are within 3 s of the 30 s API limit"),
        ]:
            alarm = cw.Alarm(self, alarm_id, metric=metric, threshold=threshold, evaluation_periods=1,
                             comparison_operator=cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
                             treat_missing_data=cw.TreatMissingData.NOT_BREACHING, alarm_description=why)
            alarm.add_alarm_action(cw_actions.SnsAction(alerts))

        # the daily spending cap was reached: say so the same day (billing alerts arrive hours later)
        capped = logs.MetricFilter(self, "CapReachedFilter", log_group=log_group, metric_namespace=project,
                                   metric_name="DailyCapReached", filter_pattern=logs.FilterPattern.literal("DAILY_CAP_REACHED"),
                                   metric_value="1")
        cap_alarm = cw.Alarm(self, "DailyCapReached", metric=capped.metric(period=five, statistic="Sum"), threshold=1,
                             evaluation_periods=1, comparison_operator=cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
                             treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
                             alarm_description="today's spending cap was reached: new chats, Study and Analyse are paused until midnight UTC")
        cap_alarm.add_alarm_action(cw_actions.SnsAction(alerts))

        # ---- cost controls ----
        # Off by default: CloudFormation cannot create AWS::Budgets::Budget in eu-north-1, and the account already has a $100
        # account-wide budget that emails the owner (made in the console). `-c budget_in_stack=1` adds this one where supported.
        email = ctx("budget_email") or ""
        if email and str(ctx("budget_in_stack") or "0") == "1":
            limit = float(ctx("budget_usd") or 100)
            budgets.CfnBudget(
                self, "Budget",
                budget=budgets.CfnBudget.BudgetDataProperty(
                    budget_type="COST", time_unit="MONTHLY", budget_name=f"{project}-monthly",
                    # the whole account, not a tag filter: model calls (Bedrock) carry no Project tag, so a tag-filtered budget
                    # would miss most of the spend
                    budget_limit=budgets.CfnBudget.SpendProperty(amount=limit, unit="USD")),
                notifications_with_subscribers=[
                    budgets.CfnBudget.NotificationWithSubscribersProperty(
                        notification=budgets.CfnBudget.NotificationProperty(
                            notification_type="ACTUAL", comparison_operator="GREATER_THAN",
                            threshold=pct, threshold_type="PERCENTAGE"),
                        subscribers=[budgets.CfnBudget.SubscriberProperty(subscription_type="EMAIL", address=email)])
                    for pct in (25, 50, 75, 100)])

        cdk.CfnOutput(self, "ApiUrl", value=stage.url or "")
        cdk.CfnOutput(self, "SessionTable", value=session_table.table_name)
        cdk.CfnOutput(self, "EventTable", value=event_table.table_name)
        cdk.CfnOutput(self, "ReportBucket", value=report_bucket.bucket_name)
        cdk.CfnOutput(self, "KnowledgeBucket", value=knowledge_bucket.bucket_name)
        cdk.CfnOutput(self, "PepperSecretArn", value=pepper.secret_arn)
        cdk.CfnOutput(self, "FunctionName", value=fn.function_name)
