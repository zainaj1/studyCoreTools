from functions.documents.service import execute
from shared.http import handle


def lambda_handler(event, context):
    return handle(event, context, "documents", execute)
