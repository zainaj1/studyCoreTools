from dataclasses import dataclass
from functools import lru_cache

import boto3
from botocore.config import Config

from shared.authorization import (
    Authorizer,
    DenyAuthorizer,
    RuntimeAuthorizer,
    SingleUserDevelopmentAuthorizer,
)
from shared.config import Settings
from shared.storage import S3Storage, Storage


@dataclass
class Dependencies:
    settings: Settings
    authorizer: Authorizer
    storage: Storage


@lru_cache(maxsize=1)
def get_dependencies() -> Dependencies:
    settings = Settings.from_env()
    authorizer = DenyAuthorizer()
    if settings.auth_mode == "single_user_dev":
        authorizer = SingleUserDevelopmentAuthorizer(settings.dev_user_id, settings.dev_job_ids)
    if settings.auth_mode == "runtime":
        authorizer = RuntimeAuthorizer()
    client = boto3.client(
        "s3",
        config=Config(
            signature_version="s3v4",
            retries={"total_max_attempts": 3, "mode": "standard"},
            connect_timeout=3,
            read_timeout=10,
        ),
    )
    return Dependencies(settings, authorizer, S3Storage(client, settings.bucket_name))
