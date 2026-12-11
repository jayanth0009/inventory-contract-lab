import json
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree

from contract_lab import compare, export, main, run


class CompareTests(unittest.TestCase):
    def test_bool_is_not_int(self):
        self.assertEqual(compare({"quantity": 1}, {"quantity": True}),
                         ["body.quantity: expected int, got bool"])

    def test_missing_and_extra_fields_are_named(self):
        self.assertEqual(compare({"sku": "LAMP"}, {"product": "LAMP"}),
                         ["body.sku: missing", "body.product: unexpected"])

    def test_non_object_response_is_reported(self):
        self.assertEqual(compare({"sku": "LAMP"}, ["LAMP"]),
                         ["body: expected object, got list"])


class ServiceContractTests(unittest.TestCase):
    def test_clean_release_passes_and_can_be_run_again(self):
        first = run("none")
        self.assertEqual(first["failed"], 0)
        self.assertEqual(len(first["scenarios"]), 4)
        self.assertEqual(run("none"), first)

    def test_known_drifts_fail_named_scenarios(self):
        for mode, failing_name, fragment in (
            ("schema", "stock_lifecycle", "expected int, got str"),
            ("status", "conflict_does_not_mutate", "expected 409, got 200"),
            ("inventory", "stock_lifecycle", "expected 1, got 0"),
        ):
            with self.subTest(mode=mode):
                failed = [item for item in run(mode)["scenarios"] if not item["passed"]]
                self.assertEqual([item["name"] for item in failed], [failing_name])
                self.assertIn(fragment, str(failed[0]["checks"]))

    def test_cli_exit_codes_and_artifacts(self):
        with tempfile.TemporaryDirectory() as loc:
            root = Path(loc)
            self.assertEqual(main(["--out", str(root / "pass")]), 0)
            self.assertEqual(main(["--drift", "schema", "--scenario", "stock_lifecycle",
                                   "--out", str(root / "fail")]), 1)
            report = json.loads((root / "fail" / "report.json").read_text())
            junit = ElementTree.parse(root / "fail" / "junit.xml").getroot()
            self.assertEqual(report["failed"], 1)
            self.assertEqual(junit.get("failures"), "1")
            self.assertIn("expected int, got str", junit.find("testcase/failure").text)


if __name__ == "__main__":
    unittest.main()
