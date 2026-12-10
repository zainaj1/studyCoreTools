from pydantic import ValidationError
from reportlab.platypus.doctemplate import LayoutError

from shared.authorization import AuthorizedJob
from shared.dependencies import Dependencies
from shared.exceptions import ToolError
from shared.key_resolver import IMAGE_CONTENT_TYPES, JobKeys
from shared.models import ArtifactType, JobRequest, PdfResponse, StudyGuide, VisualReference
from tools.generate_pdf.renderer import render_pdf


def execute(request: JobRequest, job: AuthorizedJob, deps: Dependencies) -> PdfResponse:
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

    def load_visual(reference: VisualReference) -> bytes:
        key = keys.visual(reference)
        metadata = deps.storage.metadata(key)
        if metadata.content_type != IMAGE_CONTENT_TYPES[reference.extension]:
            raise ToolError("invalid_content", "Visual content type does not match its extension")
        return deps.storage.read_binary(key, deps.settings.max_image_bytes)

    try:
        pdf = render_pdf(guide, load_visual, deps.settings.max_pdf_bytes)
    except LayoutError as exc:
        raise ToolError("invalid_content", "Study guide cannot fit the PDF layout") from exc
    key = keys.pdf()
    size = deps.storage.write_binary(key, pdf, "application/pdf", deps.settings.max_pdf_bytes)
    return PdfResponse(job_id=job.job_id, artifact_key=key, size_bytes=size)
