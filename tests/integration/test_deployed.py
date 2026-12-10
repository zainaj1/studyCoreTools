"""Opt-in smoke test. Writes only explicitly selected synthetic test-job objects."""

import asyncio
import os

import boto3
import pytest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_AWS_INTEGRATION") != "1", reason="AWS integration is explicitly opt-in"
    ),
]


def test_gateway_lambda_and_s3_roundtrip():
    from scripts.invoke_tool import invoke
    from scripts.test_gateway import workflow

    job_id = os.environ["TEST_JOB_ID"]
    assert job_id.startswith("test-")
    notes = invoke(os.environ["TEST_READ_NOTES_FUNCTION"], {"job_id": job_id})
    assert notes["source_id"] == "notes"
    result = asyncio.run(workflow(os.environ["TEST_GATEWAY_URL"], None, job_id))
    s3 = boto3.client("s3")
    response = s3.get_object(Bucket=os.environ["TEST_BUCKET"], Key=result["artifact_key"])
    with response["Body"] as body:
        assert body.read(5) == b"%PDF-"
    assert response["ContentType"] == "application/pdf"
