from shared.handler import handle
from shared.models import ArtifactRequest
from tools.read_artifact.service import execute


def lambda_handler(event, context):
    return handle(event, context, "read_artifact", ArtifactRequest, execute)
