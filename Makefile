CONFIG ?= infrastructure/deployment.example.json

.PHONY: install test lint format schemas package synth diff deploy deploy-api sample
install:
	uv sync --frozen --all-extras
	npm ci

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check .
	.venv/bin/ruff format --check .

format:
	.venv/bin/ruff check . --fix
	.venv/bin/ruff format .

schemas:
	.venv/bin/python -m scripts.generate_schemas
	.venv/bin/python -m scripts.sync_shared

package:
	.venv/bin/python -m scripts.package_lambdas

synth:
	npx --no-install cdk synth '*' --strict -c config=$(CONFIG)

diff:
	npx --no-install cdk diff --all -c config=$(CONFIG)

sample:
	.venv/bin/python -m scripts.render_sample

# Deploy AWS dependencies in order, wiring outputs into the runtime and HTTP functions.
deploy:
	python3 scripts/workspace.py deploy --config $(CONFIG)

# Update only the two HTTP functions when MCP tools are already deployed.
deploy-api: schemas package
	npx --no-install cdk deploy 'studycore-*-documents' 'studycore-*-invoke-runtime' -c config=$(CONFIG)
