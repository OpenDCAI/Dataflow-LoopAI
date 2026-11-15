"""Execute complete code tests in a restricted, disposable Linux worker."""
from __future__ import annotations

import ast
import fcntl
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import signal
import shutil
import stat
import subprocess
import sys
import sysconfig
import tempfile
import time

_WORKER = Path(__file__).with_name('sandbox_worker.py')
_FLOAT = re.compile(r'^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$')
_JAIL = Path(__file__).resolve().parents[4] / '.runtime' / 'code_distill_jail'


def _prepare_chroot():
    """Root-owned read-only runtime; no project data, home, proc, or credentials."""
    _JAIL.parent.mkdir(parents=True, exist_ok=True)
    with (_JAIL.parent / 'code_distill_jail.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        (_JAIL / 'dev').mkdir(parents=True, exist_ok=True)
        for name, minor, permissions in [('null', 3, 0o666), ('urandom', 9, 0o444)]:
            device = _JAIL / 'dev' / name
            if not device.exists():
                os.mknod(device, stat.S_IFCHR | permissions, os.makedev(1, minor))
                device.chmod(permissions)
        if (_JAIL / '.ready').exists():
            return _JAIL
        _JAIL.mkdir(exist_ok=True, mode=0o755)

        def include(src):
            src = Path(src)
            if not src.exists():
                return
            dst = _JAIL / str(src).lstrip('/')
            if src.is_dir():
                dst.mkdir(parents=True, exist_ok=True, mode=0o755)
                for child in src.iterdir():
                    if child.name not in {'site-packages', '__pycache__', 'test', 'tests', 'idlelib', 'tkinter', 'ensurepip'}:
                        include(child)
                return
            if not src.is_file() or src.stat().st_mode & stat.S_IWOTH:
                return
            dst.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            if dst.exists():
                return
            try:
                os.link(src.resolve(), dst)
            except OSError:
                shutil.copyfile(src, dst)
                dst.chmod(0o644)

        include(sysconfig.get_path('stdlib'))
        for package in ('pytest', '_pytest', 'pluggy', 'iniconfig', 'packaging', 'pygments'):
            spec = importlib.util.find_spec(package)
            if spec and spec.origin:
                include(Path(spec.origin).parent if spec.submodule_search_locations else Path(spec.origin))
        # Only shared libraries used by the Python stdlib extension modules.
        dynamic = Path(sysconfig.get_path('stdlib')) / 'lib-dynload'
        extensions = list(dynamic.glob('*.so'))
        if extensions:
            listing = subprocess.run(['/usr/bin/ldd', *map(str, extensions)], capture_output=True,
                                     text=True, timeout=45, check=False).stdout
            for match in re.findall(r'(?:=>\s+)?(/[^\s()]+)', listing):
                if Path(match).is_file():
                    include(match)
        (_JAIL / 'work').mkdir(exist_ok=True, mode=0o711)
        (_JAIL / 'dev').mkdir(exist_ok=True)
        # A regular writable null file is unnecessary: capture uses inherited FDs.
        (_JAIL / '.ready').write_text('stdlib+pytest; root owned; workers drop UID and capabilities\n')
    return _JAIL


def _equal(actual, expected):
    """Keep booleans/strings distinct; preserve sequence order and dict keys."""
    if isinstance(actual, bool) or isinstance(expected, bool):
        return type(actual) is type(expected) and actual == expected
    if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        if isinstance(actual, int) and isinstance(expected, int):
            return actual == expected
        try:
            return math.isfinite(actual) and math.isfinite(expected) and math.isclose(actual, expected, rel_tol=1e-6, abs_tol=1e-6)
        except (OverflowError,ValueError):
            return False
    if type(actual) is not type(expected):
        return False
    if isinstance(actual, list):
        return len(actual) == len(expected) and all(_equal(a, b) for a, b in zip(actual, expected))
    if isinstance(actual, dict):
        return actual.keys() == expected.keys() and all(_equal(actual[k], expected[k]) for k in actual)
    return actual == expected


def _text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return '\n'.join(str(v) for v in value)
    return str(value)


def _stdio_equal(actual, expected):
    left, right = _text(actual).split(), _text(expected).split()
    if len(left) != len(right):
        return False
    for a, b in zip(left, right):
        if a == b:
            continue
        # Only an explicitly floating-point gold token authorizes tolerance.
        # Integer/text gold tokens remain exact (including sign/leading zero).
        if not (_FLOAT.fullmatch(a) and _FLOAT.fullmatch(b) and any(c in b for c in '.eE')):
            return False
        if not _equal(float(a), float(b)):
            return False
    return True


def judge(row: dict, code: str, *, timeout: float = 15.0) -> dict:
    """Return accepted only after every supplied test passed. Timeout is per row."""
    started = time.monotonic()
    result = {'accepted': False, 'reason': '', 'tests_run': 0, 'tests_total': 0}

    def reject(reason, **extra):
        return {**result, 'reason': reason, 'elapsed_seconds': round(time.monotonic() - started, 4), **extra}

    if not isinstance(code, str) or not code.strip():
        return reject('empty_code')
    try:
        compile(code, '<candidate>', 'exec')
    except (SyntaxError, ValueError) as exc:
        return reject('syntax_error', detail=str(exc)[:500])
    tests = row.get('tests') or {}
    if isinstance(tests, str):
        try:
            tests = json.loads(tests)
        except (TypeError, ValueError):
            return reject('invalid_tests')
    if not isinstance(tests, dict):
        return reject('invalid_tests')
    metadata = row.get('metadata') or {}
    if any(tests.get(k) or row.get(k) or metadata.get(k) for k in ('checker', 'generated_checker', 'special_checker')):
        return reject('unsupported_checker')
    kind = row.get('test_type', 'stdio')
    expected = None
    if kind == 'pytest':
        test_code = tests.get('code') or ''
        try:
            tree = ast.parse(test_code)
        except (SyntaxError, ValueError):
            return reject('invalid_tests')
        count = sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_') for n in ast.walk(tree))
        if count == 0:
            return reject('empty_tests')
        mode, count = 'pytest', count
        payload = {'test_code': test_code, 'setup': tests.get('setup') or ''}
    elif kind == 'function' and tests.get('code'):
        try:
            tree = ast.parse(tests['code'])
        except (SyntaxError, ValueError):
            return reject('invalid_tests')
        count = sum(isinstance(n, ast.Assert) for n in tree.body)
        if not count:
            return reject('empty_tests')
        mode = 'assert'
        payload = {'test_code': tests['code'], 'setup': tests.get('setup') or '', 'test_count': count}
    elif kind in {'stdio', 'function'}:
        inputs, expected = tests.get('inputs'), tests.get('outputs')
        if not isinstance(inputs, list) or not isinstance(expected, list) or not inputs:
            return reject('empty_tests')
        if len(inputs) != len(expected):
            return reject('mismatched_test_counts')
        count, mode = len(inputs), kind
        if mode == 'function' and not tests.get('fn_name'):
            return reject('missing_fn_name')
        payload = {'inputs': [_text(v) for v in inputs] if mode == 'stdio' else inputs,
                   'fn_name': tests.get('fn_name')}
    else:
        return reject('unsupported_test_type')
    result['tests_total'] = count
    payload.update({'mode': mode, 'code': code, 'timeout': max(.1, float(timeout)),
                    'case_timeout': min(5., max(.1, float(timeout))), 'memory_mb': 1536})
    environment = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8',
                   'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONHASHSEED': '0',
                   'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1', 'OMP_NUM_THREADS': '1',
                   'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1'}
    try:
        jail = _prepare_chroot()
        with tempfile.TemporaryDirectory(prefix='code-judge-', dir=jail / 'work') as directory:
            job = Path(directory) / 'job.json'
            job.write_text(json.dumps(payload, ensure_ascii=False))
            payload['jail_root'] = str(jail)
            payload['jail_work'] = '/' + str(Path(directory).relative_to(jail))
            job.write_text(json.dumps(payload, ensure_ascii=False))
            environment['TMPDIR'] = directory
            with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
                process = subprocess.Popen([sys.executable, '-I', str(_WORKER), str(job)],
                                           cwd=directory, env=environment, stdin=subprocess.DEVNULL,
                                           stdout=stdout, stderr=stderr, start_new_session=True)
                try:
                    process.wait(timeout=max(.1, float(timeout)) + 1.0)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                    return reject('timeout')
                stdout.seek(0)
                out = stdout.read(12 * 1024 * 1024)
                stderr.seek(0)
                error = stderr.read(2048).decode('utf-8', errors='replace')
            if process.returncode != 0:
                return reject('worker_error', returncode=process.returncode, detail=error[-1000:])
            try:
                report = json.loads(out)
            except (ValueError, UnicodeDecodeError):
                return reject('invalid_worker_report', detail=error[-500:])
    except Exception as exc:
        return reject('sandbox_unavailable_runner', detail=f'{type(exc).__name__}: {exc}'[:500])
    if not (report.get('sandbox', {}).get('landlock') or report.get('sandbox', {}).get('chroot')) or not report.get('sandbox', {}).get('seccomp'):
        return reject('sandbox_unavailable', detail=report.get('detail', '')[:500])
    if not report.get('ok'):
        return reject(report.get('reason', 'execution_error'), tests_run=report.get('tests_run', 0),
                      detail=report.get('detail', '')[:500], sandbox=report['sandbox'])
    if mode in {'stdio', 'function'}:
        actual = report.get('outputs')
        if not isinstance(actual, list) or len(actual) != count:
            return reject('incomplete_tests', tests_run=len(actual or []))
        compare = _stdio_equal if mode == 'stdio' else _equal
        for i, (a, b) in enumerate(zip(actual, expected)):
            if not compare(a, b):
                return reject('wrong_answer', tests_run=i + 1, failed_case=i, sandbox=report['sandbox'])
    elif report.get('tests_run') != report.get('tests_total') or not report.get('tests_run'):
        return reject('incomplete_tests', tests_run=report.get('tests_run', 0))
    return {**result, 'accepted': True, 'reason': 'passed',
            'tests_run': report.get('tests_run', count), 'tests_total': report.get('tests_total', count),
            'sandbox': report['sandbox'], 'elapsed_seconds': round(time.monotonic() - started, 4)}
