"""Minimal OpenAPI 3 generator built from the Flask URL map.

Each view may be decorated with ``@doc(body=SomeSchema, query={...})`` so request bodies
are documented from the same marshmallow schemas that validate them.
"""
import re

from marshmallow import fields

PUBLIC_ENDPOINTS = {"auth.register", "auth.login", "meta.health", "meta.openapi", "meta.docs",
                    "auth.refresh"}

_FIELD_TYPES = [
    (fields.Integer, {"type": "integer"}),
    (fields.Float, {"type": "number"}),
    (fields.Decimal, {"type": "number"}),
    (fields.Boolean, {"type": "boolean"}),
    (fields.DateTime, {"type": "string", "format": "date-time"}),
    (fields.Date, {"type": "string", "format": "date"}),
    (fields.Email, {"type": "string", "format": "email"}),
    (fields.URL, {"type": "string", "format": "uri"}),
    (fields.List, {"type": "array"}),
    (fields.Dict, {"type": "object"}),
    (fields.Nested, {"type": "object"}),
    (fields.String, {"type": "string"}),
]


def doc(body=None, query=None, summary=None):
    def decorator(fn):
        fn._api_doc = {"body": body, "query": query or {}, "summary": summary}
        return fn
    return decorator


def _field_schema(field):
    for cls, schema in _FIELD_TYPES:
        if isinstance(field, cls):
            out = dict(schema)
            break
    else:
        out = {"type": "string"}
    choices = getattr(getattr(field, "validate", None), "choices", None)
    for v in field.validators:
        if hasattr(v, "choices"):
            choices = v.choices
        if v.__class__.__name__ == "Range":
            if v.min is not None:
                out["minimum"] = v.min
            if v.max is not None:
                out["maximum"] = v.max
        if v.__class__.__name__ == "Length":
            key = "Items" if out["type"] == "array" else "Length"
            if v.min is not None:
                out[f"min{key}"] = v.min
            if v.max is not None:
                out[f"max{key}"] = v.max
    if choices:
        out["enum"] = list(choices)
    if isinstance(field, fields.List):
        out["items"] = _field_schema(field.inner)
    if field.allow_none:
        out["nullable"] = True
    return out


def schema_to_json(schema_cls):
    schema = schema_cls() if isinstance(schema_cls, type) else schema_cls
    props, required = {}, []
    for name, field in schema.fields.items():
        if field.dump_only:
            continue
        key = field.data_key or name
        props[key] = _field_schema(field)
        if field.required:
            required.append(key)
    out = {"type": "object", "properties": props}
    if required:
        out["required"] = required
    return out


def build_spec(app):
    paths, tags = {}, set()
    for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
        if not rule.rule.startswith("/api") or rule.endpoint == "static":
            continue
        view = app.view_functions[rule.endpoint]
        meta = getattr(view, "_api_doc", {})
        path = re.sub(r"<(?:[^:<>]+:)?([^<>]+)>", r"{\1}", rule.rule)
        tag = rule.endpoint.split(".")[0]
        tags.add(tag)
        params = [{"name": p, "in": "path", "required": True,
                   "schema": {"type": "integer" if rule._converters.get(p).__class__.__name__ == "IntegerConverter" else "string"}}
                  for p in rule.arguments]
        for qname, qdesc in meta.get("query", {}).items():
            params.append({"name": qname, "in": "query", "required": False,
                           "description": qdesc, "schema": {"type": "string"}})
        summary = meta.get("summary") or (view.__doc__ or rule.endpoint).strip().splitlines()[0]
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            op = {
                "tags": [tag],
                "summary": summary,
                "operationId": f"{rule.endpoint}_{method.lower()}",
                "parameters": params,
                "responses": {
                    "200": {"description": "Success"},
                    "201": {"description": "Created"},
                    "401": {"description": "Authentication required"},
                    "404": {"description": "Not found"},
                    "422": {"description": "Validation error"},
                },
            }
            if rule.endpoint not in PUBLIC_ENDPOINTS:
                op["security"] = [{"bearerAuth": []}]
            if rule.endpoint == "auth.refresh":
                op["security"] = [{"bearerAuth": []}]
                op["description"] = "Send the REFRESH token as the bearer token."
            if meta.get("body") and method in ("POST", "PUT", "PATCH"):
                op["requestBody"] = {
                    "required": True,
                    "content": {"application/json": {"schema": schema_to_json(meta["body"])}},
                }
            paths.setdefault(path, {})[method.lower()] = op
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "Student OS API",
            "version": "1.0.0",
            "description": "AI-powered student management, productivity and career platform. "
                           "All responses use {success, message, data, meta?} envelopes.",
        },
        "servers": [{"url": "/"}],
        "tags": [{"name": t} for t in sorted(tags)],
        "components": {"securitySchemes": {
            "bearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}}},
        "paths": paths,
    }


SWAGGER_HTML = """<!DOCTYPE html>
<html><head><title>Student OS API Docs</title>
<link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css"></head>
<body><div id="swagger-ui"></div>
<script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
<script>window.ui = SwaggerUIBundle({url: '/api/openapi.json', dom_id: '#swagger-ui',
persistAuthorization: true});</script></body></html>"""
