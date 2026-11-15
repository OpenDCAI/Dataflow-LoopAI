"""Private Linux execution worker. Never run generated code before confinement."""
from __future__ import annotations

import ast
import contextlib
import ctypes
import ctypes.util
import errno
import io
import json
import math
import os
from pathlib import Path
import resource
import signal
import sys
import sysconfig
import tempfile
import traceback
import typing


class CaseTimeout(BaseException):
    pass


def _alarm(signum, frame):
    raise CaseTimeout('test execution timed out')


def _sandbox(directory, timeout, memory_mb, jail_root, jail_work):
    """Landlock filesystem allowlist + seccomp deny network/process creation."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    if libc.prctl(38, 1, 0, 0, 0):  # PR_SET_NO_NEW_PRIVS
        raise OSError(ctypes.get_errno(), 'no_new_privs')
    libc.prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE
    # Resolve/load seccomp before filesystem confinement (find_library may spawn ldconfig).
    lib = ctypes.CDLL('libseccomp.so.2', use_errno=True)
    abi = libc.syscall(444, 0, 0, 1)  # landlock_create_ruleset VERSION
    chroot = False
    if abi < 1:
        if os.geteuid() != 0 or not jail_root:
            raise OSError(ctypes.get_errno(), 'Landlock unavailable; privileged chroot required')
        uid = 100000 + os.getpid()
        os.chown(directory, uid, uid)
        os.chmod(directory, 0o700)
        os.chroot(jail_root)
        os.chdir(jail_work)
        # Drop all supplementary groups, real/effective/saved UID and GID.
        os.setgroups([])
        os.setresgid(uid, uid, uid)
        os.setresuid(uid, uid, uid)
        directory = jail_work
        tempfile.tempdir = directory
        os.environ['TMPDIR'] = directory
        # No saved root capability or externally reachable cwd remains.
        if os.geteuid() == 0:
            raise RuntimeError('failed to drop root')
        chroot = True
    if not chroot:
        _landlock(libc, abi, directory)
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    ctx = lib.seccomp_init(0x7fff0000)  # ALLOW
    if not ctx:
        raise RuntimeError('seccomp_init failed')
    denied = ('socket socketpair connect bind listen accept accept4 sendto sendmsg recvfrom recvmsg '
              'fork vfork clone clone3 execve execveat ptrace process_vm_readv process_vm_writev '
              'kill tkill tgkill pidfd_open pidfd_getfd pidfd_send_signal '
              'mount umount2 pivot_root chroot unshare setns bpf perf_event_open '
              'io_uring_setup io_uring_enter io_uring_register open_by_handle_at name_to_handle_at '
              'reboot kexec_load init_module finit_module delete_module').split()
    try:
        for name in denied:
            nr = lib.seccomp_syscall_resolve_name(name.encode())
            if nr >= 0 and lib.seccomp_rule_add(ctx, 0x00050000 | errno.EPERM, nr, 0):
                raise RuntimeError('seccomp_rule_add ' + name)
        if lib.seccomp_load(ctx):
            raise RuntimeError('seccomp_load failed')
    finally:
        lib.seccomp_release(ctx)
    resource.setrlimit(resource.RLIMIT_AS, (memory_mb * 1024**2, memory_mb * 1024**2))
    cpu = max(1, math.ceil(timeout))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
    resource.setrlimit(resource.RLIMIT_FSIZE, (8 * 1024**2, 8 * 1024**2))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    return {'landlock': not chroot, 'landlock_abi': max(0, abi), 'chroot': chroot,
            'uid': os.geteuid(), 'seccomp': True, 'memory_mb': memory_mb, 'cpu_seconds': cpu}


def _landlock(libc, abi, directory):
    handled = (1 << (15 if abi >= 3 else 14 if abi >= 2 else 13)) - 1
    if abi >= 5:
        handled |= 1 << 15  # ioctl_dev

    class Ruleset(ctypes.Structure):
        _fields_ = [('handled_access_fs', ctypes.c_uint64)]

    class PathBeneath(ctypes.Structure):
        _pack_ = 1
        _fields_ = [('allowed_access', ctypes.c_uint64), ('parent_fd', ctypes.c_int32)]

    attr = Ruleset(handled)
    ruleset = libc.syscall(444, ctypes.byref(attr), ctypes.sizeof(attr), 0)
    if ruleset < 0:
        raise OSError(ctypes.get_errno(), 'landlock_create_ruleset')
    read_access = (1 << 2) | (1 << 3)  # read_file, read_dir
    paths = {str(Path(sysconfig.get_path('stdlib')).resolve()): read_access,
             str(Path(sysconfig.get_path('platstdlib')).resolve()): read_access,
             str(Path(sysconfig.get_path('purelib')).resolve()): read_access,
             str(Path(sysconfig.get_path('platlib')).resolve()): read_access,
             '/usr/lib': read_access, '/lib': read_access, '/lib64': read_access,
             directory: handled & ~(1 << 0),
             '/dev/null': (1 << 1) | (1 << 2), '/dev/urandom': (1 << 2)}
    try:
        for path, access in paths.items():
            if not os.path.exists(path):
                continue
            fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
            try:
                if not os.path.isdir(path):
                    access &= ~((1 << 3) | (1 << 4) | (1 << 5) | (1 << 6) | (1 << 7) |
                                (1 << 8) | (1 << 9) | (1 << 10) | (1 << 11) | (1 << 12) | (1 << 13))
                rule = PathBeneath(access, fd)
                if libc.syscall(445, ruleset, 1, ctypes.byref(rule), 0):
                    raise OSError(ctypes.get_errno(), 'landlock_add_rule ' + path)
            finally:
                os.close(fd)
        if libc.syscall(446, ruleset, 0):
            raise OSError(ctypes.get_errno(), 'landlock_restrict_self')
    finally:
        os.close(ruleset)


@contextlib.contextmanager
def _capture(stdin=''):
    """Real FD-backed streams support input(), buffer, os.read and os.write."""
    old_streams = sys.stdin, sys.stdout, sys.stderr
    saved = [os.dup(i) for i in range(3)]
    with tempfile.TemporaryFile() as inp, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        inp.write(stdin.encode())
        inp.seek(0)
        os.dup2(inp.fileno(), 0)
        os.dup2(out.fileno(), 1)
        os.dup2(err.fileno(), 2)
        streams = (io.TextIOWrapper(os.fdopen(os.dup(0), 'rb'), encoding='utf-8'),
                   io.TextIOWrapper(os.fdopen(os.dup(1), 'wb'), encoding='utf-8', write_through=True),
                   io.TextIOWrapper(os.fdopen(os.dup(2), 'wb'), encoding='utf-8', write_through=True))
        sys.stdin, sys.stdout, sys.stderr = streams
        try:
            yield out
        finally:
            for stream in streams:
                try:
                    stream.flush()
                except Exception:
                    pass
            for i, fd in enumerate(saved):
                os.dup2(fd, i)
                os.close(fd)
            sys.stdin, sys.stdout, sys.stderr = old_streams
            for stream in streams:
                try:
                    stream.close()
                except Exception:
                    pass


def _namespace(name='__main__'):
    # Public annotation imports are harness compatibility, never reference code.
    ns = {'__name__': name, '__file__': 'solution.py'}
    ns.update({k: getattr(typing, k) for k in ('List', 'Optional', 'Tuple', 'Dict', 'Set', 'Any', 'Union')})
    return ns


def _pytest(job):
    import pytest
    (Path.cwd() / 'solution.py').write_text(job['code'])
    test_file = Path.cwd() / 'test_solution.py'
    test_file.write_text((job.get('setup') or '') + '\n' + job['test_code'])

    class Results:
        collected = 0
        passed = 0
        failed = 0
        skipped = 0

        def pytest_collection_finish(self, session):
            self.collected = len(session.items)

        def pytest_runtest_logreport(self, report):
            if report.failed:
                self.failed += 1
            if report.skipped or getattr(report, 'wasxfail', None):
                self.skipped += 1
            if report.when == 'call' and report.passed and not getattr(report, 'wasxfail', None):
                self.passed += 1

    results = Results()
    with _capture():
        exit_code = pytest.main(['-q', '-p', 'no:cacheprovider', '--confcutdir=' + str(Path.cwd()),
                                 '--basetemp=' + str(Path.cwd() / 'pytest-tmp'), str(test_file)], plugins=[results])
    return {'ok': int(exit_code) == 0 and results.collected > 0 and results.passed == results.collected and not results.failed and not results.skipped,
            'reason': 'pytest_failed', 'tests_run': results.passed + results.failed,
            'tests_total': results.collected, 'pytest_exit_code': int(exit_code)}


def _execute(job):
    mode = job['mode']
    compiled = compile(job['code'], 'solution.py', 'exec')
    if mode == 'pytest':
        return _pytest(job)
    if mode == 'assert':
        ns = _namespace()
        with _capture():
            exec(compiled, ns)
            exec(compile(job.get('setup') or '', 'test_setup.py', 'exec'), ns)
            tree = ast.parse(job['test_code'])
            run = 0
            for statement in tree.body:
                exec(compile(ast.Module(body=[statement], type_ignores=[]), 'test_asserts.py', 'exec'), ns)
                if isinstance(statement, ast.Assert):
                    run += 1
        return {'ok': True, 'tests_run': run, 'tests_total': job['test_count']}
    outputs = []
    for i, input_value in enumerate(job['inputs']):
        signal.setitimer(signal.ITIMER_REAL, job['case_timeout'])
        try:
            with _capture(input_value if mode == 'stdio' else '') as out:
                ns = _namespace()
                try:
                    exec(compiled, ns)
                except SystemExit as exc:
                    if exc.code not in (None, 0):
                        raise
                    if mode != 'stdio':
                        raise RuntimeError('function code exited before call')
                if mode == 'function':
                    fn_name = job['fn_name']
                    fn = ns.get(fn_name)
                    if not callable(fn) and isinstance(ns.get('Solution'), type):
                        fn = getattr(ns['Solution'](), fn_name, None)
                    if not callable(fn):
                        raise RuntimeError('missing function ' + fn_name)
                    args = input_value
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except (ValueError, TypeError):
                            args = ast.literal_eval(args)
                    if not isinstance(args, list):
                        args = [args]
                    value = fn(*args)
                    # JSON roundtrip checks serializability while retaining scalar types.
                    value = json.loads(json.dumps(value, allow_nan=False))
                else:
                    sys.stdout.flush()
                    out.seek(0)
                    raw = out.read(2 * 1024**2 + 1)
                    if len(raw) > 2 * 1024**2:
                        raise RuntimeError('output_limit_exceeded')
                    value = raw.decode('utf-8')
            outputs.append(value)
        except CaseTimeout:
            return {'ok': False, 'reason': 'timeout', 'tests_run': i, 'tests_total': len(job['inputs'])}
        except BaseException as exc:
            return {'ok': False, 'reason': 'execution_error', 'tests_run': i, 'tests_total': len(job['inputs']),
                    'detail': f'{type(exc).__name__}: {exc}'[:500]}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
    return {'ok': True, 'outputs': outputs, 'tests_run': len(outputs), 'tests_total': len(outputs)}


def main():
    job_path = Path(sys.argv[1])
    job = json.loads(job_path.read_text())
    directory = str(job_path.parent.resolve())
    job_path.unlink()  # Do not leave reference/hidden-test payload on disk.
    # Load Python harness dependencies before confinement; generated imports remain restricted.
    if job['mode'] == 'pytest':
        import pytest  # noqa: F401
    sandbox = {}
    try:
        sandbox = _sandbox(directory, job['timeout'], job['memory_mb'], job.get('jail_root'), job.get('jail_work'))
        signal.signal(signal.SIGALRM, _alarm)
        signal.setitimer(signal.ITIMER_REAL, max(.1, job['timeout']))
        report = _execute(job)
    except CaseTimeout:
        report = {'ok': False, 'reason': 'timeout', 'tests_run': 0}
    except BaseException as exc:
        report = {'ok': False, 'reason': 'execution_error' if sandbox else 'sandbox_unavailable',
                  'detail': f'{type(exc).__name__}: {exc}'[:500], 'tests_run': 0}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    report['sandbox'] = sandbox
    print(json.dumps(report, ensure_ascii=False, allow_nan=False), flush=True)


if __name__ == '__main__':
    main()
