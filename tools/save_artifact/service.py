from pydantic import ValidationError

from shared.authorization import AuthorizedJob
from shared.dependencies import Dependencies
from shared.exceptions import ToolError
from shared.key_resolver import JobKeys
from shared.models import ArtifactType, SaveArtifactRequest, SaveArtifactResponse, StudyGuide


def execute(
    request: SaveArtifactRequest, job: AuthorizedJob, deps: Dependencies
) -> SaveArtifactResponse:
    if request.artifact_type == ArtifactType.STUDY_GUIDE:
        try:
            StudyGuide.model_validate(request.content)
        except ValidationError as exc:
            raise ToolError(
                "invalid_content", "Content does not match the study guide schema"
            ) from exc
    key = JobKeys(job).artifact(request.artifact_type)
    size = deps.storage.write_json(key, request.content, deps.settings.max_artifact_bytes)
    return SaveArtifactResponse(
        job_id=job.job_id, artifact_type=request.artifact_type, artifact_key=key, size_bytes=size
    )
