from dataclasses import dataclass
from functools import lru_cache

from shared.authorization import (
    Authorizer,
    DenyAuthorizer,
    RuntimeAuthorizer,
)
from shared.config import Settings
from shared.s3 import signing_s3_client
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
    if settings.auth_mode == "runtime":
        authorizer = RuntimeAuthorizer()
    client = signing_s3_client(read_timeout=10, max_attempts=3)
    return Dependencies(settings, authorizer, S3Storage(client, settings.bucket_name))
