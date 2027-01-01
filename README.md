# Agentic Payment Ops

A Python project exploring how an AI tool can inspect a payment while the payment service controls changes to its state.

**Current scope** — A FastAPI payment service, a payment state machine, PostgreSQL integration tests and an asynchronous payment lookup client. The MCP server entry point is still a scaffold.

## Start with a duplicate request

A client asks the payment service to start a compliance check. The service commits the change, but the client misses the response and sends the same request again. What should the second request do?

The [PostgreSQL integration test](platform/services/payment-service/tests/integration/api/test_payments_api_postgres.py) exercises the two calls in sequence.

| Request | Result | Event history after the request |
| --- | --- | --- |
| Create the payment | State becomes `CREATED` | `PAYMENT_CREATED` |
| Start compliance | HTTP 200, state becomes `COMPLIANCE_PENDING` | `PAYMENT_CREATED`, `COMPLIANCE_STARTED` |
| Start compliance again | HTTP 409, state stays `COMPLIANCE_PENDING` | Same two events |

The second call reports a conflict. The test checks that only one compliance event was recorded. Concurrent requests and replaying an original response by idempotency key are separate cases.

## Payment service architecture

A caller can request a state change through the API. The lookup client only reads payment details. The domain checks transitions before the unit of work commits the payment and its events together.

```mermaid
flowchart TD
    Caller[Payment caller] -->|Create or start compliance| API[FastAPI routes]
    Lookup[Async lookup client] -->|GET payment| API
    API --> App[Payment application service]
    App -->|Validate transition| Domain[Payment aggregate]
    Domain -->|Invalid transition| Reject[HTTP 409 via API]
    App -->|Load or save| Repo[Payment repository]
    App -->|Commit accepted changes| UoW[Unit of work]
    Repo --> Session[SQLAlchemy session]
    UoW --> Session
    Session --> DB[(PostgreSQL)]
```

A lookup timeout leaves the outcome unknown. The client raises a different error for an HTTP 404, so a caller can distinguish an unavailable service from a missing payment.

## Follow the decision through the code

1. The [HTTP adapter](platform/services/payment-service/app/api/main.py) accepts the request and translates an invalid transition into HTTP 409.
2. The [application service](platform/services/payment-service/app/application/payment_service.py) loads the payment and coordinates persistence through a unit of work.
3. The [payment domain](platform/services/payment-service/app/domain/payment.py) defines the allowed transitions and tracks pending events.
4. The [lookup client](platform/mcp/payment-server/app/payment_client.py) distinguishes a missing payment from an unavailable service or an invalid response. A caller can use those distinctions to decide whether to retry or ask for review.

## Run the payment service tests

Use Python 3.12 or later and uv. From the repository root, run the tests that do not carry the integration marker.

```sh
cd platform/services/payment-service
uv sync
uv run python -m pytest -m "not integration"
```

**Use a disposable PostgreSQL database for integration tests.** The test fixture deletes payment and event rows and drops the mapped tables during teardown. Set `TEST_DATABASE_URL` in your shell to a dedicated, empty test database before running this command from the same directory.

```sh
uv run python -m pytest -m integration tests/integration/api/test_payments_api_postgres.py
```

## Next experiment

Expose payment lookup as a read-only MCP tool. Test three cases side by side — a valid response, a missing payment and a timeout. The acceptance criterion is that a timeout must never turn into a claim that the payment does not exist.
