from pydantic import ValidationError
from reportlab.platypus.doctemplate import LayoutError

from shared.authorization import AuthorizedJob
from shared.dependencies import Dependencies
from shared.exceptions import ToolError
from shared.key_resolver import IMAGE_CONTENT_TYPES, JobKeys
from shared.models import ArtifactType, PdfRequest, PdfResponse, StudyGuide, VisualReference
from tools.generate_pdf.renderer import render_pdf


def execute(request: PdfRequest, job: AuthorizedJob, deps: Dependencies) -> PdfResponse:
    keys = JobKeys(job)
    content = deps.storage.read_json(
        keys.artifact(ArtifactType.STUDY_GUIDE), deps.settings.max_artifact_bytes
    )
    try:
        guide = StudyGuide.model_validate(content)
    except ValidationError as exc:
        raise ToolError(
            "invalid_content", "Stored artifact does not match the study guide schema"
        ) from exc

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
        pdf = render_pdf(guide, load_visual, deps.settings.max_pdf_bytes)
    except LayoutError as exc:
        raise ToolError("invalid_content", "Study guide cannot fit the PDF layout") from exc
    key = keys.pdf()
    size = deps.storage.write_binary(key, pdf, "application/pdf", deps.settings.max_pdf_bytes)
    return PdfResponse(job_id=job.job_id, artifact_key=key, size_bytes=size)
