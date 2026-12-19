"""The module contract `ca-extract/1`: OpenAPI files per kind plus the helpers the contract suite uses to read them."""
from pathlib import Path

import yaml

CONTRACT_VERSION = "ca-extract/1"
KINDS = ("ocr", "document", "export", "policy", "compare")
HERE = Path(__file__).parent


def _load(name: str) -> dict:
    return yaml.safe_load((HERE / f"{name}.yaml").read_text(encoding="utf-8"))


def _local_refs(node):
    """Kind files point at common.yaml; once merged, those references are local."""
    if isinstance(node, dict):
        return {k: (v.replace("common.yaml#", "#") if k == "$ref" else _local_refs(v)) for k, v in node.items()}
    if isinstance(node, list):
        return [_local_refs(v) for v in node]
    return node


def load_spec(kind: str) -> dict:
    """The kind's OpenAPI document merged with common.yaml (`/health`, `/manifest`, `Error`, `Manifest`)."""
    common, spec = _load("common"), _load(kind)
    return _local_refs({
        **spec,
        "paths": {**common["paths"], **spec["paths"]},
        "components": {"schemas": {**common["components"]["schemas"], **spec["components"]["schemas"]}},
    })


def schema_for(spec: dict, name: str) -> dict:
    """A JSON Schema that validates against `components.schemas.<name>` of `spec` (usable with jsonschema)."""
    return {"$ref": f"#/components/schemas/{name}", "components": spec["components"]}
