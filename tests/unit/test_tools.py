import json
from io import BytesIO
from types import SimpleNamespace

import pytest
from pypdf import PdfReader

from shared.handler import handle
from shared.key_resolver import JobKeys
from shared.models import ArtifactRequest, JobRequest, SaveArtifactRequest, SlideRequest
from tools.generate_pdf.service import execute as generate_pdf
from tools.read_artifact.service import execute as read_artifact
from tools.read_notes.service import execute as read_notes
from tools.read_slide.service import execute as read_slide
from tools.save_artifact.service import execute as save_artifact

TOOLS = [
    ("read_notes", JobRequest, read_notes),
    ("read_slide", SlideRequest, read_slide),
    ("read_artifact", ArtifactRequest, read_artifact),
    ("save_artifact", SaveArtifactRequest, save_artifact),
    ("generate_pdf", JobRequest, generate_pdf),
]


def call(deps, name, model, service, **arguments):
    return handle({"job_id": "test-job", **arguments}, None, name, model, service, deps)


def test_notes_utf8_and_missing(deps):
    assert call(deps, "read_notes", JobRequest, read_notes)["error"]["code"] == "not_found"
    key = JobKeys(deps.authorizer.authorize("test-job")).notes()
    deps.storage.write_binary(key, "café".encode(), "text/plain", 100)
    assert call(deps, "read_notes", JobRequest, read_notes)["content"] == "café"
    deps.storage.objects[key] = (b"\xff", "text/plain")
    assert call(deps, "read_notes", JobRequest, read_notes)["error"]["code"] == "invalid_content"


@pytest.mark.parametrize("name,model,service", TOOLS)
@pytest.mark.parametrize(
    "event",
    [
        {},
        {"job_id": "../other"},
        {"job_id": "test-job", "user_id": "other"},
        {"job_id": "test-job", "artifact_key": "some/key"},
    ],
)
def test_invalid_requests(deps, name, model, service, event):
    assert handle(event, None, name, model, service, deps)["error"]["code"] == (
        "unauthorized"
        if event.get("user_id") == "other" and name in {"read_notes", "generate_pdf"}
        else "invalid_request"
    )


@pytest.mark.parametrize("job_id", ["other-job", "unknown-job"])
def test_unauthorized(deps, job_id):
    assert (
        call(deps, "read_notes", JobRequest, read_notes, job_id=job_id)["error"]["code"]
        == "unauthorized"
    )


def test_artifact_retries_and_invalid_json(deps):
    args = {"artifact_type": "research", "content": {"findings": ["water"], "sources": []}}
    first = call(deps, "save_artifact", SaveArtifactRequest, save_artifact, **args)
    before = dict(deps.storage.objects)
    assert call(deps, "save_artifact", SaveArtifactRequest, save_artifact, **args) == first
    assert deps.storage.objects == before
    assert (
        call(deps, "read_artifact", ArtifactRequest, read_artifact, artifact_type="research")[
            "content"
        ]
        == args["content"]
    )
    deps.storage.objects[first["artifact_key"]] = (b"{broken", "application/json")
    assert (
        call(deps, "read_artifact", ArtifactRequest, read_artifact, artifact_type="research")[
            "error"
        ]["code"]
        == "invalid_content"
    )


def test_extractions_are_stored_by_content_hash(deps):
    digest = "a" * 64
    args = {"artifact_type": "extraction", "content_hash": digest}
    saved = call(
        deps, "save_artifact", SaveArtifactRequest, save_artifact, content={"pages": []}, **args
    )
    assert saved["artifact_key"].endswith(f"/intermediate/extractions/{digest}.json")
    read = call(deps, "read_artifact", ArtifactRequest, read_artifact, **args)
    assert read["content"] == {"pages": []}
    for bad in (
        {"artifact_type": "extraction"},
        {"artifact_type": "extraction", "content_hash": "../../study-guide"},
        {"artifact_type": "plan", "content_hash": digest},
    ):
        result = call(deps, "read_artifact", ArtifactRequest, read_artifact, **bad)
        assert result["error"]["code"] == "invalid_request"


@pytest.mark.parametrize("artifact_type", ["notes", "outputs", "../inputs/notes", "unknown"])
def test_invalid_artifact_type(deps, artifact_type):
    result = call(
        deps,
        "save_artifact",
        SaveArtifactRequest,
        save_artifact,
        artifact_type=artifact_type,
        content={},
    )
    assert result["error"]["code"] == "invalid_request"
    assert not deps.storage.objects


def test_size_limits_and_response_escaping(deps):
    deps.settings.max_response_bytes = 1024
    key = JobKeys(deps.authorizer.authorize("test-job")).notes()
    deps.storage.objects[key] = (b'"' * 800, "text/plain")
    assert call(deps, "read_notes", JobRequest, read_notes)["error"]["code"] == "size_limit"
    deps.settings.max_artifact_bytes = 1024
    assert (
        call(
            deps,
            "save_artifact",
            SaveArtifactRequest,
            save_artifact,
            artifact_type="extracted",
            content={"text": "x" * 2000},
        )["error"]["code"]
        == "size_limit"
    )
    assert not any("intermediate" in path for path in deps.storage.objects)


def test_slide_metadata_and_ambiguity(deps):
    keys = JobKeys(deps.authorizer.authorize("test-job"))
    png, jpg, _ = keys.slide_candidates("slide-01")
    deps.storage.objects[png] = (b"image fixture", "image/png")
    result = call(deps, "read_slide", SlideRequest, read_slide, source_id="slide-01")
    assert result["artifact_key"] == png
    assert result["content_type"] == "image/png"
    assert "content" not in result
    deps.storage.objects[jpg] = (b"jpeg fixture", "image/jpeg")
    assert (
        call(deps, "read_slide", SlideRequest, read_slide, source_id="slide-01")["error"]["code"]
        == "ambiguous_source"
    )
    assert (
        call(deps, "read_slide", SlideRequest, read_slide, source_id="../slide")["error"]["code"]
        == "invalid_request"
    )


def test_generate_pdf_deterministic_and_safe_markup(deps, guide):
    guide["subtitle"] = '<img src="https://example.com/private.png"/>'
    saved = call(
        deps,
        "save_artifact",
        SaveArtifactRequest,
        save_artifact,
        artifact_type="study_guide",
        content=guide,
    )
    assert "error" not in saved
    generated = call(deps, "generate_pdf", JobRequest, generate_pdf)
    pdf, mime = deps.storage.objects[generated["artifact_key"]]
    assert mime == "application/pdf" and pdf.startswith(b"%PDF-")
    text = "".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
    assert "https://example.com/private.png" in text
    call(deps, "generate_pdf", JobRequest, generate_pdf)
    assert deps.storage.objects[generated["artifact_key"]][0] == pdf
    deps.settings.max_pdf_bytes = 1024
    assert call(deps, "generate_pdf", JobRequest, generate_pdf)["error"]["code"] == "size_limit"


@pytest.mark.parametrize("version", [None, "1.0"])
def test_old_guides_are_rejected(deps, guide, version):
    """The v1 format is gone: neither saved nor rendered."""
    old = {"title": "Cells", "introduction": "x", "sections": [], "summary": "x"}
    for content in (old, guide):
        content = {**content, "schema_version": version} if version else dict(content)
        if not version:
            content.pop("schema_version", None)
        args = {"artifact_type": "study_guide", "content": content}
        saved = call(deps, "save_artifact", SaveArtifactRequest, save_artifact, **args)
        assert saved["error"]["code"] == "invalid_content"
        key = JobKeys(deps.authorizer.authorize("test-job")).artifact("study_guide")
        deps.storage.objects[key] = (json.dumps(content).encode(), "application/json")
        rendered = call(deps, "generate_pdf", JobRequest, generate_pdf)
        assert rendered["error"]["code"] == "invalid_content"
        deps.storage.objects.clear()


def test_invalid_study_guide_and_external_reference(deps, guide):
    guide["sections"][0]["image"] = "https://example.com/image.png"
    assert (
        call(
            deps,
            "save_artifact",
            SaveArtifactRequest,
            save_artifact,
            artifact_type="study_guide",
            content=guide,
        )["error"]["code"]
        == "invalid_content"
    )


def test_gateway_context_is_not_user_identity(deps):
    context = SimpleNamespace(
        client_context=SimpleNamespace(
            custom={"bedrockAgentCoreToolName": "target___read_notes", "user_id": "other"}
        )
    )
    result = handle({"job_id": "other-job"}, context, "read_notes", JobRequest, read_notes, deps)
    assert result["error"]["code"] == "unauthorized"
    context.client_context.custom["bedrockAgentCoreToolName"] = "target___save_artifact"
    assert (
        handle({"job_id": "test-job"}, context, "read_notes", JobRequest, read_notes, deps)[
            "error"
        ]["code"]
        == "invalid_request"
    )
