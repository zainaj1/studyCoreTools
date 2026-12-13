# StudyCoreTools

The document and invocation HTTP Lambdas are now included under `functions/`.
See [HTTP API function deployment](docs/api-functions.md) for configuration, automatic
packaging and CDK deployment. Existing HTTP API routes remain manually managed.


The six tools now support identifier-bound generation, UUID source discovery,
conditional source reads and PDF input. See the [current generation setup guide](../studyCoreBackend/docs/agentcore-lambda-setup.md)
for `AUTH_MODE=runtime`, updated target schemas and manual IAM grants. The fixture
workflow below remains for isolated tests; it is not the multi-user deployment configuration.


Five Python 3.12 Lambda tools expose deterministic document operations to StudyCoreRuntime through an IAM-authenticated Amazon Bedrock AgentCore Gateway. This repository contains no LLM calls, agent prompts, HTTP server, or workflow state machine.

```mermaid
flowchart LR
    Frontend[StudyCoreFrontend] --> Backend[StudyCoreBackend]
    Backend -->|authorized job| Runtime[StudyCoreRuntime]
    Backend -->|uploads| S3[(Private document bucket)]
    Runtime -->|SigV4 / MCP| Gateway[AgentCore Gateway]
    Gateway --> Notes[read_notes Lambda]
    Gateway --> Slides[read_slide Lambda]
    Gateway --> Read[read_artifact Lambda]
    Gateway --> Save[save_artifact Lambda]
    Gateway --> PDF[generate_pdf Lambda]
    Notes & Slides & Read & Save & PDF -->|job-scoped keys| S3
```

| Tool | Responsibility |
| --- | --- |
| `read_notes` | Return bounded UTF-8 notes |
| `read_slide` | Return PNG/JPEG metadata and a reference, not image pixels |
| `read_artifact` | Retrieve intermediate JSON |
| `save_artifact` | Validate and persist intermediate JSON |
| `generate_pdf` | Render the study-guide artifact with ReportLab and return its S3 reference |

Each function has its own handler, package, execution role, CloudWatch log group, Gateway target, and CDK stack. Shared modules contain validation, authorization, storage, key resolution, logging, and the Lambda boundary. Services accept injected dependencies so tests need no AWS credentials.

## Local development

Prerequisites: Python 3.12, uv, Node.js supported by CDK, and npm. Docker is not required.

```sh
uv sync --all-extras
npm ci
make test
make lint
make sample
```

The sample is `build/sample-study-guide.pdf`. `uv.lock` and `package-lock.json` pin dependency resolution. `pdf` includes ReportLab and Pillow; only the PDF Lambda bundles them. Pillow is necessary to inspect and normalize images before rendering.

Tests cover tool contracts, cross-user denial, path rejection, bounded responses, malformed content, S3 errors using Stubber, retry-safe writes, PDF output, and synthesized IAM/Gateway templates. CDK unit tests inject test-only Lambda code; they do not validate deployment ZIPs. Integration tests are skipped unless explicitly enabled.

## Deploying and manually testing

See [deployment.md](docs/deployment.md) for the complete sequence: credentials, package builds, synthesis, diff, bootstrap, deployment, seeding, and teardown. Deployment and AWS smoke tests can incur costs and must be performed deliberately. Nothing in `make test`, `make lint`, or `make sample` contacts AWS.

For a fresh, dedicated development deployment, preserve your existing SSO profile and first set the environment below. `sso_region` is independent of the deployment region and must not be changed. StudyCore infrastructure uses `us-east-2`.

```sh
export AWS_PROFILE=YOUR_EXISTING_PROFILE
export AWS_DEFAULT_REGION=us-east-2
export AWS_REGION="$AWS_DEFAULT_REGION"
export CDK_DEFAULT_ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
export CDK_DEFAULT_REGION="$AWS_DEFAULT_REGION"
```

Build and review before deploying:

```sh
make package
npx --no-install cdk synth '*' --strict -c config=infrastructure/deployment.example.json
npx --no-install cdk diff --all -c config=infrastructure/deployment.example.json
# Review the diff before deploying:
npx --no-install cdk deploy --all -c config=infrastructure/deployment.example.json --outputs-file cdk-outputs.json
```

The example explicitly enables single-user testing for `test-user` / `test-job`. Without that config, authorization defaults to deny. This is **not production multi-tenant authorization**. All IAM principals allowed to invoke these tools share the configured test identity. Only synthetic data belongs in this environment.

After deployment, use the output bucket name and Gateway URL:

```sh
.venv/bin/python -m scripts.seed_test_job --bucket YOUR_BUCKET --confirm-test-data
.venv/bin/python -m scripts.invoke_tool --function studycore-dev-read-notes
.venv/bin/python -m scripts.invoke_tool --function studycore-dev-read-slide --arguments '{"job_id":"test-job","source_id":"slide-01"}'
.venv/bin/python -m scripts.invoke_tool --function studycore-dev-read-artifact --arguments '{"job_id":"test-job","artifact_type":"extracted"}'
.venv/bin/python -m scripts.invoke_tool --function studycore-dev-save-artifact --arguments '{"job_id":"test-job","artifact_type":"research","content":{"topics":[],"findings":[],"sources":[]}}'
.venv/bin/python -m scripts.invoke_tool --function studycore-dev-generate-pdf
.venv/bin/python -m scripts.test_gateway --url YOUR_GATEWAY_URL --discover-only
.venv/bin/python -m scripts.test_gateway --url YOUR_GATEWAY_URL
```

Seeding never overwrites existing objects; use a new approved test job to refresh fixtures. The Gateway workflow intentionally overwrites test intermediates and the test PDF. It discovers actual prefixed names, exercises all five tools, and checks serialization and JSON round trips without an LLM.

## Runtime integration

Grant the Runtime role `bedrock-agentcore:InvokeGateway` on the output Gateway ARN. Connect an authenticated MCP client to the output URL, discover tools, and register them with the agent. [Architecture](docs/architecture.md) includes an IAM-enabled Strands example and the separate image-byte fetch requirements. The Gateway role invokes Lambda; the Runtime does not need direct `lambda:InvokeFunction` permission.

## Repository map

- `tools/`: thin entry points, business services, generated Gateway schemas; PDF layout in `generate_pdf/renderer.py`.
- `shared/`: reusable contracts, job keys, authorization interface and development adapters, storage interface/S3 implementation.
- `infrastructure/`: Python CDK application, bucket stack, reusable per-tool stack, Gateway stack.
- `scripts/`: packaging, schema generation, synthetic seeding, direct invocation, MCP smoke test, offline sample rendering.
- `tests/`: credential-free unit tests and opt-in AWS integration test.
- `docs/`: [architecture](docs/architecture.md), [contracts](docs/tool_contracts.md), [deployment](docs/deployment.md), and [study-guide JSON schema](docs/study_guide.schema.json).

## Costs and scope

There are no NAT gateways, instances, containers running continuously, or provisioned Lambda concurrency. Charges are usage-based Lambda, Gateway, S3, and logs; CDK bootstrap storage also has costs. As an illustration, 1,000 jobs at 10 Gateway requests each cost about $0.05 for Gateway API requests at $0.005/1,000, excluding indexing/search and all other services. Use the current [AgentCore pricing](https://aws.amazon.com/bedrock/agentcore/pricing/), [Lambda pricing](https://aws.amazon.com/lambda/pricing/), [S3 pricing](https://aws.amazon.com/s3/pricing/), and [CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/) for your region and traffic. This estimate is not an account quote and assumes no free tier. Versioned overwrites retain old data and increase storage.

Known limits: runtime authorization requires a restricted trusted IAM caller; last-writer-wins updates; bounded documents; Latin-font PDF typography (no LaTeX engine or guaranteed multilingual glyph coverage); PNG/JPEG-only visuals. Existing SSE-KMS buckets require additional key grants that this MVP does not configure. Existing Gateway configuration must be verified before attaching targets. Deployment ZIP builds and synthesis with the actual packages have passed. Live Gateway response behavior and Linux Lambda execution still require the documented AWS smoke checks; unit tests cannot establish those.
