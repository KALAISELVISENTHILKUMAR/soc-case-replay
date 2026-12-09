"""Integration test: write records to a running foreground process."""
import json
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from threading import Thread
import unittest

HERE = Path(__file__).resolve().parent


class LiveSessionTest(unittest.TestCase):
    def setUp(self):
        self.proc=subprocess.Popen([sys.executable,"live.py"],cwd=HERE,text=True,
                                   stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.queue=Queue()
        self.lines=[json.loads(x) for x in (HERE/"live-demo.jsonl").read_text().splitlines()]

        def read():
            for line in self.proc.stdout:
                self.queue.put(json.loads(line))

        Thread(target=read,daemon=True).start()

        def cleanup():
            if self.proc.poll() is None:
                self.proc.terminate()
                self.proc.wait(timeout=5)
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.proc.stderr.close()

        self.addCleanup(cleanup)
        self.assertEqual(self.queue.get(timeout=5)["status"],"ready")

    def feed(self,row):
        self.proc.stdin.write(json.dumps(row)+"\n")
        self.proc.stdin.flush()
        return self.queue.get(timeout=5)

    def test_live_revisions_and_evidence(self):
        for item in self.lines[:3]:
            result=self.feed(item)
        self.assertEqual(result["cases"],[])
        finding=self.feed(self.lines[3])
        self.assertEqual(finding["change_set"],[{"anchor":"s1","kind":"added"}])
        self.assertEqual(finding["cases"][0]["evidence_lines"],[1,3,4,2])
        self.assertNotIn("account",finding["cases"][0])
        rated=self.feed(self.lines[4])
        self.assertEqual(rated["label_score"]["tp"],1)
        self.assertEqual(self.feed(self.lines[4])["revision"],6)

    def test_partial_record_waits_then_eof_is_rejected(self):
        self.proc.stdin.write('{"unfinished":')
        self.proc.stdin.flush()
        with self.assertRaises(Empty):
            self.queue.get(timeout=0.2)
        self.proc.stdin.close()
        self.assertEqual(self.queue.get(timeout=5)["status"],"rejected")
        self.assertEqual(self.queue.get(timeout=5)["status"],"stopped")
        self.assertEqual(self.proc.wait(timeout=5),2)
