from shared.authorization import AuthorizedJob
from shared.dependencies import Dependencies
from shared.key_resolver import JobKeys
from shared.models import NotesRequest, NotesResponse


def execute(request: NotesRequest, job: AuthorizedJob, deps: Dependencies) -> NotesResponse:
    keys = JobKeys(job)
    key = (
        keys.input_file(request.file_name, request.source_id)
        if getattr(request, "file_name", "")
        else keys.notes(getattr(request, "source_id", "notes"))
    )
    if not key.lower().endswith(".txt"):
        raise ValueError("Expected text notes")
    etag = getattr(request, "etag", "")
    if deps.settings.auth_mode == "runtime" and not etag:
        from shared.exceptions import ToolError

        raise ToolError("invalid_request", "A discovered source ETag is required")
    if etag:
        try:
            content = deps.storage.read_binary(
                key, deps.settings.max_response_bytes, etag=etag, version_id=request.version_id
            ).decode("utf-8")
        except UnicodeError:
            from shared.exceptions import ToolError

            raise ToolError("invalid_content", "Notes must be UTF-8") from None
    else:
        content = deps.storage.read_text(key, deps.settings.max_response_bytes)
    return NotesResponse(
        job_id=job.job_id,
        source_id=getattr(request, "source_id", "notes"),
        content=content,
        artifact_key=key,
    )
