from shared.authorization import AuthorizedJob
from shared.dependencies import Dependencies
from shared.exceptions import NotFound, ToolError, too_large
from shared.key_resolver import IMAGE_CONTENT_TYPES, JobKeys
from shared.models import SlideRequest, SlideResponse, SourceTransferResponse


def execute(request: SlideRequest, job: AuthorizedJob, deps: Dependencies) -> SlideResponse:
    keys = JobKeys(job)
    candidates = (
        {keys.input_file(request.file_name, request.source_id)}
        if request.file_name
        else set(keys.source_candidates(request.source_id))
    )
    matches = [
        key
        for key in deps.storage.list_keys(
            next(iter(candidates)) if request.file_name else keys.slide_prefix(request.source_id)
        )
        if key in candidates
    ]
    if not matches:
        raise NotFound()
    if len(matches) != 1:
        raise ToolError("ambiguous_source", "Use a unique slide ID across PNG and JPEG files")
    key = matches[0]
    metadata = (
        deps.storage.metadata(key, version_id=request.version_id)
        if request.version_id
        else deps.storage.metadata(key)
    )
    expected_type = {**IMAGE_CONTENT_TYPES, "pdf": "application/pdf"}[
        key.rsplit(".", 1)[-1].lower()
    ]
    if metadata.content_type != expected_type:
        raise ToolError("invalid_content", "Slide content type does not match its extension")
    if not 0 < metadata.size_bytes <= deps.settings.max_image_bytes:
        raise too_large()
    if deps.settings.auth_mode == "runtime":
        if not request.etag or metadata.etag != request.etag:
            raise ToolError("source_changed", "The input changed since discovery")
        return SourceTransferResponse(
            job_id=job.job_id,
            source_id=request.source_id,
            content_type=expected_type,
            size_bytes=metadata.size_bytes,
            artifact_key=key,
            download_url=deps.storage.source_url(key, request.etag, request.version_id),
            required_headers={"If-Match": request.etag},
        )
    return SlideResponse(
        job_id=job.job_id,
        source_id=request.source_id,
        content_type=expected_type,
        size_bytes=metadata.size_bytes,
        artifact_key=key,
    )
