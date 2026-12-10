from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_s3 as s3
from constructs import Construct


class StorageStack(Stack):
    def __init__(
        self, scope: Construct, construct_id: str, *, bucket_name: str | None = None, **kwargs
    ):
        super().__init__(scope, construct_id, **kwargs)
        if bucket_name:
            self.bucket = s3.Bucket.from_bucket_name(self, "ExistingDocuments", bucket_name)
        else:
            self.bucket = s3.Bucket(
                self,
                "Documents",
                block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                encryption=s3.BucketEncryption.S3_MANAGED,
                enforce_ssl=True,
                versioned=True,
                removal_policy=RemovalPolicy.RETAIN,
                lifecycle_rules=[
                    s3.LifecycleRule(
                        id="TaggedTemporaryOutputs",
                        prefix="users/",
                        tag_filters={"studycore-temporary": "true"},
                        expiration=Duration.days(7),
                        noncurrent_version_expiration=Duration.days(7),
                    )
                ],
            )
        CfnOutput(self, "BucketName", value=self.bucket.bucket_name)
