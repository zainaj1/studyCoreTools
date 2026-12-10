CONFIG ?= infrastructure/deployment.example.json

.PHONY: install test lint format schemas package synth diff sample
install:
	uv sync --all-extras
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

package:
	.venv/bin/python -m scripts.package_lambdas

synth:
	npx --no-install cdk synth '*' --strict -c config=$(CONFIG)

diff:
	npx --no-install cdk diff --all -c config=$(CONFIG)

sample:
	.venv/bin/python -m scripts.render_sample
