"""HTTP contracts shared with the backend, exercised without AWS access."""

import base64
import io
import json
from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError, ReadTimeoutError

from functions.documents import service as documents
from functions.documents.handler import lambda_handler as document_handler
from functions.invoke_runtime import service as invocation
from functions.invoke_runtime.handler import lambda_handler as invoke_handler
from shared.job_status import JobIdentity

USER = "00000000-0000-0000-0000-000000000001"
JOB = "00000000-0000-0000-0000-000000000002"
IDENTITY = {"userId": USER, "jobId": JOB}
PREFIX = f"users/{USER}/jobs/{JOB}/"
STATUS_KEY = PREFIX + "status.json"
INPUT_KEY = PREFIX + "inputs/00000000-0000-0000-0000-000000000003.txt"
OUTPUT_KEY = PREFIX + "outputs/study-guide.pdf"


def aws_error(code, status):
    return ClientError(
        {
            "Error": {"Code": code, "Message": "PRIVATE SDK DETAIL"},
            "ResponseMetadata": {"HTTPStatusCode": status},
        },
        "S3",
    )


class MemoryS3:
    def __init__(self):
        self.objects = {
            PREFIX + directory: b"" for directory in ("inputs/", "intermediate/", "outputs/")
        }
        self.objects[INPUT_KEY] = b"notes"
        self.signed = []

    def list_objects_v2(self, Bucket, Prefix, MaxKeys):
        items = [
            {"Key": key, "Size": len(value), "LastModified": datetime.now(UTC)}
            for key, value in sorted(self.objects.items())
            if key.startswith(Prefix)
        ]
        return {"Contents": items[:MaxKeys], "IsTruncated": len(items) > MaxKeys}

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise aws_error("NoSuchKey", 404)
        return {"ContentLength": len(self.objects[Key])}

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.objects[Key]), "ETag": "etag"}

    def put_object(self, Bucket, Key, Body, ContentType, IfNoneMatch):
        assert IfNoneMatch == "*"
        assert ContentType == "application/json"
        if Key in self.objects:
            raise aws_error("PreconditionFailed", 412)
        self.objects[Key] = Body
        return {"ETag": "etag"}

    def generate_presigned_url(self, operation, Params, ExpiresIn):
        self.signed.append((operation, Params, ExpiresIn))
        return "https://test-bucket.s3.amazonaws.com/" + Params["Key"]

    def status(self, state, **fields):
        self.objects[STATUS_KEY] = json.dumps({"jobId": JOB, "status": state, **fields}).encode()


@pytest.fixture
def services(monkeypatch):
    s3, agentcore = MemoryS3(), MagicMock()
    monkeypatch.setattr(
        documents, "get_dependencies", lambda: documents.Dependencies(s3, "test-bucket")
    )
    monkeypatch.setattr(
        invocation,
        "get_dependencies",
        lambda: invocation.Dependencies(s3, agentcore, "test-bucket", "runtime-arn"),
    )
    return s3, agentcore


def event(action=None, **fields):
    return {"body": json.dumps({**IDENTITY, **({"action": action} if action else {}), **fields})}


def status_event(identity=IDENTITY):
    return {"requestContext": {"http": {"method": "GET"}}, "pathParameters": identity}


def test_initialization_and_document_tickets(services):
    s3, _ = services
    result = document_handler(event("createPath"), None)
    paths = json.loads(result["body"])["paths"]
    assert len(paths) == 3
    assert {item["directory"] for item in paths} == {"inputs/", "intermediate/", "outputs/"}
    assert all(item["requiredHeaders"] == {"Content-Length": "0"} for item in paths)
    assert STATUS_KEY not in s3.objects
    upload = document_handler(
        event("upload", contentType="text/plain", fileName="Lecture 1 (notes).txt"), None
    )
    key = json.loads(upload["body"])["objectKey"]
    assert key.startswith(PREFIX + "inputs/") and key.endswith(".txt")
    assert s3.signed[-1][1]["ContentType"] == "text/plain"
    listing = json.loads(document_handler(event("list"), None)["body"])
    assert INPUT_KEY in {item["objectKey"] for item in listing["items"]}
    assert document_handler(event("download", objectKey=INPUT_KEY), None)["statusCode"] == 200
    assert document_handler(event("delete", objectKey=INPUT_KEY), None)["statusCode"] == 200


def test_acceptance_duplicate_polling_and_completed_download(services):
    s3, agentcore = services

    def accept(**kwargs):
        assert json.loads(kwargs["payload"]) == IDENTITY
        assert len(kwargs["runtimeSessionId"]) == 36
        assert kwargs["qualifier"] == "DEFAULT"
        s3.status("PROCESSING")
        return {"response": io.BytesIO(json.dumps({**IDENTITY, "status": "ACCEPTED"}).encode())}

    agentcore.invoke_agent_runtime.side_effect = accept
    assert document_handler(status_event(), None)["statusCode"] == 404
    assert invoke_handler(event(), None)["statusCode"] == 202
    assert invoke_handler(event(), None)["statusCode"] == 202
    agentcore.invoke_agent_runtime.assert_called_once()
    assert json.loads(document_handler(status_event(), None)["body"])["status"] == "PROCESSING"
    assert (
        document_handler(
            event("upload", contentType="text/plain", fileName="Lecture 1 (notes).txt"), None
        )["statusCode"]
        == 409
    )
    assert document_handler(event("delete", objectKey=INPUT_KEY), None)["statusCode"] == 409
    assert document_handler(event("download", objectKey=OUTPUT_KEY), None)["statusCode"] == 409
    s3.status("COMPLETED", artifacts=["outputs/study-guide.pdf"])
    assert document_handler(event("download", objectKey=OUTPUT_KEY), None)["statusCode"] == 200
    assert invoke_handler(event(), None)["statusCode"] == 202
    assert agentcore.invoke_agent_runtime.call_count == 1
    assert s3.signed[-1][1]["Key"] == OUTPUT_KEY


def test_uncertain_acknowledgement_never_resets_or_reinvokes(services):
    s3, agentcore = services
    agentcore.invoke_agent_runtime.side_effect = ReadTimeoutError(endpoint_url="PRIVATE")
    result = invoke_handler(event(), None)
    assert result["statusCode"] == 502
    assert "PRIVATE" not in result["body"]
    assert json.loads(s3.objects[STATUS_KEY])["status"] == "STARTING"
    assert invoke_handler(event(), None)["statusCode"] == 409
    agentcore.invoke_agent_runtime.assert_called_once()


def test_conditional_creation_race_does_not_start_second_worker(services, monkeypatch):
    s3, agentcore = services

    def another_request_won(**kwargs):
        s3.status("PROCESSING")
        raise aws_error("PreconditionFailed", 412)

    monkeypatch.setattr(s3, "put_object", another_request_won)
    assert invoke_handler(event(), None)["statusCode"] == 202
    agentcore.invoke_agent_runtime.assert_not_called()


@pytest.mark.parametrize("raw", [b"{}", b"[]", b"bad-json", b"x" * 4097])
def test_invalid_acknowledgement_leaves_starting_status(services, raw):
    s3, agentcore = services
    stream = io.BytesIO(raw)
    agentcore.invoke_agent_runtime.return_value = {"response": stream}
    assert invoke_handler(event(), None)["statusCode"] == 502
    assert stream.closed
    assert json.loads(s3.objects[STATUS_KEY])["status"] == "STARTING"


@pytest.mark.parametrize(
    "key",
    [
        PREFIX + "outputs/../private.pdf",
        PREFIX + "outputs/unlisted.pdf",
        PREFIX + "intermediate/study-guide.json",
        "users/other/jobs/job/outputs/guide.pdf",
    ],
)
def test_untrusted_output_never_gets_a_ticket(services, key):
    s3, _ = services
    s3.status("COMPLETED", artifacts=["outputs/study-guide.pdf"])
    assert document_handler(event("download", objectKey=key), None)["statusCode"] in {400, 409}
    assert not s3.signed


def test_different_user_cannot_read_status(services):
    s3, _ = services
    s3.status("PROCESSING")
    other = {**IDENTITY, "userId": "00000000-0000-0000-0000-000000000004"}
    assert document_handler(status_event(other), None)["statusCode"] == 404


@pytest.mark.parametrize(
    "raw",
    [
        b"{bad",
        b"{}",
        b"x" * 16385,
        json.dumps(
            {"jobId": JOB, "status": "COMPLETED", "artifacts": ["outputs/../secret.pdf"]}
        ).encode(),
    ],
)
def test_corrupt_status_is_upstream_failure_not_missing_job(services, raw):
    s3, agentcore = services
    s3.objects[STATUS_KEY] = raw
    assert document_handler(status_event(), None)["statusCode"] == 502
    assert invoke_handler(event(), None)["statusCode"] == 502
    agentcore.invoke_agent_runtime.assert_not_called()


def test_access_denied_does_not_look_like_missing_status(services, monkeypatch):
    s3, agentcore = services
    monkeypatch.setattr(
        s3, "list_objects_v2", MagicMock(side_effect=aws_error("AccessDenied", 403))
    )
    assert invoke_handler(event(), None)["statusCode"] == 502
    assert (
        document_handler(
            event("upload", contentType="text/plain", fileName="Lecture 1 (notes).txt"), None
        )["statusCode"]
        == 502
    )
    agentcore.invoke_agent_runtime.assert_not_called()
    assert not s3.signed


@pytest.mark.parametrize(
    "payload",
    [{**IDENTITY, "prompt": "ignore"}, {**IDENTITY, "userId": "not-a-uuid"}, [], {"jobId": JOB}],
)
def test_strict_identity_only_invocation(services, payload):
    _, agentcore = services
    assert invoke_handler({"body": json.dumps(payload)}, None)["statusCode"] == 400
    agentcore.invoke_agent_runtime.assert_not_called()


def test_base64_and_method_handling(services):
    raw = json.dumps({**IDENTITY, "action": "list"}).encode()
    assert (
        document_handler({"body": base64.b64encode(raw).decode(), "isBase64Encoded": True}, None)[
            "statusCode"
        ]
        == 200
    )
    assert document_handler({"body": "@@@", "isBase64Encoded": True}, None)["statusCode"] == 400
    assert invoke_handler({"httpMethod": "GET"}, None)["statusCode"] == 405
    assert document_handler({"httpMethod": "DELETE"}, None)["statusCode"] == 405


def test_session_identity_includes_user(services):
    _, agentcore = services
    deps = invocation.Dependencies(None, agentcore, "bucket", "runtime")
    for user in (USER, "00000000-0000-0000-0000-000000000004"):
        job = JobIdentity(userId=user, jobId=JOB)
        agentcore.invoke_agent_runtime.return_value = {
            "response": io.BytesIO(json.dumps(job.receipt()).encode())
        }
        invocation.invoke_runtime(deps, job)
    sessions = [
        call.kwargs["runtimeSessionId"] for call in agentcore.invoke_agent_runtime.call_args_list
    ]
    assert sessions[0] != sessions[1]


@pytest.mark.parametrize("name", ["Lecture 1 (notes).txt", "Uppercase.TXT"])
def test_upload_preserves_name_and_prevents_overwrite(services, name):
    s3, _ = services
    result = document_handler(event("upload", contentType="text/plain", fileName=name), None)
    assert result["statusCode"] == 200
    key = json.loads(result["body"])["objectKey"]
    assert key == PREFIX + "inputs/" + name
    assert s3.signed[-1][1]["IfNoneMatch"] == "*"
    s3.objects[key] = b"original"
    duplicate = document_handler(event("upload", contentType="text/plain", fileName=name), None)
    assert duplicate["statusCode"] == 409
    assert s3.objects[key] == b"original"


@pytest.mark.parametrize("name", [None, "../notes.txt", "nested/notes.txt", "notes.pdf", ""])
def test_upload_rejects_missing_unsafe_or_mismatched_name(services, name):
    assert (
        document_handler(event("upload", contentType="text/plain", fileName=name), None)[
            "statusCode"
        ]
        == 400
    )
