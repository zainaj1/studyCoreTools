"""Admit one generation per job, invoke once, and return a quick acknowledgement."""

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any
from uuid import NAMESPACE_URL, uuid5

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from shared.http import APIError, parse_body, request_method
from shared.job_status import DIRECTORIES, JobIdentity, JobStatus, read_status


@dataclass
class Dependencies:
    s3: Any
    agentcore: Any
    bucket: str
    runtime_arn: str
    qualifier: str = "DEFAULT"


@lru_cache(maxsize=1)
def get_dependencies() -> Dependencies:
    s3 = boto3.client(
        "s3",
        config=Config(
            connect_timeout=3,
            read_timeout=3,
            retries={"total_max_attempts": 1},
        ),
    )
    agentcore = boto3.client(
        "bedrock-agentcore",
        config=Config(
            connect_timeout=3,
            read_timeout=20,
            retries={"total_max_attempts": 1},
        ),
    )
    return Dependencies(
        s3,
        agentcore,
        os.environ["BUCKET_NAME"],
        os.environ["AGENT_RUNTIME_ARN"],
        os.getenv("AGENT_RUNTIME_QUALIFIER", "DEFAULT"),
    )


def execute(event: dict, deps: Dependencies | None = None) -> tuple[int, dict]:
    if request_method(event) != "POST":
        raise APIError(405, "Method not allowed")
    job = JobIdentity.model_validate(parse_body(event))
    deps = deps or get_dependencies()
    existing = read_status(deps.s3, deps.bucket, job)
    if existing:
        return existing_receipt(job, existing)
    confirm_inputs(deps, job)
    if not create_starting_status(deps, job):
        existing = read_status(deps.s3, deps.bucket, job)
        if existing is None:
            raise APIError(409, "Job status changed; inspect it before retrying")
        return existing_receipt(job, existing)
    invoke_runtime(deps, job)
    return 202, job.receipt()


def existing_receipt(job: JobIdentity, status: JobStatus) -> tuple[int, dict]:
    if status.status in {"PROCESSING", "COMPLETED"}:
        return 202, job.receipt()
    raise APIError(409, "Job already exists; query status and use a new job to retry")


def confirm_inputs(deps: Dependencies, job: JobIdentity) -> None:
    for directory in DIRECTORIES:
        deps.s3.head_object(Bucket=deps.bucket, Key=job.prefix + directory)
    listing = deps.s3.list_objects_v2(
        Bucket=deps.bucket, Prefix=job.prefix + "inputs/", MaxKeys=100
    )
    inputs = [item for item in listing.get("Contents", []) if item["Key"] != job.prefix + "inputs/"]
    if (
        listing.get("IsTruncated")
        or not 1 <= len(inputs) <= 30
        or any(item["Size"] <= 0 for item in inputs)
    ):
        raise APIError(409, "Upload 1 to 30 nonempty inputs before generation")


def create_starting_status(deps: Dependencies, job: JobIdentity) -> bool:
    initial = {
        "jobId": job.job_id,
        "status": "STARTING",
        "updatedAt": datetime.now(UTC).isoformat(),
    }
    try:
        deps.s3.put_object(
            Bucket=deps.bucket,
            Key=job.status_key,
            Body=json.dumps(initial).encode(),
            ContentType="application/json",
            IfNoneMatch="*",
        )
    except ClientError as exc:
        # S3's conditional-write failure is not a modeled boto3 exception.
        if exc.response["ResponseMetadata"]["HTTPStatusCode"] == 412:
            return False
        raise
    return True


def invoke_runtime(deps: Dependencies, job: JobIdentity) -> None:
    session_id = str(uuid5(NAMESPACE_URL, f"studycore:{job.user_id}:{job.job_id}"))
    try:
        result = deps.agentcore.invoke_agent_runtime(
            agentRuntimeArn=deps.runtime_arn,
            runtimeSessionId=session_id,
            contentType="application/json",
            accept="application/json",
            payload=job.model_dump_json(by_alias=True).encode(),
            qualifier=deps.qualifier,
        )
        with result["response"] as stream:
            raw = stream.read(4097)
        if len(raw) > 4096 or json.loads(raw) != job.receipt():
            raise ValueError("Invalid acknowledgement")
    except (BotoCoreError, ClientError, ValueError, KeyError, TypeError) as exc:
        # The runtime may already be processing. Never reset status or retry invocation.
        raise APIError(502, "Generation acceptance is unconfirmed; query job status") from exc
