"""Emit one checker document per Alpaca row, retaining source line numbers."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryFile


def emit(train, stream):
    count = 0
    with train.open(encoding="utf-8") as rows:
        for count, line in enumerate(rows, 1):
            try:
                row = json.loads(line)
                parts = [row[key] for key in ("instruction", "input", "output")]
            except (ValueError, KeyError, TypeError) as error:
                raise ValueError(f"{train}:{count}: invalid Alpaca row ({error})") from error
            if not all(isinstance(part, str) for part in parts):
                raise ValueError(f"{train}:{count}: expected string fields")
            if not parts[0].strip() or not parts[2].strip():
                raise ValueError(f"{train}:{count}: empty instruction or output")
            print(json.dumps({"text": "\n".join(parts)}, ensure_ascii=False), file=stream)
    if not count:
        raise ValueError(f"{train}: empty training snapshot")
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("train", type=Path, help="Alpaca JSONL training snapshot")
    parser.add_argument("--audit", type=Path, help="Run the supplied checker and save evidence in a new directory")
    parser.add_argument("--checker", type=Path, default=Path("../contamination_check.py"))
    parser.add_argument("--reference", type=Path, default=Path("../test_data.json"))
    args = parser.parse_args()
    try:
        if args.audit is None:
            print(f"Submitted {emit(args.train, sys.stdout)} rows", file=sys.stderr)
            return
        with TemporaryFile(mode="w+", encoding="utf-8") as docs:
            count = emit(args.train, docs)
            docs.seek(0)
            args.audit.mkdir(parents=True, exist_ok=False)
            matches = args.audit / "matches.jsonl"
            log = args.audit / "check.log"
            with matches.open("wb") as out, log.open("wb") as err:
                result = subprocess.run([sys.executable, str(args.checker), "--reference", str(args.reference)],
                                        stdin=docs, stdout=out, stderr=err)
        scanned = re.findall(r"Documents scanned\s+(\d+)", log.read_text(encoding="utf-8"))
        if result.returncode or matches.stat().st_size or scanned != [str(count)]:
            parser.error(f"Audit incomplete or matches found. Submitted {count}, scanned {scanned}. See {args.audit}")
        print(f"Checked {count} training rows, zero matches")
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
