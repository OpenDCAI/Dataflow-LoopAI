"""Test coverage checks with a synthetic, offline checker and training fixture."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).parent / "profile/skills/loopai-loop/scripts/sft_documents.py"


class TrainingAuditTest(unittest.TestCase):
    def test_audit_checks_whole_documents_and_rejects_false_passes(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            checker = root / "checker.py"
            checker.write_text(r'''import json, sys
rows = [json.loads(line)["text"] for line in sys.stdin]
assert rows == ["a\n\nline one\nline two", "b\ncontext\nresult"]
mode = sys.argv[-1]
print("Documents scanned", {"zero":0, "short":1}.get(mode, len(rows)), file=sys.stderr)
if mode == "match":
    print('{"source":"line:2"}')
if mode == "crash":
    sys.exit(17)
''')
            train = root / "train.jsonl"
            rows = [dict(instruction="a", input="", output="line one\nline two"),
                    dict(instruction="b", input="context", output="result")]
            train.write_text("".join(json.dumps(r) + "\n" for r in rows))

            def run(mode):
                return subprocess.run([sys.executable, str(SCRIPT), str(train), "--audit", str(root / mode),
                                       "--checker", str(checker), "--reference", mode],
                                      capture_output=True, text=True)

            valid = run("clean")
            self.assertEqual(valid.returncode, 0, valid.stderr)
            self.assertIn("Checked 2", valid.stdout)
            for mode in ["zero", "short", "match", "crash"]:
                self.assertNotEqual(run(mode).returncode, 0, mode)
            self.assertTrue((root / "match/matches.jsonl").stat().st_size)
            for mode, text in [("empty", ""), ("raw", '{"question":"what?"}')]:
                train.write_text(text)
                self.assertNotEqual(run(mode).returncode, 0)
                self.assertFalse((root / mode).exists())


if __name__ == "__main__":
    unittest.main()
