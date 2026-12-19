import pytest
from pydantic import ValidationError

from shared.authorization import (
    AuthorizedJob,
    DenyAuthorizer,
    FixtureAuthorizer,
)
from shared.exceptions import ToolError
from shared.key_resolver import JobKeys
from shared.models import ArtifactType, VisualReference
from tests.constants import OTHER_USER_ID, USER_ID


def test_authorized_keys():
    keys = JobKeys(AuthorizedJob(USER_ID, "test-job"))
    assert keys.notes() == f"users/{USER_ID}/jobs/test-job/inputs/notes.txt"
    assert keys.artifact(ArtifactType.STUDY_GUIDE).endswith("/intermediate/study-guide.json")
    assert keys.pdf().endswith("/outputs/study-guide.pdf")


@pytest.mark.parametrize("identifier", ["../other", "a/b", "a%2fb", "", "a.b", "x" * 65])
def test_invalid_identifiers(identifier):
    with pytest.raises(ValidationError):
        AuthorizedJob("user", identifier)
    with pytest.raises(ValidationError):
        JobKeys(AuthorizedJob("user", "job")).slide_candidates(identifier)


def test_cross_user_and_unknown_jobs_denied():
    auth = FixtureAuthorizer(USER_ID, {"owned-job": USER_ID, "other-job": OTHER_USER_ID})
    assert auth.authorize("owned-job").user_id == USER_ID
    for job in ("other-job", "unknown"):
        with pytest.raises(ToolError, match="not authorized"):
            auth.authorize(job)
    with pytest.raises(ToolError):
        DenyAuthorizer().authorize("owned-job")


def test_visual_cannot_escape_job():
    with pytest.raises(ValidationError):
        VisualReference(source_id="../../other")
    with pytest.raises(ValidationError):
        VisualReference(source_id="slide", location="https://example.com")
