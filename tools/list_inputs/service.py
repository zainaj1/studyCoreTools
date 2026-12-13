from shared.exceptions import ToolError
from shared.key_resolver import JobKeys
from shared.models import InputListResponse, InputSource
from shared.source_names import source_id_for

TYPES = {
    "txt": "text/plain",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "pdf": "application/pdf",
}


def execute(request, job, deps):
    prefix = JobKeys(job).prefix + "inputs/"
    items = []
    for key in sorted(deps.storage.list_keys(prefix)):
        if key == prefix:
            continue
        name = key.removeprefix(prefix)
        _, separator, extension = name.rpartition(".")
        extension = extension.lower()
        if not separator or extension not in TYPES or "/" in name:
            raise ToolError("invalid_content", "Unsupported input object")
        metadata = deps.storage.metadata(key)
        limit = (
            deps.settings.max_response_bytes
            if extension == "txt"
            else deps.settings.max_image_bytes
        )
        if not 0 < metadata.size_bytes <= limit or metadata.content_type != TYPES[extension]:
            raise ToolError("invalid_content", "Input type or size is unsupported")
        if not metadata.etag:
            raise ToolError("storage_error", "Input has no ETag")
        items.append(
            InputSource(
                source_id=source_id_for(name),
                file_name=name,
                content_type=metadata.content_type,
                size_bytes=metadata.size_bytes,
                etag=metadata.etag,
                version_id=metadata.version_id,
            )
        )
    if not 1 <= len(items) <= 30:
        raise ToolError("invalid_content", "Job must contain 1 to 30 input files")
    if len({item.source_id for item in items}) != len(items):
        raise ToolError("invalid_content", "Source identifiers must be unique")
    return InputListResponse(job_id=job.job_id, items=items)
