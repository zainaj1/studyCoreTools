from shared.handler import handle
from shared.models import PdfRequest
from tools.generate_pdf.service import execute


def lambda_handler(event, context):
    return handle(event, context, "generate_pdf", PdfRequest, execute)
