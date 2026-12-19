"""Derive Gateway's supported schema subset from the Pydantic contracts."""

import json
from pathlib import Path

from shared.models import (
    ArtifactRequest,
    FiguresRequest,
    FiguresResponse,
    InputListResponse,
    JobRequest,
    NotesRequest,
    NotesResponse,
    PdfRequest,
    PdfResponse,
    ReadArtifactResponse,
    SaveArtifactRequest,
    SaveArtifactResponse,
    SlideRequest,
    SourceTransferResponse,
    StudyGuide,
)
from shared.notes.guide import StudyGuideV2

CONTRACTS = {
    "list_inputs": (JobRequest, InputListResponse, "Discover bounded inputs for the bound job."),
    "read_notes": (NotesRequest, NotesResponse, "Read original UTF-8 notes for an authorized job."),
    "read_slide": (
        SlideRequest,
        SourceTransferResponse,
        "Get a conditional source download ticket for bound PNG/JPEG/PDF intake.",
    ),
    "read_artifact": (
        ArtifactRequest,
        ReadArtifactResponse,
        "Read an intermediate JSON artifact.",
    ),
    "save_artifact": (
        SaveArtifactRequest,
        SaveArtifactResponse,
        "Save an intermediate JSON artifact. Overwrites use last-writer-wins semantics.",
    ),
    "clean_figures": (
        FiguresRequest,
        FiguresResponse,
        "Crop and clean source figures, or reject the ones that are not good enough to show.",
    ),
    "generate_pdf": (
        PdfRequest,
        PdfResponse,
        "Render the study_guide artifact as a PDF and return its reference.",
    ),
}
ROOT = Path(__file__).resolve().parents[1]


def gateway_schema(schema: dict, definitions: dict) -> dict:
    if "$ref" in schema:
        schema = {
            **definitions[schema["$ref"].split("/")[-1]],
            **{k: v for k, v in schema.items() if k != "$ref"},
        }
    # Gateway's SchemaDefinition has no enum, pattern, additionalProperties or $ref.
    result = {"type": schema.get("type", "object")}
    description = schema.get("description", "")
    if "enum" in schema:
        description += " Allowed values: " + ", ".join(map(str, schema["enum"])) + "."
    if "const" in schema:
        description += f" Value: {schema['const']}."
    if description:
        result["description"] = description.strip()
    if "properties" in schema:
        result["properties"] = {
            name: gateway_schema(value, definitions) for name, value in schema["properties"].items()
        }
    if "required" in schema:
        result["required"] = schema["required"]
    if "items" in schema:
        result["items"] = gateway_schema(schema["items"], definitions)
    return result


def tool_schema(name: str) -> dict:
    request, response, description = CONTRACTS[name]
    input_schema = request.model_json_schema()
    output_schema = response.model_json_schema()
    output = gateway_schema(output_schema, output_schema.get("$defs", {}))
    # Either the success fields OR an error object is returned. Gateway's subset
    # cannot express oneOf, so Pydantic validates success and clients check error.
    output.pop("required", None)
    output.setdefault("properties", {})["error"] = {
        "type": "object",
        "properties": {
            "code": {"type": "string"},
            "message": {"type": "string"},
            "retryable": {"type": "boolean"},
        },
        "required": ["code", "message", "retryable"],
    }
    return {
        "name": name,
        "description": description,
        "inputSchema": gateway_schema(input_schema, input_schema.get("$defs", {})),
        "outputSchema": output,
    }


def main():
    for name in CONTRACTS:
        (ROOT / "tools" / name / "schema.json").write_text(
            json.dumps(tool_schema(name), indent=2) + "\n"
        )
    (ROOT / "docs" / "study_guide.schema.json").write_text(
        json.dumps(StudyGuide.model_json_schema(), indent=2) + "\n"
    )
    (ROOT / "docs" / "study_guide_v2.schema.json").write_text(
        json.dumps(StudyGuideV2.model_json_schema(), indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
