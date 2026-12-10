from pathlib import Path

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3 as s3
from constructs import Construct

from shared.authorization import AuthorizedJob
from shared.key_resolver import JobKeys
from shared.models import ArtifactType

ROOT = Path(__file__).resolve().parents[2]


class ToolStack(Stack):
    """One stack per function allows independent code deployments."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        tool_name: str,
        prefix: str,
        bucket: s3.IBucket | str,
        dev_user: str,
        dev_jobs: list[str],
        enable_dev_auth: bool,
        code: lambda_.Code | None = None,
        **kwargs,
    ):
        super().__init__(scope, construct_id, **kwargs)
        if isinstance(bucket, str):
            bucket = s3.Bucket.from_bucket_name(self, "ExistingDocuments", bucket)
        function_name = f"{prefix}-{tool_name.replace('_', '-')}"
        log_group = logs.LogGroup(
            self,
            "Logs",
            log_group_name=f"/aws/lambda/{function_name}",
            retention=logs.RetentionDays.ONE_WEEK,
            removal_policy=RemovalPolicy.DESTROY,
        )
        role = iam.Role(
            self, "ExecutionRole", assumed_by=iam.ServicePrincipal("lambda.amazonaws.com")
        )
        log_group.grant_write(role)
        reads, writes, list_prefixes = [], [], []
        for job_id in dev_jobs:
            keys = JobKeys(AuthorizedJob(dev_user, job_id))
            if tool_name == "read_notes":
                reads.append(keys.notes())
            elif tool_name == "read_slide":
                reads.extend(
                    keys.prefix + f"inputs/*.{extension}" for extension in ("png", "jpg", "jpeg")
                )
                list_prefixes.append(keys.prefix + "inputs/*")
            elif tool_name == "read_artifact":
                reads.extend(keys.artifact(kind) for kind in ArtifactType)
            elif tool_name == "save_artifact":
                writes.extend(keys.artifact(kind) for kind in ArtifactType)
            elif tool_name == "generate_pdf":
                reads.append(keys.artifact(ArtifactType.STUDY_GUIDE))
                reads.extend(
                    keys.prefix + f"{folder}/*.{extension}"
                    for folder in ("inputs", "outputs/visuals")
                    for extension in ("png", "jpg", "jpeg")
                )
                writes.append(keys.pdf())
        for action, keys in (("s3:GetObject", reads), ("s3:PutObject", writes)):
            if keys:
                role.add_to_policy(
                    iam.PolicyStatement(
                        actions=[action], resources=[bucket.arn_for_objects(key) for key in keys]
                    )
                )
        if list_prefixes:
            role.add_to_policy(
                iam.PolicyStatement(
                    actions=["s3:ListBucket"],
                    resources=[bucket.bucket_arn],
                    conditions={"StringLike": {"s3:prefix": list_prefixes}},
                )
            )
        if code is None:
            asset = ROOT / "build" / f"{tool_name}.zip"
            if not asset.is_file():
                raise ValueError(f"Missing {asset.name}; run make package before synthesis")
            code = lambda_.Code.from_asset(str(asset))
        self.function = lambda_.Function(
            self,
            "Function",
            function_name=function_name,
            runtime=lambda_.Runtime.PYTHON_3_12,
            architecture=lambda_.Architecture.X86_64,
            handler=f"tools.{tool_name}.handler.lambda_handler",
            code=code,
            role=role,
            log_group=log_group,
            memory_size=1024 if tool_name == "generate_pdf" else 256,
            timeout=Duration.seconds(90 if tool_name == "generate_pdf" else 30),
            environment={
                "BUCKET_NAME": bucket.bucket_name,
                "AUTH_MODE": "single_user_dev" if enable_dev_auth else "deny",
                "DEV_USER_ID": dev_user,
                "DEV_JOB_IDS": ",".join(dev_jobs),
                "MAX_RESPONSE_BYTES": "200000",
                "MAX_ARTIFACT_BYTES": "150000",
                "MAX_IMAGE_BYTES": "5000000",
                "MAX_PDF_BYTES": "10000000",
            },
        )
        CfnOutput(self, "FunctionArn", value=self.function.function_arn)
        CfnOutput(self, "FunctionName", value=self.function.function_name)
        CfnOutput(self, "BucketName", value=bucket.bucket_name)
