import hashlib
import hmac

from pydantic import ValidationError
from reportlab.platypus.doctemplate import LayoutError

from shared.authorization import AuthorizedJob
from shared.dependencies import Dependencies
from shared.exceptions import NotFound, ToolError
from shared.key_resolver import IMAGE_CONTENT_TYPES, JobKeys
from shared.models import ArtifactType, PdfRequest, PdfResponse, StudyGuide, VisualReference
from shared.notes.guide import SCHEMA_VERSION, StudyGuideV2
from tools.generate_pdf.note import render_note
from tools.generate_pdf.renderer import render_pdf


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


def execute(request: PdfRequest, job: AuthorizedJob, deps: Dependencies) -> PdfResponse:
    keys = JobKeys(job)
    content = deps.storage.read_json(
        keys.artifact(ArtifactType.STUDY_GUIDE), deps.settings.max_artifact_bytes
    )
    try:
        if content.get("schema_version") == SCHEMA_VERSION:
            pdf = render_note(StudyGuideV2.model_validate(content), figure_loader(keys, deps))
        else:
            pdf = render_v1(StudyGuide.model_validate(content), request, keys, deps)
    except ValidationError as exc:
        raise ToolError(
            "invalid_content", "Stored artifact does not match the study guide schema"
        ) from exc
    key = keys.pdf()
    size = deps.storage.write_binary(key, pdf, "application/pdf", deps.settings.max_pdf_bytes)
    return PdfResponse(job_id=job.job_id, artifact_key=key, size_bytes=size)


def render_v1(guide: StudyGuide, request: PdfRequest, keys: JobKeys, deps: Dependencies) -> bytes:

    if deps.settings.auth_mode == "runtime" and any(s.visuals for s in guide.sections):
        raise ToolError("invalid_content", "Use generated diagrams, not uploaded slide images")

    def load_visual(reference: VisualReference) -> bytes:
        key = keys.visual(reference)
        version = {}
        if deps.settings.auth_mode == "runtime":
            source = next(
                (item for item in request.sources if item.source_id == reference.source_id), None
            )
            if (
                reference.location != "input"
                or source is None
                or not source.etag
                or source.file_name != f"{reference.source_id}.{reference.extension}"
            ):
                raise ToolError("invalid_content", "Visual must belong to the input snapshot")
            version = {"etag": source.etag, "version_id": source.version_id}
            metadata = deps.storage.metadata(key, version_id=source.version_id)
            if metadata.etag != source.etag:
                raise ToolError("source_changed", "Visual changed since discovery")
        else:
            metadata = deps.storage.metadata(key)
        if metadata.content_type != IMAGE_CONTENT_TYPES[reference.extension]:
            raise ToolError("invalid_content", "Visual content type does not match its extension")
        return deps.storage.read_binary(key, deps.settings.max_image_bytes, **version)

    try:
        return render_pdf(guide, load_visual, deps.settings.max_pdf_bytes)
    except LayoutError as exc:
        raise ToolError("invalid_content", "Study guide cannot fit the PDF layout") from exc
