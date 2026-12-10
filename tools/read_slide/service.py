from shared.authorization import AuthorizedJob
from shared.dependencies import Dependencies
from shared.exceptions import NotFound, ToolError, too_large
from shared.key_resolver import IMAGE_CONTENT_TYPES, JobKeys
from shared.models import SlideRequest, SlideResponse


def execute(request: SlideRequest, job: AuthorizedJob, deps: Dependencies) -> SlideResponse:
    keys = JobKeys(job)
    candidates = set(keys.slide_candidates(request.source_id))
    matches = [
        key
        for key in deps.storage.list_keys(keys.slide_prefix(request.source_id))
        if key in candidates
    ]
    if not matches:
        raise NotFound()
    if len(matches) != 1:
        raise ToolError("ambiguous_source", "Use a unique slide ID across PNG and JPEG files")
    key = matches[0]
    metadata = deps.storage.metadata(key)
    expected_type = IMAGE_CONTENT_TYPES[key.rsplit(".", 1)[-1]]
    if metadata.content_type != expected_type:
        raise ToolError("invalid_content", "Slide content type does not match its extension")
    if not 0 < metadata.size_bytes <= deps.settings.max_image_bytes:
        raise too_large()
    return SlideResponse(
        job_id=job.job_id,
        source_id=request.source_id,
        content_type=expected_type,
        size_bytes=metadata.size_bytes,
        artifact_key=key,
    )
