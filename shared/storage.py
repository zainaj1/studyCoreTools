"""Bounded S3 reads and canonical writes; services can inject any Storage implementation."""

import json
from dataclasses import dataclass
from typing import Any, Protocol

from botocore.exceptions import BotoCoreError, ClientError
from pydantic import JsonValue

from shared.exceptions import NotFound, ToolError, too_large


def json_bytes(value: Any) -> bytes:
    try:
        return json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise ToolError("invalid_content", "Content must be serializable UTF-8 JSON") from exc


def parse_json(data: bytes) -> dict[str, JsonValue]:
    def reject_constant(value):
        raise ValueError("Non-finite JSON number")

    try:
        value = json.loads(data.decode("utf-8"), parse_constant=reject_constant)
        if not isinstance(value, dict):
            raise ValueError("Expected a JSON object")
        return value
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ToolError(
            "invalid_content", "Artifact must contain a valid UTF-8 JSON object"
        ) from exc


@dataclass(frozen=True)
class ObjectMetadata:
    content_type: str
    size_bytes: int
    etag: str = ""
    version_id: str = ""


class Storage(Protocol):
    def read_binary(
        self, key: str, limit: int, *, etag: str = "", version_id: str = ""
    ) -> bytes: ...
    def read_text(self, key: str, limit: int) -> str: ...
    def read_json(self, key: str, limit: int) -> dict[str, JsonValue]: ...
    def write_binary(self, key: str, content: bytes, content_type: str, limit: int) -> int: ...
    def write_json(self, key: str, content: dict, limit: int) -> int: ...
    def metadata(self, key: str, *, version_id: str = "") -> ObjectMetadata: ...
    def exists(self, key: str) -> bool: ...
    def list_keys(self, prefix: str) -> list[str]: ...
    def source_url(self, key: str, etag: str, version_id: str) -> str: ...


class S3Storage:
    def __init__(self, client: Any, bucket_name: str):
        self.client = client
        self.bucket = bucket_name

    def _call(self, method: str, **kwargs):
        try:
            return getattr(self.client, method)(Bucket=self.bucket, **kwargs)
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            if code in {"NoSuchKey", "NotFound", "404"}:
                raise NotFound() from exc
            retryable = code in {
                "SlowDown",
                "InternalError",
                "ServiceUnavailable",
                "RequestTimeout",
            }
            raise ToolError(
                "storage_error", "Storage operation failed", retryable=retryable
            ) from exc
        except BotoCoreError as exc:
            raise ToolError("storage_error", "Storage connection failed", retryable=True) from exc

    def read_binary(self, key: str, limit: int, *, etag: str = "", version_id: str = "") -> bytes:
        response = self._call("get_object", Key=key, **self._version_args(etag, version_id))
        body = response["Body"]
        try:
            if response["ContentLength"] > limit:
                raise too_large()
            data = body.read(limit + 1)
            if len(data) > limit:
                raise too_large()
            return data
        except BotoCoreError as exc:
            raise ToolError("storage_error", "Storage read failed", retryable=True) from exc
        finally:
            body.close()

    def read_text(self, key: str, limit: int) -> str:
        try:
            return self.read_binary(key, limit).decode("utf-8")
        except UnicodeError as exc:
            raise ToolError("invalid_content", "Notes must be UTF-8 text") from exc

    def read_json(self, key: str, limit: int) -> dict[str, JsonValue]:
        return parse_json(self.read_binary(key, limit))

    def write_binary(self, key: str, content: bytes, content_type: str, limit: int) -> int:
        if len(content) > limit:
            raise too_large()
        self._call("put_object", Key=key, Body=content, ContentType=content_type)
        return len(content)

    def write_json(self, key: str, content: dict, limit: int) -> int:
        return self.write_binary(key, json_bytes(content), "application/json", limit)

    def metadata(self, key: str, *, version_id: str = "") -> ObjectMetadata:
        response = self._call("head_object", Key=key, **self._version_args("", version_id))
        return ObjectMetadata(
            response.get("ContentType", "application/octet-stream").split(";")[0],
            response["ContentLength"],
            response.get("ETag", ""),
            response.get("VersionId", ""),
        )

    def exists(self, key: str) -> bool:
        try:
            self.metadata(key)
            return True
        except NotFound:
            return False

    def list_keys(self, prefix: str) -> list[str]:
        # Slide lookup is bounded; ambiguous/unexpected objects are rejected by the service.
        response = self._call("list_objects_v2", Prefix=prefix, MaxKeys=100)
        if response.get("IsTruncated"):
            raise ToolError("invalid_content", "Too many input objects; split this job")
        return [item["Key"] for item in response.get("Contents", [])]

    @staticmethod
    def _version_args(etag: str, version_id: str) -> dict:
        result = {}
        if etag:
            result["IfMatch"] = etag
        if version_id and version_id != "null":
            result["VersionId"] = version_id
        return result

    def source_url(self, key: str, etag: str, version_id: str) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key, **self._version_args(etag, version_id)},
            ExpiresIn=300,
        )
