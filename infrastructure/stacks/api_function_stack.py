"""One independently deployable stack per HTTP API function and its IAM routes."""

import re
from pathlib import Path

from aws_cdk import ArnFormat, CfnOutput, Duration, RemovalPolicy, Stack, Token
from aws_cdk import aws_apigatewayv2 as apigateway
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3 as s3
from constructs import Construct

ROOT = Path(__file__).resolve().parents[2]
FUNCTION_NAMES = ("documents", "invoke_runtime")


class APIFunctionStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        function_name: str,
        prefix: str,
        bucket: s3.IBucket | str,
        http_api_id: str,
        http_api_stage: str,
        runtime_arn: str | None = None,
        runtime_qualifier: str = "DEFAULT",
        manage_routes: bool = False,
        code: lambda_.Code | None = None,
        **kwargs,
    ):
        super().__init__(scope, construct_id, **kwargs)
        if function_name not in FUNCTION_NAMES:
            raise ValueError(f"Unsupported API function: {function_name}")
        if not Token.is_unresolved(http_api_id) and not re.fullmatch(r"[a-z0-9]+", http_api_id):
            raise ValueError("http_api_id must be the existing HTTP API ID")
        if http_api_stage != "$default" and not re.fullmatch(
            r"[A-Za-z0-9_-]{1,128}", http_api_stage
        ):
            raise ValueError("http_api_stage must be a stage name or $default")
        if function_name == "invoke_runtime":
            if not runtime_arn or not re.fullmatch(
                r"arn:[a-z0-9-]+:bedrock-agentcore:[a-z0-9-]+:[0-9]{12}:runtime/[A-Za-z0-9_-]+",
                runtime_arn,
            ):
                raise ValueError("runtime_arn must identify the existing AgentCore runtime")
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", runtime_qualifier):
                raise ValueError("Invalid runtime endpoint qualifier")
        if isinstance(bucket, str):
            bucket = s3.Bucket.from_bucket_name(self, "ExistingDocuments", bucket)
        name = f"{prefix}-{function_name.replace('_', '-')}"
        log_group = logs.LogGroup(
            self,
            "Logs",
            log_group_name=f"/aws/lambda/{name}",
            retention=logs.RetentionDays.ONE_WEEK,
            removal_policy=RemovalPolicy.DESTROY,
        )
        role = iam.Role(
            self, "ExecutionRole", assumed_by=iam.ServicePrincipal("lambda.amazonaws.com")
        )
        log_group.grant_write(role)
        self._grant_storage(role, bucket, function_name)
        environment = {"BUCKET_NAME": bucket.bucket_name}
        if function_name == "invoke_runtime":
            environment.update(
                AGENT_RUNTIME_ARN=runtime_arn, AGENT_RUNTIME_QUALIFIER=runtime_qualifier
            )
            role.add_to_policy(
                iam.PolicyStatement(
                    actions=["bedrock-agentcore:InvokeAgentRuntime"],
                    resources=[runtime_arn, f"{runtime_arn}/runtime-endpoint/{runtime_qualifier}"],
                )
            )
        if code is None:
            asset = ROOT / "build" / f"{function_name}.zip"
            if not asset.is_file():
                raise ValueError(f"Missing {asset.name}; run make package before synthesis")
            code = lambda_.Code.from_asset(str(asset))
        self.function = lambda_.Function(
            self,
            "Function",
            function_name=name,
            runtime=lambda_.Runtime.PYTHON_3_12,
            architecture=lambda_.Architecture.X86_64,
            handler=f"functions.{function_name}.handler.lambda_handler",
            code=code,
            role=role,
            log_group=log_group,
            memory_size=256,
            timeout=Duration.seconds(28 if function_name == "invoke_runtime" else 20),
            environment=environment,
        )
        routes = (
            [("Generate", "POST/jobs")]
            if function_name == "invoke_runtime"
            else [
                ("Documents", "POST/documents/upload-url"),
                ("Status", "GET/users/*/jobs/*/status"),
            ]
        )
        for label, route in routes:
            self.function.add_permission(
                f"Allow{label}Route",
                principal=iam.ServicePrincipal("apigateway.amazonaws.com"),
                source_account=self.account,
                source_arn=self.format_arn(
                    service="execute-api",
                    resource=http_api_id,
                    resource_name=f"{http_api_stage}/{route}",
                    arn_format=ArnFormat.SLASH_RESOURCE_NAME,
                ),
            )
        if manage_routes:
            integration = apigateway.CfnIntegration(
                self,
                "Integration",
                api_id=http_api_id,
                integration_type="AWS_PROXY",
                integration_uri=self.function.function_arn,
                payload_format_version="2.0",
                timeout_in_millis=29000,
            )
            for label, route in routes:
                method, path = route.split("/", 1)
                path = path.replace("users/*/jobs/*", "users/{userId}/jobs/{jobId}")
                apigateway.CfnRoute(
                    self,
                    f"{label}Route",
                    api_id=http_api_id,
                    route_key=f"{method} /{path}",
                    authorization_type="AWS_IAM",
                    target=f"integrations/{integration.ref}",
                )
        CfnOutput(self, "FunctionArn", value=self.function.function_arn)
        CfnOutput(self, "FunctionName", value=self.function.function_name)
        CfnOutput(self, "ExecutionRoleArn", value=role.role_arn)
        CfnOutput(self, "BucketName", value=bucket.bucket_name)

    @staticmethod
    def _grant_storage(role: iam.Role, bucket: s3.IBucket, function_name: str) -> None:
        root = "users/*/jobs/*/"
        if function_name == "documents":
            grants = {
                "s3:GetObject": ["inputs/*", "outputs/*", "status.json"],
                "s3:PutObject": ["inputs/*", "intermediate/", "outputs/"],
                "s3:DeleteObject": ["inputs/*"],
            }
        else:
            grants = {
                "s3:GetObject": ["status.json", "inputs/", "intermediate/", "outputs/"],
                "s3:PutObject": ["status.json"],
            }
        for action, suffixes in grants.items():
            role.add_to_policy(
                iam.PolicyStatement(
                    actions=[action],
                    resources=[bucket.arn_for_objects(root + suffix) for suffix in suffixes],
                )
            )
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["s3:ListBucket"],
                resources=[bucket.bucket_arn],
                conditions={
                    "StringLike": {
                        "s3:prefix": [root + "inputs/", root + "status.json"]
                        + ([root + "inputs/*"] if function_name == "documents" else [])
                    }
                },
            )
        )
