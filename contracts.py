"""Comparação conservadora de contratos OpenAPI em um subconjunto explícito."""
from dataclasses import dataclass, asdict

METHODS = frozenset(("get", "post", "put", "patch", "delete", "head", "options", "trace"))

class ContractError(ValueError):
    """Input is not a usable contract."""

@dataclass(frozen=True)
class Finding:
    severity: str
    operation: str
    code: str
    detail: str

def mapping(value, location):
    if not isinstance(value, dict):
        raise ContractError(f"{location}: expected an object")
    return value

def operations(spec):
    if not isinstance(spec, dict) or not str(spec.get("openapi", "")).startswith("3."):
        raise ContractError("Expected an OpenAPI 3.x document")
    paths = mapping(spec.get("paths"), "paths")
    if len(paths) > 200:
        raise ContractError("At most 200 paths per contract")
    result = {}
    for path, item in paths.items():
        if not isinstance(path, str) or not path.startswith("/"):
            raise ContractError("Path must begin with /")
        item = mapping(item, path)
        if "$ref" in item:
            raise ContractError(f"{path}: path references are unsupported")
        for method, op in item.items():
            if method in METHODS:
                result[f"{method.upper()} {path}"] = (item, mapping(op, method))
    return result

def parameters(item, op):
    merged = {}
    for obj in (item, op):
        params = obj.get("parameters", [])
        if not isinstance(params, list):
            raise ContractError("parameters must be an array")
        for param in params:
            param = mapping(param, "parameter")
            if "$ref" in param:
                raise ContractError("parameter references require manual review")
            key = (param.get("in"), param.get("name"))
            if not all(isinstance(x, str) and x for x in key):
                raise ContractError("parameter must declare in and name")
            merged[key] = param
    return merged

def json_schema(content):
    content = mapping(content, "content")
    options = content.get("application/json", {})
    return mapping(mapping(options, "application/json").get("schema", {}), "schema")

def simple_fields(schema):
    """Inspeciona propriedades inline e campos obrigatórios; composições exigem revisão."""
    def has_complex(node):
        if isinstance(node, dict):
            return any(key in node for key in ("$ref", "oneOf", "anyOf", "allOf", "not", "if", "prefixItems")) or any(has_complex(v) for v in node.values())
        if isinstance(node, list):
            return any(has_complex(v) for v in node)
        return False
    if has_complex(schema):
        raise ContractError("Schema references or compositions need manual review")
    props = mapping(schema.get("properties", {}), "properties")
    req = schema.get("required", [])
    if not isinstance(req, list) or not all(isinstance(x, str) for x in req):
        raise ContractError("required must be an array of strings")
    if not set(req).issubset(props):
        raise ContractError("required fields must be declared in properties")
    return {name: mapping(value, name) for name, value in props.items()}, set(req)

def body(op):
    obj = mapping(op.get("requestBody", {}), "requestBody")
    if "$ref" in obj:
        raise ContractError("Request-body references need manual review")
    return bool(obj.get("required", False)), json_schema(obj.get("content", {}))

# Metadados editoriais não alteram o contrato executável. As outras chaves,
# que o comparador não interpreta integralmente, merecem revisão se mudarem.
EDITORIAL = frozenset(("description", "title", "example", "examples", "summary"))

def semantic_extras(value, handled=()):
    return {key: item for key, item in value.items()
            if key not in EDITORIAL and key not in handled}


def schema_constraints_changed(old_schema, new_schema, old_props, new_props):
    if semantic_extras(old_schema, ("properties", "required", "type")) != semantic_extras(
        new_schema, ("properties", "required", "type")
    ) or old_schema.get("type") != new_schema.get("type"):
        return True
    return any(
        semantic_extras(old_props[key], ("type",))
        != semantic_extras(new_props[key], ("type",))
        for key in old_props.keys() & new_props.keys()
    )


def media_changed(old_value, new_value):
    # A presença de um tipo de mídia importa mesmo sem schema declarado.
    # Para tipos não JSON, o laboratório apenas sinaliza mudanças para revisão.
    old_content = mapping(old_value.get("content", {}), "content")
    new_content = mapping(new_value.get("content", {}), "content")
    if set(old_content) != set(new_content):
        return True
    return any(old_content[key] != new_content[key]
               for key in old_content if key != "application/json")


def compare_contracts(before, after):
    previous, current = operations(before), operations(after)
    findings = []
    def add(severity, operation, code, detail):
        findings.append(Finding(severity, operation, code, detail))
    for key in ("openapi", "security", "servers", "webhooks"):
        if before.get(key) != after.get(key):
            add("review", "DOCUMENT", "document_contract_changed", f"Review changed {key}.")
    old_security = mapping(before.get("components", {}), "components").get("securitySchemes")
    new_security = mapping(after.get("components", {}), "components").get("securitySchemes")
    if old_security != new_security:
        add("review", "DOCUMENT", "document_contract_changed", "Review changed security schemes.")
    for name, (old_item, old) in sorted(previous.items()):
        if name not in current:
            add("breaking", name, "operation_removed", "Previously available operation was removed.")
            continue
        new_item, new = current[name]
        try:
            for key in ("security", "servers", "callbacks"):
                if old.get(key) != new.get(key):
                    add("review", name, "operation_contract_changed", f"Review changed {key}.")
            old_params, new_params = parameters(old_item, old), parameters(new_item, new)
            for key, value in sorted(new_params.items()):
                if value.get("required") and not old_params.get(key, {}).get("required"):
                    add("breaking", name, "required_parameter_added", f"New requirement: {key[0]} {key[1]}")
            for key in sorted(old_params.keys() - new_params.keys()):
                add("review", name, "parameter_removed", f"Parameter removed: {key[0]} {key[1]}")
            for key in sorted(old_params.keys() & new_params.keys()):
                old_type = mapping(old_params[key].get("schema", {}), "parameter schema").get("type")
                new_type = mapping(new_params[key].get("schema", {}), "parameter schema").get("type")
                if old_type and new_type and old_type != new_type:
                    add("breaking", name, "parameter_type_changed", f"Type changed: {key[0]} {key[1]}")
                elif old_type != new_type:
                    add("review", name, "parameter_type_unspecified", f"Review type: {key[0]} {key[1]}")
                if semantic_extras(old_params[key], ("schema", "name", "in", "required")) != semantic_extras(
                    new_params[key], ("schema", "name", "in", "required")
                ) or semantic_extras(mapping(old_params[key].get("schema", {}), "parameter schema"), ("type",)) != semantic_extras(
                    mapping(new_params[key].get("schema", {}), "parameter schema"), ("type",)
                ):
                    add("review", name, "parameter_constraints_changed", f"Review constraints: {key[0]} {key[1]}")
            old_required, old_schema = body(old)
            new_required, new_schema = body(new)
            if not old_required and new_required:
                add("breaking", name, "body_required", "Request body is now mandatory.")
            op_old, req_old = simple_fields(old_schema)
            op_new, req_new = simple_fields(new_schema)
            for field in sorted(req_new - req_old):
                add("breaking", name, "request_field_required", f"Request field required: {field}")
            if schema_constraints_changed(old_schema, new_schema, op_old, op_new):
                add("review", name, "request_constraints_changed", "Review constraints beyond inline field types.")
            if media_changed(mapping(old.get("requestBody", {}), "requestBody"),
                                   mapping(new.get("requestBody", {}), "requestBody")):
                add("review", name, "request_media_changed", "Review request media types or unsupported content.")
            for field in sorted(op_old.keys() & op_new.keys()):
                if op_old[field].get("type") != op_new[field].get("type"):
                    add("review", name, "request_type_changed", f"Request field type changed: {field}")
            old_responses = mapping(old.get("responses", {}), "responses")
            new_responses = mapping(new.get("responses", {}), "responses")
            for status in sorted(old_responses.keys() - new_responses.keys()):
                add("breaking", name, "response_removed", f"Declared response removed: {status}")
            for status in sorted(old_responses.keys() & new_responses.keys()):
                a = mapping(old_responses[status], "response")
                b = mapping(new_responses[status], "response")
                if "$ref" in a or "$ref" in b:
                    raise ContractError("Response references need manual review")
                schema_a = json_schema(a.get("content", {}))
                schema_b = json_schema(b.get("content", {}))
                pa, ra = simple_fields(schema_a)
                pb, rb = simple_fields(schema_b)
                if schema_constraints_changed(schema_a, schema_b, pa, pb):
                    add("review", name, "response_constraints_changed", f"Review response {status} constraints.")
                if media_changed(a, b) or a.get("headers") != b.get("headers"):
                    add("review", name, "response_media_or_headers_changed", f"Review response {status} content or headers.")
                for field in sorted(ra - rb):
                    add("breaking", name, "response_guarantee_removed", f"Response {status} no longer guarantees {field}")
                for field in sorted(pa.keys() - pb.keys() - ra):
                    add("review", name, "response_field_removed", f"Response {status} removed optional {field}")
                for field in sorted(pa.keys() & pb.keys()):
                    if pa[field].get("type") != pb[field].get("type"):
                        add("review", name, "response_type_changed", f"Response {status} field type changed: {field}")
        except ContractError as exc:
            add("review", name, "unsupported_or_invalid", str(exc))
    added = sorted(current.keys() - previous.keys())
    counts = {s: sum(f.severity == s for f in findings) for s in ("breaking", "review")}
    status = "breaking" if counts["breaking"] else "review" if counts["review"] else "no_detected_breaks"
    return {"status": status, "counts": counts, "new_operations": added, "findings": [asdict(f) for f in findings]}
