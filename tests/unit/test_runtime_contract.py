from unittest.mock import MagicMock

import pytest

from shared.authorization import RuntimeAuthorizer
from shared.config import Settings
from shared.dependencies import Dependencies
from shared.exceptions import ToolError
from shared.handler import handle
from shared.models import JobRequest, NotesRequest, PdfRequest, SlideRequest
from shared.storage import ObjectMetadata, S3Storage
from tools.generate_pdf.service import execute as generate_pdf
from tools.list_inputs.service import execute as list_inputs
from tools.read_notes.service import execute as read_notes
from tools.read_slide.service import execute as read_slide

USER = "00000000-0000-0000-0000-000000000001"
JOB = "00000000-0000-0000-0000-000000000002"
SOURCE = "00000000-0000-0000-0000-000000000003"
PREFIX = f"users/{USER}/jobs/{JOB}/"


def dependencies():
    storage = MagicMock()
    storage.list_keys.return_value = [PREFIX + "inputs/", PREFIX + "inputs/" + SOURCE + ".txt"]
    storage.metadata.return_value = ObjectMetadata("text/plain", 5, "etag", "version")
    return Dependencies(
        Settings(bucket_name="test-bucket", auth_mode="runtime"), RuntimeAuthorizer(), storage
    )


def test_runtime_requires_canonical_identity():
    deps = dependencies()
    for user, job in [("", JOB), ("not-a-uuid", JOB), (USER, "test-job")]:
        result = handle(
            {"user_id": user, "job_id": job}, None, "list_inputs", JobRequest, list_inputs, deps
        )
        assert "error" in result
    result = handle(
        {"user_id": USER, "job_id": JOB}, None, "list_inputs", JobRequest, list_inputs, deps
    )
    assert result["items"][0]["source_id"] == SOURCE
    deps.storage.list_keys.assert_called_once_with(PREFIX + "inputs/")


def test_discovery_rejects_unsupported_or_oversized_sources():
    deps = dependencies()
    job = deps.authorizer.authorize(JOB, USER)
    deps.storage.metadata.return_value = ObjectMetadata("text/plain", 200001, "etag")
    with pytest.raises(ToolError):
        list_inputs(JobRequest(job_id=JOB, user_id=USER), job, deps)
    deps.storage.list_keys.return_value = [PREFIX + "inputs/unsafe.exe"]
    with pytest.raises(ToolError):
        list_inputs(JobRequest(job_id=JOB, user_id=USER), job, deps)


def test_notes_read_uses_snapshot_and_identity():
    deps = dependencies()
    deps.storage.read_binary.return_value = b"notes"
    request = NotesRequest(
        job_id=JOB, user_id=USER, source_id=SOURCE, etag="etag", version_id="version"
    )
    result = read_notes(request, deps.authorizer.authorize(JOB, USER), deps)
    assert result.source_id == SOURCE
    deps.storage.read_binary.assert_called_once_with(
        PREFIX + "inputs/" + SOURCE + ".txt", 200000, etag="etag", version_id="version"
    )


def test_pdf_intake_ticket_is_conditional_and_metadata_checked():
    deps = dependencies()
    key = PREFIX + "inputs/" + SOURCE + ".pdf"
    deps.storage.list_keys.return_value = [key]
    deps.storage.metadata.return_value = ObjectMetadata("application/pdf", 100, "etag", "version")
    deps.storage.source_url.return_value = "https://test-bucket.s3.amazonaws.com/private"
    request = SlideRequest(
        job_id=JOB, user_id=USER, source_id=SOURCE, etag="etag", version_id="version"
    )
    result = read_slide(request, deps.authorizer.authorize(JOB, USER), deps)
    assert result.required_headers == {"If-Match": "etag"}
    deps.storage.source_url.assert_called_once_with(key, "etag", "version")
    deps.storage.metadata.return_value = ObjectMetadata(
        "application/pdf", 100, "changed", "version"
    )
    with pytest.raises(ToolError):
        read_slide(request, deps.authorizer.authorize(JOB, USER), deps)


def test_storage_passes_version_conditions_to_sdk():
    client = MagicMock()
    client.get_object.return_value = {
        "Body": MagicMock(read=lambda _: b"notes"),
        "ContentLength": 5,
    }
    storage = S3Storage(client, "test-bucket")
    storage.read_binary("key", 10, etag="etag", version_id="v1")
    client.get_object.assert_called_once_with(
        Bucket="test-bucket", Key="key", IfMatch="etag", VersionId="v1"
    )
    storage.source_url("key", "etag", "v1")
    assert client.generate_presigned_url.call_args.kwargs["Params"] == {
        "Bucket": "test-bucket",
        "Key": "key",
        "IfMatch": "etag",
        "VersionId": "v1",
    }


def test_pdf_renderer_rejects_visual_outside_snapshot(guide):
    deps = dependencies()
    guide["sections"][0]["visuals"] = [
        {"location": "input", "source_id": SOURCE, "extension": "png"}
    ]
    deps.storage.read_json.return_value = guide
    request = PdfRequest(job_id=JOB, user_id=USER)
    with pytest.raises(ToolError):
        generate_pdf(request, deps.authorizer.authorize(JOB, USER), deps)
    deps.storage.write_binary.assert_not_called()


@pytest.mark.parametrize(
    "name,content_type",
    [
        ("Lecture 1 (notes).txt", "text/plain"),
        ("Lecture 1 (slides).PDF", "application/pdf"),
        ("Diagram.jpeg", "image/jpeg"),
    ],
)
def test_original_filenames_survive_discovery_and_reads(name, content_type):
    deps = dependencies()
    key = PREFIX + "inputs/" + name
    deps.storage.list_keys.return_value = [key]
    deps.storage.metadata.return_value = ObjectMetadata(content_type, 5, "etag", "version")
    deps.storage.read_binary.return_value = b"notes"
    job = deps.authorizer.authorize(JOB, USER)
    source = list_inputs(JobRequest(job_id=JOB, user_id=USER), job, deps).items[0]
    assert source.file_name == name
    args = dict(
        job_id=JOB,
        user_id=USER,
        source_id=source.source_id,
        file_name=name,
        etag="etag",
        version_id="version",
    )
    if content_type == "text/plain":
        result = read_notes(NotesRequest(**args), job, deps)
    else:
        deps.storage.source_url.return_value = "https://test-bucket.s3.amazonaws.com/file"
        result = read_slide(SlideRequest(**args), job, deps)
    assert result.artifact_key == key
    with pytest.raises(ValueError):
        read_notes(NotesRequest(**{**args, "file_name": "different.txt"}), job, deps)
