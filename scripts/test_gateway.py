"""Authenticated MCP discovery and synthetic end-to-end tool smoke test."""

import argparse
import asyncio
import json
from urllib.parse import urlparse

import boto3
import httpx
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.exceptions import NoRegionError
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from scripts.sample_data import EXTRACTED, RESEARCH, STUDY_GUIDE


class GatewayAuth(httpx.Auth):
    requires_request_body = True

    def __init__(self, session: boto3.Session, region: str):
        self.session = session
        self.region = region

    def auth_flow(self, request):
        credentials = self.session.get_credentials()
        if credentials is None:
            raise RuntimeError("Configure AWS credentials before invoking Gateway")
        aws_request = AWSRequest(
            method=request.method,
            url=str(request.url),
            data=request.content,
            headers=dict(request.headers),
        )
        SigV4Auth(credentials.get_frozen_credentials(), "bedrock-agentcore", self.region).add_auth(
            aws_request
        )
        request.headers.update(dict(aws_request.headers))
        yield request


def result_object(result) -> dict:
    if result.isError:
        raise RuntimeError(f"MCP tool failed: {result.content}")
    content = result.structuredContent
    if content is None:
        for block in result.content:
            if block.type == "text":
                try:
                    candidate = json.loads(block.text)
                except ValueError:
                    continue
                if isinstance(candidate, dict):
                    content = candidate
                    break
    if not isinstance(content, dict):
        raise RuntimeError("Gateway did not return a JSON object")
    if "error" in content:
        raise RuntimeError(f"Tool rejected request: {content['error']}")
    return content


async def workflow(
    url: str, region: str | None, job_id: str, *, discover_only: bool = False
) -> dict:
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.endswith(".amazonaws.com")
    ):
        raise ValueError("Use an HTTPS AWS Gateway URL")
    if not job_id.startswith("test-"):
        raise ValueError("Smoke tests require a dedicated test- job")
    session = boto3.Session(region_name=region)
    resolved_region = session.region_name
    if not resolved_region:
        raise NoRegionError()
    expected_suffix = f".gateway.bedrock-agentcore.{resolved_region}.amazonaws.com"
    if not parsed.hostname.endswith(expected_suffix):
        raise ValueError("Gateway URL region must match the configured AWS region")
    auth = GatewayAuth(session, resolved_region)
    async with streamablehttp_client(url, auth=auth, timeout=120) as (read, write, _):
        async with ClientSession(read, write) as client:
            await client.initialize()
            tools = []
            cursor = None
            while True:
                listing = await client.list_tools(cursor=cursor)
                tools.extend(listing.tools)
                cursor = listing.nextCursor
                if not cursor:
                    break
            names = {}
            for tool in tools:
                short_name = tool.name.rsplit("___", 1)[-1]
                if short_name in names:
                    raise RuntimeError(
                        "Ambiguous tools; use a dedicated Gateway for this smoke test"
                    )
                names[short_name] = tool.name
            print("Discovered:", ", ".join(sorted(names.values())))
            if discover_only:
                return names

            async def call(name, **arguments):
                response = result_object(
                    await client.call_tool(names[name], {"job_id": job_id, **arguments})
                )
                print(f"{name}: OK")
                return response

            await call("read_notes")
            await call("read_slide", source_id="slide-01")
            await call("save_artifact", artifact_type="extracted", content=EXTRACTED)
            extracted = await call("read_artifact", artifact_type="extracted")
            if extracted["content"] != EXTRACTED:
                raise RuntimeError("Artifact round trip differs")
            await call("save_artifact", artifact_type="research", content=RESEARCH)
            await call("save_artifact", artifact_type="study_guide", content=STUDY_GUIDE)
            return await call("generate_pdf")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--region", help="Override the AWS profile/environment region")
    parser.add_argument("--job-id", default="test-job")
    parser.add_argument("--discover-only", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            asyncio.run(
                workflow(args.url, args.region, args.job_id, discover_only=args.discover_only)
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
