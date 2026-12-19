"""The only module that constructs document object keys."""

from pydantic import TypeAdapter

from shared.authorization import AuthorizedJob
from shared.models import ArtifactType, Identifier, VisualReference
from shared.notes.guide import FigureId

ARTIFACT_FILENAMES = {
    ArtifactType.EXTRACTED: "extracted.json",
    ArtifactType.EXTRACTION: "extractions/{content_hash}.json",
    ArtifactType.PLAN: "plan.json",
    ArtifactType.RESEARCH: "research.json",
    ArtifactType.STUDY_GUIDE: "study-guide.json",
}
IMAGE_CONTENT_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}


class JobKeys:
    def __init__(self, job: AuthorizedJob):
        self.prefix = f"users/{job.user_id}/jobs/{job.job_id}/"

    def input_file(self, file_name: str, source_id: str) -> str:
        from shared.source_names import source_id_for

        if source_id_for(file_name) != source_id:
            raise ValueError("Filename does not match source ID")
        return self.prefix + "inputs/" + file_name

    def notes(self, source_id: str = "notes") -> str:
        TypeAdapter(Identifier).validate_python(source_id)
        return self.prefix + f"inputs/{source_id}.txt"

    def slide_prefix(self, source_id: str) -> str:
        TypeAdapter(Identifier).validate_python(source_id)
        return self.prefix + f"inputs/{source_id}."

    def slide_candidates(self, source_id: str) -> list[str]:
        return [self.slide_prefix(source_id) + extension for extension in IMAGE_CONTENT_TYPES]

    def source_candidates(self, source_id: str) -> list[str]:
        return self.slide_candidates(source_id) + [self.slide_prefix(source_id) + "pdf"]

    def artifact(self, artifact_type: ArtifactType, content_hash: str = "") -> str:
        name = ARTIFACT_FILENAMES[ArtifactType(artifact_type)].format(content_hash=content_hash)
        return self.prefix + "intermediate/" + name

    def pdf(self) -> str:
        return self.prefix + "outputs/study-guide.pdf"

    def figure(self, figure_id: str) -> str:
        TypeAdapter(FigureId).validate_python(figure_id)
        return self.prefix + f"intermediate/figures/{figure_id}.jpg"

    def figure_manifest(self) -> str:
        return self.prefix + "intermediate/figures/manifest.json"

    def visual(self, reference: VisualReference) -> str:
        folder = "inputs" if reference.location == "input" else "outputs/visuals"
        return self.prefix + f"{folder}/{reference.source_id}.{reference.extension}"
