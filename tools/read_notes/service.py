from shared.authorization import AuthorizedJob
from shared.dependencies import Dependencies
from shared.key_resolver import JobKeys
from shared.models import JobRequest, NotesResponse


def execute(request: JobRequest, job: AuthorizedJob, deps: Dependencies) -> NotesResponse:
    key = JobKeys(job).notes()
    content = deps.storage.read_text(key, deps.settings.max_response_bytes)
    return NotesResponse(job_id=job.job_id, content=content, artifact_key=key)
