"""The only writer of slide figures. Its manifest is what lets the renderer trust one."""

import hashlib

from shared.authorization import AuthorizedJob
from shared.dependencies import Dependencies
from shared.exceptions import ToolError
from shared.key_resolver import IMAGE_CONTENT_TYPES, JobKeys
from shared.models import CleanedFigure, FigureRequest, FiguresRequest, FiguresResponse
from tools.clean_figures.cleanup import FigureRejected, clean_figure

CONTENT_TYPES = {**IMAGE_CONTENT_TYPES, "pdf": "application/pdf"}


def read_source(figure: FigureRequest, keys: JobKeys, deps: Dependencies) -> tuple[bytes, str]:
    try:
        key = keys.input_file(figure.file_name, figure.source_id)
        expected = CONTENT_TYPES[figure.file_name.rsplit(".", 1)[-1].lower()]
    except (KeyError, ValueError):
        raise ToolError("invalid_request", "Figure source is not a known input") from None
    version = {}
    if deps.settings.auth_mode == "runtime":
        if not figure.etag:
            raise ToolError("invalid_request", "Figure source needs its discovered version")
        version = {"etag": figure.etag, "version_id": figure.version_id}
    return deps.storage.read_binary(key, deps.settings.max_image_bytes, **version), expected


def execute(request: FiguresRequest, job: AuthorizedJob, deps: Dependencies) -> FiguresResponse:
    keys, results, manifest, sources = JobKeys(job), [], {}, {}
    for figure in request.figures:
        source = (figure.file_name, figure.etag, figure.version_id)
        if source not in sources:
            sources = {source: read_source(figure, keys, deps)}  # Keep one file in memory.
        try:
            image, width, height = clean_figure(*sources[source], figure.page, figure.box)
        except FigureRejected as exc:
            results.append(CleanedFigure(figure_id=figure.figure_id, reason=str(exc)))
            continue
        deps.storage.write_binary(
            keys.figure(figure.figure_id), image, "image/jpeg", deps.settings.max_image_bytes
        )
        manifest[figure.figure_id] = hashlib.sha256(image).hexdigest()
        results.append(
            CleanedFigure(figure_id=figure.figure_id, accepted=True, width=width, height=height)
        )
    # Each run replaces the manifest, so figures from an earlier attempt stop being trusted.
    deps.storage.write_json(
        keys.figure_manifest(), {"figures": manifest}, deps.settings.max_artifact_bytes
    )
    return FiguresResponse(job_id=job.job_id, artifact_key=keys.figure_manifest(), figures=results)
