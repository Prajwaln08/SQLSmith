"""Public API contract. A failure here means a breaking change: update docs + CHANGES.md first."""

EXPECTED_ROUTES = {
    ("/health", "get"),
    ("/ready", "get"),
    ("/metrics", "get"),
    ("/v1/schema", "get"),
    ("/v1/validate", "post"),
    ("/v1/execute", "post"),
    ("/v1/generate", "post"),
    ("/v1/generate-execute", "post"),
}


def test_routes(client):
    spec = client.get("/openapi.json").json()
    routes = {(path, method) for path, ops in spec["paths"].items() for method in ops}
    assert routes == EXPECTED_ROUTES


def test_query_response_schema(client):
    schema = client.get("/openapi.json").json()["components"]["schemas"]["QueryResponse"]
    assert set(schema["required"]) >= {
        "request_id",
        "sql",
        "columns",
        "rows",
        "row_count",
        "truncated",
        "timings",
    }
    assert set(schema["properties"]) == {
        "request_id",
        "status",
        "backend",
        "sql",
        "columns",
        "rows",
        "row_count",
        "truncated",
        "timings",
        "production_approved",
    }


def test_error_schema(client):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    assert set(schemas["ErrorResponse"]["properties"]) == {"request_id", "error", "proposed_sql"}
    assert set(schemas["ErrorBody"]["properties"]) == {"code", "message"}


def test_requests_reject_unknown_fields(client):
    from conftest import headers

    r = client.post(
        "/v1/execute",
        json={"sql": "SELECT region FROM customers", "tenant": "beta"},
        headers=headers("alice"),
    )
    assert r.status_code == 422
