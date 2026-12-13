"""Directory tickets, input transfers, status reads and completed-output downloads."""

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal

import boto3
from botocore.config import Config
from pydantic import Field

from shared.http import APIError, parse_body, request_method
from shared.job_status import DIRECTORIES, JobIdentity, read_status, validate_relative_key

EXPIRES_IN = 300
CONTENT_TYPES = {
    "text/plain": ".txt",
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
}


class DocumentRequest(JobIdentity):
    action: Literal["createPath", "list", "upload", "download", "delete"]
    content_type: str | None = Field(default=None, alias="contentType")
    file_name: str | None = Field(default=None, alias="fileName")
    object_key: str | None = Field(default=None, alias="objectKey")


@dataclass
class Dependencies:
    s3: Any
    bucket: str


@lru_cache(maxsize=1)
def get_dependencies() -> Dependencies:
    client = boto3.client(
        "s3",
        config=Config(
            signature_version="s3v4",
            connect_timeout=3,
            read_timeout=5,
            retries={"total_max_attempts": 2},
        ),
    )
    return Dependencies(client, os.environ["BUCKET_NAME"])


def execute(event: dict, deps: Dependencies | None = None) -> tuple[int, dict]:
    method = request_method(event)
    if method == "GET":
        job = JobIdentity.model_validate(event.get("pathParameters") or {})
        deps = deps or get_dependencies()
        status = read_status(deps.s3, deps.bucket, job)
        if status is None:
            raise APIError(404, "Generation has not started")
        return 200, status.model_dump(mode="json", by_alias=True, exclude_unset=True)
    if method != "POST":
        raise APIError(405, "Method not allowed")
    request = DocumentRequest.model_validate(parse_body(event))
    # Strip operation fields before using the identity in response bodies.
    job = JobIdentity(userId=request.user_id, jobId=request.job_id)
    deps = deps or get_dependencies()
    if request.action == "createPath":
        return 200, directory_tickets(deps, job)
    if request.action == "list":
        return 200, list_inputs(deps, job)
    if request.action in {"upload", "delete"} and read_status(deps.s3, deps.bucket, job):
        raise APIError(409, "Generation has started; inputs are frozen")
    if request.action == "upload":
        extension = CONTENT_TYPES.get(request.content_type)
        if extension is None:
            raise APIError(400, "Unsupported content type")
        name = request.file_name
        try:
            validate_relative_key("inputs/" + (name or ""), "inputs")
        except ValueError as exc:
            raise APIError(400, "Invalid filename") from exc
        allowed = {extension} | ({".jpeg"} if extension == ".jpg" else set())
        if "." + name.rsplit(".", 1)[-1].lower() not in allowed:
            raise APIError(400, "Filename extension does not match content type")
        key = job.prefix + "inputs/" + name
        existing = deps.s3.list_objects_v2(Bucket=deps.bucket, Prefix=key, MaxKeys=1)
        if any(item["Key"] == key for item in existing.get("Contents", [])):
            raise APIError(409, "A file with this name already exists in this job")
        return 200, transfer_ticket(deps, "upload", key, request.content_type)
    key = validate_transfer_key(request, job, deps)
    return 200, transfer_ticket(deps, request.action, key)


def directory_tickets(deps: Dependencies, job: JobIdentity) -> dict:
    paths = []
    for directory in DIRECTORIES:
        key = job.prefix + directory
        url = deps.s3.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": deps.bucket,
                "Key": key,
                "ContentLength": 0,
            },
            ExpiresIn=EXPIRES_IN,
        )
        paths.append(
            {
                "directory": directory,
                "objectKey": key,
                "createUrl": url,
                "method": "PUT",
                "requiredHeaders": {"Content-Length": "0"},
            }
        )
    return {
        **job.model_dump(by_alias=True),
        "jobPrefix": job.prefix,
        "expiresIn": EXPIRES_IN,
        "paths": paths,
    }


def list_inputs(deps: Dependencies, job: JobIdentity) -> dict:
    listing = deps.s3.list_objects_v2(
        Bucket=deps.bucket, Prefix=job.prefix + "inputs/", MaxKeys=100
    )
    if listing.get("IsTruncated"):
        raise APIError(409, "Too many inputs; split this job")
    return {
        "items": [
            {
                "objectKey": item["Key"],
                "size": item["Size"],
                "lastModified": item["LastModified"].isoformat(),
            }
            for item in listing.get("Contents", [])
        ]
    }


def validate_transfer_key(request: DocumentRequest, job: JobIdentity, deps: Dependencies) -> str:
    key = request.object_key
    if not key or not key.startswith(job.prefix):
        raise APIError(400, "Object is outside this job")
    relative = key[len(job.prefix) :]
    category = relative.split("/", 1)[0]
    if category != "inputs" and not (request.action == "download" and category == "outputs"):
        raise APIError(400, "Unsupported object category")
    try:
        validate_relative_key(relative, category)
    except ValueError as exc:
        raise APIError(400, "Invalid object key") from exc
    if category == "outputs":
        status = read_status(deps.s3, deps.bucket, job)
        if not status or status.status != "COMPLETED" or relative not in status.artifacts:
            raise APIError(409, "Output is not a completed artifact")
    return key


def transfer_ticket(
    deps: Dependencies, action: str, key: str, content_type: str | None = None
) -> dict:
    params = {"Bucket": deps.bucket, "Key": key}
    if content_type:
        params["ContentType"] = content_type
    if action == "upload":
        params["IfNoneMatch"] = "*"
    method = {"upload": "put_object", "download": "get_object", "delete": "delete_object"}[action]
    url = deps.s3.generate_presigned_url(method, Params=params, ExpiresIn=EXPIRES_IN)
    return {f"{action}Url": url, "objectKey": key, "expiresIn": EXPIRES_IN}
