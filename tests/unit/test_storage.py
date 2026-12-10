from io import BytesIO
from unittest.mock import Mock

import boto3
import pytest
from botocore.response import StreamingBody
from botocore.stub import Stubber

from shared.exceptions import ToolError
from shared.storage import S3Storage, json_bytes, parse_json


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-2")
    return boto3.client("s3", aws_access_key_id="testing", aws_secret_access_key="testing")


def test_s3_read_and_metadata(client):
    storage = S3Storage(client, "test-bucket")
    with Stubber(client) as stub:
        stub.add_response(
            "get_object",
            {"ContentLength": 5, "Body": StreamingBody(BytesIO(b"hello"), 5)},
            {"Bucket": "test-bucket", "Key": "key"},
        )
        assert storage.read_text("key", 10) == "hello"
        stub.add_response(
            "head_object",
            {"ContentLength": 5, "ContentType": "text/plain"},
            {"Bucket": "test-bucket", "Key": "key"},
        )
        assert storage.metadata("key").size_bytes == 5


@pytest.mark.parametrize(
    "code,status,retryable",
    [("NoSuchKey", 404, False), ("AccessDenied", 403, False), ("SlowDown", 503, True)],
)
def test_s3_failures(client, code, status, retryable):
    with Stubber(client) as stub:
        stub.add_client_error("get_object", service_error_code=code, http_status_code=status)
        with pytest.raises(ToolError) as error:
            S3Storage(client, "test-bucket").read_binary("key", 10)
        assert error.value.retryable == retryable


def test_body_closed_on_size_failure():
    body = Mock()
    client = Mock()
    client.get_object.return_value = {"ContentLength": 100, "Body": body}
    with pytest.raises(ToolError, match="size limit"):
        S3Storage(client, "test-bucket").read_binary("key", 10)
    body.close.assert_called_once()
    body.read.assert_not_called()


@pytest.mark.parametrize("content", [b"[]", b"{", b'{"value":NaN}', b"\xff"])
def test_invalid_json(content):
    with pytest.raises(ToolError):
        parse_json(content)


def test_canonical_json_and_nonfinite_rejection():
    assert json_bytes({"b": 2, "a": 1}) == json_bytes({"a": 1, "b": 2})
    with pytest.raises(ToolError):
        json_bytes({"x": float("inf")})
