import pytest

from shared.authorization import FixtureAuthorizer
from shared.config import Settings
from shared.dependencies import Dependencies
from shared.exceptions import NotFound, too_large
from shared.storage import ObjectMetadata, S3Storage
from tests.constants import USER_ID


class MemoryStorage(S3Storage):
    """Reuse text/JSON encoding, replace only the AWS operations."""

    def __init__(self):
        self.objects = {}

    def read_binary(self, key, limit):
        if key not in self.objects:
            raise NotFound()
        content, _ = self.objects[key]
        if len(content) > limit:
            raise too_large()
        return content

    def write_binary(self, key, content, content_type, limit):
        if len(content) > limit:
            raise too_large()
        self.objects[key] = (content, content_type)
        return len(content)

    def metadata(self, key):
        if key not in self.objects:
            raise NotFound()
        content, content_type = self.objects[key]
        return ObjectMetadata(content_type, len(content))

    def list_keys(self, prefix):
        return [key for key in self.objects if key.startswith(prefix)]


@pytest.fixture
def deps():
    return Dependencies(
        Settings(bucket_name="test-bucket"),
        FixtureAuthorizer(USER_ID, {"test-job": USER_ID, "other-job": "other"}),
        MemoryStorage(),
    )


@pytest.fixture
def guide():
    return {
        "title": "Cells",
        "introduction": "A study guide",
        "sections": [
            {
                "heading": "Cell structure",
                "paragraphs": ["Cells contain organelles."],
                "bullet_points": ["Membranes control transport"],
                "key_concepts": [{"term": "Nucleus", "explanation": "Contains DNA"}],
                "examples": ["Compare animal and plant cells"],
                "tables": [{"headers": ["Part", "Function"], "rows": [["Nucleus", "Stores DNA"]]}],
                "summary": "Structure supports function",
            }
        ],
        "summary": "Review the organelles",
        "references": ["Synthetic test notes"],
    }
