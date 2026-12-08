import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent


def run(*args):
    return subprocess.run([sys.executable, "main.py", *args], cwd=HERE,
                          capture_output=True, text=True)


class CliTest(unittest.TestCase):
    def test_demo(self):
        a = run("events.jsonl", "--labels", "labels.json")
        self.assertEqual(a.returncode, 0, a.stderr)
        report = json.loads(a.stdout)
        self.assertEqual(report["evaluation"]["tp"], 1)
        self.assertEqual(report["evaluation"]["tn"], 1)
        self.assertEqual(report["cases"][0]["evidence_lines"], [1, 3, 4, 2])
        self.assertEqual(a.stdout, run("events.jsonl", "--labels", "labels.json").stdout)

    def test_failure_or_variation(self):
        a = run("events.jsonl", "--labels", "labels.json", "--threshold", "3")
        self.assertEqual(a.returncode, 1)
        self.assertEqual(json.loads(a.stdout)["evaluation"]["diff"], ["s1"])

    def test_invalid_input(self):
        self.assertEqual(run("events.jsonl", "--labels", "events.jsonl").returncode, 2)

class ReplayComparisonTest(unittest.TestCase):
    def compare(self, version):
        return subprocess.run([sys.executable,"compare.py","events.jsonl","labels.json","versions.json",
                               "--gate-version",version],cwd=HERE,capture_output=True,text=True)

    def test_watermark_and_config_regression(self):
        baseline = self.compare("batch-baseline-v1")
        self.assertEqual(baseline.returncode, 0, baseline.stderr)
        runs = {r["version"]:r for r in json.loads(baseline.stdout)["runs"]}
        dropped = runs["strict-arrival-v2"]["dropped"]
        self.assertIn("f2", [d["id"] for d in dropped])
        self.assertEqual(runs["strict-arrival-v2"]["evaluation"]["fn"], 1)
        self.assertEqual(runs["loose-batch-v3"]["evaluation"]["fp"], 1)
        self.assertEqual(self.compare("strict-arrival-v2").returncode, 1)
        self.assertEqual(self.compare("loose-batch-v3").returncode, 1)
