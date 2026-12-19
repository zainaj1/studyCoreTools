import hashlib
import hmac

from pydantic import ValidationError

from shared.authorization import AuthorizedJob
from shared.dependencies import Dependencies
from shared.exceptions import NotFound, ToolError
from shared.key_resolver import JobKeys
from shared.models import ArtifactType, JobRequest, PdfResponse
from shared.notes.guide import StudyGuideV2
from tools.generate_pdf.note import render_note


def figure_loader(keys: JobKeys, deps: Dependencies):
    """Load only cleaned crops: files the cleanup tool listed, byte for byte."""
    manifest = None

    def load(figure_id: str) -> bytes:
        nonlocal manifest
        try:
            if manifest is None:
                manifest = deps.storage.read_json(
                    keys.figure_manifest(), deps.settings.max_artifact_bytes
                ).get("figures", {})
            image = deps.storage.read_binary(keys.figure(figure_id), deps.settings.max_image_bytes)
        except NotFound:
            manifest, image = {}, b""
        expected = manifest.get(figure_id)
        if not isinstance(expected, str) or not hmac.compare_digest(
            expected, hashlib.sha256(image).hexdigest()
        ):
            raise ToolError("invalid_content", "Slide figure was not produced by image cleanup")
        return image

    return load


def execute(request: JobRequest, job: AuthorizedJob, deps: Dependencies) -> PdfResponse:
    keys = JobKeys(job)
    content = deps.storage.read_json(
        keys.artifact(ArtifactType.STUDY_GUIDE), deps.settings.max_artifact_bytes
    )
    try:
        guide = StudyGuideV2.model_validate(content)
    except ValidationError as exc:
        raise ToolError(
            "invalid_content", "Stored artifact does not match the study guide schema"
        ) from exc
    pdf = render_note(guide, figure_loader(keys, deps))
    key = keys.pdf()
    size = deps.storage.write_binary(key, pdf, "application/pdf", deps.settings.max_pdf_bytes)
    return PdfResponse(job_id=job.job_id, artifact_key=key, size_bytes=size)
