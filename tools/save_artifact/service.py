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
            guide = StudyGuide.model_validate(request.content)
            if deps.settings.auth_mode == "runtime" and any(s.visuals for s in guide.sections):
                raise ToolError("invalid_content", "Use generated diagrams, not slide images")
        except ValidationError as exc:
            raise ToolError(
                "invalid_content", "Content does not match the study guide schema"
            ) from exc
    key = JobKeys(job).artifact(request.artifact_type, request.content_hash)
    size = deps.storage.write_json(key, request.content, deps.settings.max_artifact_bytes)
    return SaveArtifactResponse(
        job_id=job.job_id, artifact_type=request.artifact_type, artifact_key=key, size_bytes=size
    )
