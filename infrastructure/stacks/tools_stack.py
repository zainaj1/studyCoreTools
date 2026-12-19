from itertools import product
from pathlib import Path

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_ecr_assets as ecr_assets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3 as s3
from constructs import Construct

from scripts.package_lambdas import IMAGE, IMAGE_TOOL_NAMES
from shared.key_resolver import ARTIFACT_FILENAMES

ROOT = Path(__file__).resolve().parents[2]


def extension_patterns(extensions):
    """S3 keys preserve filename case; IAM resource matching is case-sensitive."""
    return [
        "".join(letters)
        for extension in extensions
        for letters in product(*[(letter.lower(), letter.upper()) for letter in extension])
    ]


def function_suffix(tool_name):
    """Lambda cannot turn a ZIP function into an image, so the new renderer has a new name."""
    return "render-pdf" if tool_name == "generate_pdf" else tool_name.replace("_", "-")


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
        auth_mode: str = "runtime",
        code: lambda_.Code | None = None,
        image_folder: Path = ROOT / "build" / IMAGE,
        **kwargs,
    ):
        super().__init__(scope, construct_id, **kwargs)
        if auth_mode not in {"deny", "runtime"}:
            raise ValueError("auth_mode must be deny or runtime")
        if isinstance(bucket, str):
            bucket = s3.Bucket.from_bucket_name(self, "ExistingDocuments", bucket)
        function_name = f"{prefix}-{function_suffix(tool_name)}"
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
        job_prefix = "users/*/jobs/*/"
        artifacts = [
            job_prefix + "intermediate/" + name.format(content_hash="*")
            for name in ARTIFACT_FILENAMES.values()
        ]
        if tool_name == "read_notes":
            reads.extend(
                job_prefix + f"inputs/*.{extension}" for extension in extension_patterns(("txt",))
            )
        elif tool_name == "list_inputs":
            reads.append(job_prefix + "inputs/*")
            list_prefixes.append(job_prefix + "inputs/")
        elif tool_name == "read_slide":
            reads.extend(
                job_prefix + f"inputs/*.{extension}"
                for extension in extension_patterns(("png", "jpg", "jpeg", "pdf"))
            )
            list_prefixes.append(job_prefix + "inputs/*")
        elif tool_name == "read_artifact":
            reads.extend(artifacts)
        elif tool_name == "save_artifact":
            writes.extend(artifacts)
        elif tool_name == "clean_figures":
            reads.extend(
                job_prefix + f"inputs/*.{extension}"
                for extension in extension_patterns(("png", "jpg", "jpeg", "pdf"))
            )
            writes.append(job_prefix + "intermediate/figures/*")
        elif tool_name == "generate_pdf":
            reads.append(job_prefix + "intermediate/study-guide.json")
            reads.append(job_prefix + "intermediate/figures/*")
            writes.append(job_prefix + "outputs/study-guide.pdf")
        for action, keys in (("s3:GetObject", reads), ("s3:PutObject", writes)):
            if keys:
                role.add_to_policy(
                    iam.PolicyStatement(
                        actions=(
                            [action, "s3:GetObjectVersion"]
                            if action == "s3:GetObject"
                            else [action]
                        ),
                        resources=[bucket.arn_for_objects(key) for key in keys],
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
        handler = f"tools.{tool_name}.handler.lambda_handler"
        settings = {
            "function_name": function_name,
            "role": role,
            "log_group": log_group,
            "environment": {
                "BUCKET_NAME": bucket.bucket_name,
                "AUTH_MODE": auth_mode,
                "MAX_RESPONSE_BYTES": "200000",
                "MAX_ARTIFACT_BYTES": "150000",
                "MAX_IMAGE_BYTES": "5000000",
                "MAX_PDF_BYTES": "10000000",
            },
        }
        if tool_name in IMAGE_TOOL_NAMES:
            if not (image_folder / "Dockerfile").is_file():
                raise ValueError(f"Missing {image_folder.name}; run make package before synthesis")
            self.function = lambda_.DockerImageFunction(
                self,
                "Function",
                code=lambda_.DockerImageCode.from_image_asset(
                    str(image_folder), cmd=[handler], platform=ecr_assets.Platform.LINUX_ARM64
                ),
                architecture=lambda_.Architecture.ARM_64,
                memory_size=2048,
                timeout=Duration.seconds(90),
                **settings,
            )
        else:
            if code is None:
                asset = ROOT / "build" / f"{tool_name}.zip"
                if not asset.is_file():
                    raise ValueError(f"Missing {asset.name}; run make package before synthesis")
                code = lambda_.Code.from_asset(str(asset))
            self.function = lambda_.Function(
                self,
                "Function",
                runtime=lambda_.Runtime.PYTHON_3_12,
                architecture=lambda_.Architecture.X86_64,
                handler=handler,
                code=code,
                memory_size=256,
                timeout=Duration.seconds(30),
                **settings,
            )
        CfnOutput(self, "FunctionArn", value=self.function.function_arn)
        CfnOutput(self, "FunctionName", value=self.function.function_name)
        CfnOutput(self, "BucketName", value=bucket.bucket_name)
