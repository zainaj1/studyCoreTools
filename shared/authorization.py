"""Job authorization is independent of LLM arguments and Gateway routing metadata."""

from dataclasses import dataclass
from typing import Protocol

from pydantic import TypeAdapter

from shared.exceptions import ToolError
from shared.models import Identifier

_identifier = TypeAdapter(Identifier)


@dataclass(frozen=True)
class AuthorizedJob:
    user_id: str
    job_id: str

    def __post_init__(self):
        _identifier.validate_python(self.user_id)
        _identifier.validate_python(self.job_id)


class Authorizer(Protocol):
    def authorize(self, job_id: str, user_id: str = "") -> AuthorizedJob: ...


class DenyAuthorizer:
    def authorize(self, job_id: str, user_id: str = "") -> AuthorizedJob:
        raise ToolError("unauthorized", "No trusted job authorization is configured")


class FixtureAuthorizer:
    """Inject trusted fixtures locally; never load mappings from tool arguments."""

    def __init__(self, trusted_user_id: str, job_owners: dict[str, str]):
        self.user_id = _identifier.validate_python(trusted_user_id)
        self.job_owners = dict(job_owners)

    def authorize(self, job_id: str, user_id: str = "") -> AuthorizedJob:
        if user_id and user_id != self.user_id:
            raise ToolError("unauthorized", "User context does not match")
        if self.job_owners.get(job_id) != self.user_id:
            raise ToolError("unauthorized", "This job is not authorized")
        return AuthorizedJob(self.user_id, job_id)


class SingleUserDevelopmentAuthorizer(FixtureAuthorizer):
    """For isolated test data only. Every permitted IAM caller shares this identity."""

    def __init__(self, user_id: str, approved_job_ids: tuple[str, ...]):
        if not user_id or not approved_job_ids:
            raise ToolError("unauthorized", "Development user and approved jobs must be configured")
        for job_id in approved_job_ids:
            _identifier.validate_python(job_id)
        super().__init__(user_id, dict.fromkeys(approved_job_ids, user_id))


class RuntimeAuthorizer:
    """Only enable behind an IAM Gateway restricted to the trusted runtime role."""

    def authorize(self, job_id: str, user_id: str = "") -> AuthorizedJob:
        from uuid import UUID

        try:
            if str(UUID(user_id)) != user_id or str(UUID(job_id)) != job_id:
                raise ValueError()
        except (ValueError, TypeError, AttributeError):
            raise ToolError("unauthorized", "Canonical user and job context is required") from None
        return AuthorizedJob(user_id, job_id)
