from shared.handler import handle
from shared.models import NotesRequest
from tools.read_notes.service import execute


def lambda_handler(event, context):
    return handle(event, context, "read_notes", NotesRequest, execute)
