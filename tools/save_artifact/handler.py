from shared.handler import handle
from shared.models import SaveArtifactRequest
from tools.save_artifact.service import execute


def lambda_handler(event, context):
    return handle(event, context, "save_artifact", SaveArtifactRequest, execute)
