"""Run repeatable HTTP contract scenarios and write CI-friendly evidence."""
import argparse
from dataclasses import asdict, dataclass
from http.client import HTTPConnection, HTTPException
import json
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as XML

from stock_service import service


@dataclass(frozen=True)
class Check:
    label: str
    path: str
    status: int
    expected: dict
    request: dict | None = None


SCENARIOS = {
    "stock_lifecycle": (
        Check("read initial stock", "/inventory/LAMP", 200, {"sku": "LAMP", "available": 3}),
        Check("reserve two units", "/reservations", 201,
              {"reservation_id": "r-1", "sku": "LAMP", "quantity": 2, "available": 1},
              {"sku": "LAMP", "quantity": 2}),
        Check("verify persistent quantity", "/inventory/LAMP", 200, {"sku": "LAMP", "available": 1}),
    ),
    "conflict_does_not_mutate": (
        Check("reject a quantity beyond stock", "/reservations", 409, {"error": "insufficient_stock"},
              {"sku": "CHAIR", "quantity": 6}),
        Check("stock unchanged after rejection", "/inventory/CHAIR", 200, {"sku": "CHAIR", "available": 5}),
    ),
    "unknown_sku": (
        Check("unknown inventory", "/inventory/NOT-LISTED", 404, {"error": "unknown_sku"}),
        Check("unknown reservation", "/reservations", 404, {"error": "unknown_sku"},
              {"sku": "NOT-LISTED", "quantity": 1}),
    ),
    "boolean_is_not_an_integer": (
        Check("reject boolean", "/reservations", 422, {"error": "invalid_request"},
              {"sku": "LAMP", "quantity": True}),
        Check("reject zero", "/reservations", 422, {"error": "invalid_request"},
              {"sku": "LAMP", "quantity": 0}),
    ),
}


def compare(expected, actual):
    """Compare one flat contract record; Python's True == 1 is not a JSON type match."""
    if not isinstance(actual, dict):
        return [f"body: expected object, got {type(actual).__name__}"]
    diffs = []
    for key, expected_value in expected.items():
        if key not in actual:
            diffs.append(f"body.{key}: missing")
        elif type(expected_value) is not type(actual[key]):
            diffs.append(f"body.{key}: expected {type(expected_value).__name__}, got {type(actual[key]).__name__}")
        elif expected_value != actual[key]:
            diffs.append(f"body.{key}: expected {expected_value!r}, got {actual[key]!r}")
    for key in sorted(actual.keys() - expected.keys()):
        diffs.append(f"body.{key}: unexpected")
    return diffs


def execute(origin, check):
    target = urlsplit(origin)
    conn = HTTPConnection(target.hostname, target.port, timeout=2)
    observed, issues = {}, []
    try:
        body = json.dumps(check.request) if check.request is not None else None
        conn.request("POST" if body is not None else "GET", check.path, body=body,
                     headers={"Content-Type": "application/json"} if body is not None else {})
        response = conn.getresponse()
        media = (response.getheader("Content-Type") or "").split(";")[0].strip().lower()
        observed.update(status=response.status, media_type=media)
        if check.status != response.status:
            issues.append(f"status: expected {check.status}, got {response.status}")
        if media != "application/json":
            issues.append(f"media type: expected application/json, got {media!r}")
        try:
            observed["body"] = json.loads(response.read(65536))
        except (ValueError, UnicodeError):
            issues.append("body: response is not valid JSON")
        else:
            issues.extend(compare(check.expected, observed["body"]))
    except (OSError, HTTPException) as err:
        issues.append(f"transport: {type(err).__name__}")
    finally:
        conn.close()
    return {"expected": asdict(check), "observed": observed, "issues": issues}


def run(drift, only=None):
    scenarios = []
    picked = [only] if only else SCENARIOS
    for name in picked:
        with service(drift) as origin:
            checks = [execute(origin, step) for step in SCENARIOS[name]]
        scenarios.append({"name": name, "checks": checks,
                          "passed": not any(check["issues"] for check in checks)})
    return {"profile": drift, "scenarios": scenarios,
            "failed": sum(not scenario["passed"] for scenario in scenarios)}


def export(report, output):
    output.mkdir(parents=True, exist_ok=True)
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    scenarios = report["scenarios"]
    suite = XML.Element("testsuite", name="inventory-contract",
                        tests=str(len(scenarios)), failures=str(report["failed"]))
    for scenario in scenarios:
        case = XML.SubElement(suite, "testcase", name=scenario["name"], classname="inventory-contract")
        if not scenario["passed"]:
            failure = XML.SubElement(case, "failure", message="HTTP contract mismatch")
            failure.text = "\n".join(f'{step["expected"]["label"]}: {issue}'
                                      for step in scenario["checks"] for issue in step["issues"])
    XML.ElementTree(suite).write(output / "junit.xml", encoding="utf-8", xml_declaration=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drift", choices=("none", "schema", "status", "inventory"), default="none")
    parser.add_argument("--scenario", choices=SCENARIOS)
    parser.add_argument("--out", type=Path, default=Path("artifacts"))
    args = parser.parse_args(argv)
    report = run(args.drift, args.scenario)
    export(report, args.out)
    for scenario in report["scenarios"]:
        print(f'{"PASS" if scenario["passed"] else "FAIL"} {scenario["name"]}')
        for step in scenario["checks"]:
            for issue in step["issues"]:
                print(f'  {step["expected"]["label"]}: {issue}')
    print(f'{len(report["scenarios"])} scenarios, {report["failed"]} failed')
    return int(report["failed"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
