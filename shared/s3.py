import boto3
from botocore.config import Config


def signing_s3_client(*, read_timeout: int, max_attempts: int):
    """S3 client whose presigned URLs use the regional host.

    New buckets outside us-east-1 answer the global host with a 307, which transfers reject.
    """
    region = boto3.Session().region_name
    return boto3.client(
        "s3",
        endpoint_url=f"https://s3.{region}.amazonaws.com",
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "virtual"},
            connect_timeout=3,
            read_timeout=read_timeout,
            retries={"total_max_attempts": max_attempts, "mode": "standard"},
        ),
    )
