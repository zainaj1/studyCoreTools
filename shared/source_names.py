"""Stable source identity independent of a human-readable filename."""

from uuid import NAMESPACE_URL, UUID, uuid5

from shared.job_status import validate_relative_key


def source_id_for(name: str) -> str:
    validate_relative_key("inputs/" + name, "inputs")
    stem = name.rsplit(".", 1)[0]
    try:
        if str(UUID(stem)) == stem:
            return stem
    except ValueError:
        pass
    return str(uuid5(NAMESPACE_URL, name))
