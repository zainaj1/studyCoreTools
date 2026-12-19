from shared.authorization import AuthorizedJob
from shared.dependencies import Dependencies
from shared.key_resolver import JobKeys
from shared.models import ArtifactRequest, ReadArtifactResponse


def execute(
    request: ArtifactRequest, job: AuthorizedJob, deps: Dependencies
) -> ReadArtifactResponse:
    key = JobKeys(job).artifact(request.artifact_type, request.content_hash)
    content = deps.storage.read_json(key, deps.settings.max_artifact_bytes)
    return ReadArtifactResponse(
        job_id=job.job_id, artifact_type=request.artifact_type, content=content, artifact_key=key
    )
