# Runs generate_pdf and clean_figures. Pango does WeasyPrint's text layout and has no wheel.
FROM public.ecr.aws/lambda/python:3.12

RUN dnf install -y pango fontconfig && dnf clean all

COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary :all: -r requirements.txt

COPY shared ${LAMBDA_TASK_ROOT}/shared
COPY tools ${LAMBDA_TASK_ROOT}/tools

# Lambda's only writable folder.
ENV XDG_CACHE_HOME=/tmp
