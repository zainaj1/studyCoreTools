from shared.handler import handle
from shared.models import JobRequest
from tools.read_notes.service import execute


def lambda_handler(event, context):
    return handle(event, context, "read_notes", JobRequest, execute)
