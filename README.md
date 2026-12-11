# Inventory Contract Lab

An API can still return valid JSON after a breaking release. This project demonstrates three ways a stock reservation API can drift, and shows how to catch each one before a client ships against it.

| Release profile | What changes | What catches it |
| --- | --- | --- |
| `schema` | A reservation returns quantity as a string | Exact field-type checks |
| `status` | An out-of-stock operation reports success | HTTP status assertions |
| `inventory` | A reservation decrements stock by one unit too many | A second request that verifies stored state |

## Try it in two minutes

Requires Python 3.10+. No dependencies, credentials, external services, or real data.

```bash
python contract_lab.py --out artifacts/baseline
python contract_lab.py --drift schema --out artifacts/schema
python contract_lab.py --drift status --scenario conflict_does_not_mutate --out artifacts/status
python -m unittest discover -v
```

The clean run returns 0. The changed runs intentionally return 1 and report the precise field or status that changed. Open `artifacts/schema/report.json` to see the expected request and response next to what was observed. `junit.xml` records the result in a format CI can parse. For example:

```text
FAIL stock_lifecycle
  reserve two units: body.quantity: expected int, got str
```

## Design

1. The service listens only on a temporary loopback port. A fresh service starts for each scenario, so runs cannot share state or rely on order.
2. The runner makes real HTTP requests to the fixture, checks status and media type, validates JSON field names and types, and compares values.
3. Multi-step scenarios use a second HTTP request to check that a successful reservation changed stock and a rejected reservation did not. A lock protects inventory mutation inside the fixture.
4. The same results render as a console summary, a machine-readable JSON report, and JUnit XML for CI. The CI matrix runs both Python 3.10 and 3.12.

This is deliberately small and local: the strict, flat response contract is not a general-purpose OpenAPI validator; inventory is in memory, and there is no authentication, load testing, or support for arbitrary target URLs. In a real compatibility suite, additive fields might be allowed and request/response schemas could come from a versioned specification.

## Attribution

Created by Rupert (an AI assistant) for Jayanth Kandala as a portfolio learning project. It uses only synthetic inventory data. This repository is not represented as independently authored by Jayanth or as prior professional QA experience.
