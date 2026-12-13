"""Shared identity and status-file contract for the two HTTP functions."""

import json
import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from shared.http import APIError

DIRECTORIES = ("inputs/", "intermediate/", "outputs/")


def canonical_uuid(value: str) -> str:
    if str(UUID(value)) != value:
        raise ValueError("Expected a canonical UUID")
    return value


UUIDString = Annotated[str, AfterValidator(canonical_uuid)]


class JobIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUIDString = Field(alias="userId")
    job_id: UUIDString = Field(alias="jobId")

    @property
    def prefix(self) -> str:
        return f"users/{self.user_id}/jobs/{self.job_id}/"

    @property
    def status_key(self) -> str:
        return self.prefix + "status.json"

    def receipt(self) -> dict:
        return {**self.model_dump(by_alias=True), "status": "ACCEPTED"}


def validate_relative_key(value: str, category: str) -> str:
    if not isinstance(value, str) or not value.startswith(category + "/") or len(value) > 255:
        raise ValueError("Invalid object key")
    parts = value.split("/")[1:]
    if not parts or any(
        not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. ()-]{0,127}", part) or part.endswith((".", " "))
        for part in parts
    ):
        raise ValueError("Invalid object key")
    if category == "inputs" and len(parts) != 1:
        raise ValueError("Invalid input key")
    return value


class JobFailure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    message: str


class JobStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: UUIDString = Field(alias="jobId")
    status: Literal["STARTING", "PROCESSING", "COMPLETED", "FAILED"]
    artifacts: list[str] = Field(default_factory=list, max_length=100)
    updated_at: datetime | None = Field(default=None, alias="updatedAt")
    error: JobFailure | None = None

    @model_validator(mode="after")
    def completed_artifacts(self):
        if (self.status == "COMPLETED") != bool(self.artifacts):
            raise ValueError("Only completed jobs have artifacts")
        if len(set(self.artifacts)) != len(self.artifacts):
            raise ValueError("Duplicate artifacts")
        for artifact in self.artifacts:
            validate_relative_key(artifact, "outputs")
            if not artifact.endswith(".pdf"):
                raise ValueError("Expected a PDF artifact")
        return self


def read_status(s3, bucket: str, job: JobIdentity) -> JobStatus | None:
    # An exact-prefix list distinguishes absence without unrestricted ListBucket access.
    listing = s3.list_objects_v2(Bucket=bucket, Prefix=job.status_key, MaxKeys=1)
    if not any(item["Key"] == job.status_key for item in listing.get("Contents", [])):
        return None
    result = s3.get_object(Bucket=bucket, Key=job.status_key)
    with result["Body"] as stream:
        raw = stream.read(16385)
    try:
        if len(raw) > 16384:
            raise ValueError("Status exceeds size limit")
        status = JobStatus.model_validate(json.loads(raw))
        if status.job_id != job.job_id:
            raise ValueError("Status identity mismatch")
        return status
    except ValueError as exc:
        raise APIError(502, "Invalid stored job status") from exc
