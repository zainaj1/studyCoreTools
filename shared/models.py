"""Agent-facing contracts and the deterministic renderer's input format."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints, model_validator

from shared.diagrams import Diagram
from shared.notes.guide import FigureId

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]
Text = Annotated[str, StringConstraints(min_length=1, max_length=10000)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ArtifactType(StrEnum):
    EXTRACTED = "extracted"
    EXTRACTION = "extraction"
    PLAN = "plan"
    RESEARCH = "research"
    STUDY_GUIDE = "study_guide"


class JobRequest(Contract):
    job_id: Identifier = Field(description="Job ID injected by the trusted runtime wrapper")
    user_id: str = Field(
        default="", description="User UUID injected by the trusted runtime, never model-selected"
    )


class NotesRequest(JobRequest):
    source_id: Identifier = "notes"
    file_name: str = ""
    etag: str = ""
    version_id: str = ""


class SlideRequest(NotesRequest):
    source_id: Identifier = Field(description="Slide ID without extension, for example slide-01")


class ArtifactRequest(JobRequest):
    artifact_type: ArtifactType = Field(
        description="One of extracted, extraction, plan, research, study_guide"
    )
    content_hash: str = Field(
        default="",
        pattern=r"^([0-9a-f]{64})?$",
        description="SHA-256 of the source file; required for extraction, otherwise omitted",
    )

    @model_validator(mode="after")
    def hash_only_for_extraction(self):
        if bool(self.content_hash) != (self.artifact_type == ArtifactType.EXTRACTION):
            raise ValueError("Only an extraction has a content hash")
        return self


class SaveArtifactRequest(ArtifactRequest):
    content: dict[str, JsonValue] = Field(
        description="JSON object to persist as the intermediate artifact"
    )


class VisualReference(Contract):
    location: Literal["input", "output"] = "input"
    source_id: Identifier
    extension: Literal["png", "jpg", "jpeg"] = "png"
    caption: str = Field(default="", max_length=1000)


class KeyConcept(Contract):
    term: Text
    explanation: Text


class GuideTable(Contract):
    headers: list[Text] = Field(min_length=1, max_length=8)
    rows: list[list[Text]] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def matching_columns(self):
        if any(len(row) != len(self.headers) for row in self.rows):
            raise ValueError("Every row must match the header column count")
        return self


class Section(Contract):
    heading: Text
    paragraphs: list[Text] = Field(default_factory=list, max_length=50)
    bullet_points: list[Text] = Field(default_factory=list, max_length=100)
    key_concepts: list[KeyConcept] = Field(default_factory=list, max_length=50)
    examples: list[Text] = Field(default_factory=list, max_length=50)
    tables: list[GuideTable] = Field(default_factory=list, max_length=10)
    summary: str = Field(default="", max_length=10000)
    diagrams: list[Diagram] = Field(default_factory=list, max_length=5)
    visuals: list[VisualReference] = Field(default_factory=list, max_length=5)


class StudyGuide(Contract):
    title: Text
    introduction: str = Field(default="", max_length=10000)
    sections: list[Section] = Field(min_length=1, max_length=30)
    summary: str = Field(default="", max_length=10000)
    references: list[Text] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def bounded_visual_count(self):
        if sum(len(section.visuals) + len(section.diagrams) for section in self.sections) > 20:
            raise ValueError("A study guide may contain at most 20 visual references")
        return self


class ArtifactResponse(Contract):
    job_id: str
    artifact_key: str


class NotesResponse(ArtifactResponse):
    source_id: str = "notes"
    content: str
    content_type: Literal["text/plain"] = "text/plain"


class SlideResponse(ArtifactResponse):
    source_id: str
    content_type: Literal["image/png", "image/jpeg", "application/pdf"]
    size_bytes: int


class SourceTransferResponse(SlideResponse):
    download_url: str
    required_headers: dict[str, str]


class InputSource(Contract):
    source_id: Identifier
    file_name: str
    content_type: str
    size_bytes: int
    etag: str
    version_id: str = ""


class PdfRequest(JobRequest):
    sources: list[InputSource] = Field(default_factory=list, max_length=30)


class Box(Contract):
    """Fractions of the upright page: left, top, right, bottom."""

    left: float = Field(ge=0, le=1)
    top: float = Field(ge=0, le=1)
    right: float = Field(ge=0, le=1)
    bottom: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def has_area(self):
        if self.right <= self.left or self.bottom <= self.top:
            raise ValueError("A box needs a positive width and height")
        return self


class FigureRequest(Contract):
    figure_id: FigureId
    source_id: Identifier
    file_name: str
    etag: str = ""
    version_id: str = ""
    page: int = Field(default=1, ge=1, le=100)
    box: Box


class FiguresRequest(JobRequest):
    figures: list[FigureRequest] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def unique_figures(self):
        if len({figure.figure_id for figure in self.figures}) != len(self.figures):
            raise ValueError("Figure IDs must be unique")
        return self


class InputListResponse(Contract):
    job_id: str
    items: list[InputSource]


class ReadArtifactResponse(ArtifactResponse):
    artifact_type: ArtifactType
    content: dict[str, JsonValue]


class SaveArtifactResponse(ArtifactResponse):
    artifact_type: ArtifactType
    status: Literal["saved"] = "saved"
    size_bytes: int


class CleanedFigure(Contract):
    figure_id: str
    accepted: bool = False
    reason: str = ""
    width: int = 0
    height: int = 0


class FiguresResponse(ArtifactResponse):
    figures: list[CleanedFigure]


class PdfResponse(ArtifactResponse):
    status: Literal["generated"] = "generated"
    content_type: Literal["application/pdf"] = "application/pdf"
    size_bytes: int
