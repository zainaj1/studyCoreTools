import pytest
from pydantic import ValidationError

from shared.authorization import (
    AuthorizedJob,
    DenyAuthorizer,
    FixtureAuthorizer,
    SingleUserDevelopmentAuthorizer,
)
from shared.exceptions import ToolError
from shared.key_resolver import JobKeys
from shared.models import ArtifactType, VisualReference


def test_authorized_keys():
    keys = JobKeys(AuthorizedJob("test-user", "test-job"))
    assert keys.notes() == "users/test-user/jobs/test-job/inputs/notes.txt"
    assert keys.artifact(ArtifactType.STUDY_GUIDE).endswith("/intermediate/study-guide.json")
    assert keys.pdf().endswith("/outputs/study-guide.pdf")


@pytest.mark.parametrize("identifier", ["../other", "a/b", "a%2fb", "", "a.b", "x" * 65])
def test_invalid_identifiers(identifier):
    with pytest.raises(ValidationError):
        AuthorizedJob("user", identifier)
    with pytest.raises(ValidationError):
        JobKeys(AuthorizedJob("user", "job")).slide_candidates(identifier)


def test_cross_user_and_unknown_jobs_denied():
    auth = FixtureAuthorizer("alice", {"alice-job": "alice", "bob-job": "bob"})
    assert auth.authorize("alice-job").user_id == "alice"
    for job in ("bob-job", "unknown"):
        with pytest.raises(ToolError, match="not authorized"):
            auth.authorize(job)
    with pytest.raises(ToolError):
        DenyAuthorizer().authorize("alice-job")
    with pytest.raises(ToolError):
        SingleUserDevelopmentAuthorizer("alice", ())


def test_visual_cannot_escape_job():
    with pytest.raises(ValidationError):
        VisualReference(source_id="../../other")
    with pytest.raises(ValidationError):
        VisualReference(source_id="slide", location="https://example.com")
