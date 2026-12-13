# Status-file integration verification

Current offline checks: 107 tests passed, 1 live-AWS test skipped; Ruff and formatting
passed. The two HTTP API functions are included in this total. All eight Linux
x86_64/Python 3.12 ZIPs built and passed source-parity, CRC, dependency and ELF checks.
CDK strict synthesis passed with both API function stacks; templates create route-scoped
Lambda permissions and no HTTP API/route resources. Tests include six Gateway targets, generated schema parity, runtime identity,
source versions, transfer tickets and PDF visual snapshot enforcement. No AWS
resources were deployed. Rebuild all packages before deploying changed shared code. See [API function deployment](api-functions.md).

The following records describe earlier fixture verification and packages, not a
new deployment of the status-file integration.

# Implementation verification — 2026-12-09

- Python 3.12 virtual environment installed from `uv.lock`; local CDK CLI installed from `package-lock.json`.
- `pytest -q`: **64 passed, 1 skipped**. The skipped test requires explicit AWS integration configuration.
- `ruff check .`: passed. `ruff format --check .`: passed.
- `git diff --check`: passed.
- CDK unit tests synthesize a new bucket, five separate tool stacks, and IAM-authenticated Gateway with five targets. Assertions check role scope, reader/write separation, retention, output schemas and imports of existing resources.
- CDK template tests use injected test-only inline Lambda code, not deployment ZIPs.
- `python -m scripts.render_sample`: generated `build/sample-study-guide.pdf`, 13,837 bytes, two pages. Additional tests check repeated-byte determinism, text extraction, page numbering, image validation and literal markup.
- No AWS account operations, deployments, seeding or live integration invocations were performed.
- After approval, `python -m scripts.package_lambdas` successfully built all five Linux x86_64/Python 3.12 ZIPs. ZIP integrity, handler/shared-module inclusion, required dependencies and ELF native binaries were checked. Four packages are about 20.2 MiB compressed; the PDF package is about 29.1 MiB.
- `cdk synth '*' --strict --no-lookups -c config=infrastructure/deployment.example.json` passed using the actual deployment ZIPs and synthesized all seven stacks. Stack selection syntax and explicit strong cross-stack references were corrected for the installed CDK version.
- Native dependencies have not been executed in a Linux Lambda environment; deployed smoke tests remain pending.
- Live MCP result serialization, region availability, existing resource posture and IAM authorization must be checked in the intended AWS test environment.

Generated PDFs, deployment assets, caches, virtual environments and CDK outputs are excluded from Git. All sample material is synthetic.
