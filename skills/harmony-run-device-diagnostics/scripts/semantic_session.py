"""Small hmdriver2 1.4.4 session adapter; caller owns target resolution, lease and awake gate."""
import importlib.metadata
import logging
import re
import subprocess
import time
import uuid
from contextlib import contextmanager


def hdc(hdc_path, target, *args):
    result = subprocess.run([hdc_path, '-t', target, *args], capture_output=True,
                            text=True, timeout=20, check=True)
    if '[Fail]' in result.stdout or 'error:' in result.stdout.lower():
        raise RuntimeError(result.stdout.strip())
    return result.stdout


def service_pids(output):
    rows = [line.split(None, 7) for line in output.splitlines()]
    return {row[1] for row in rows if len(row) == 8 and row[1].isdigit()
            and row[7].strip() == 'uitest start-daemon singleness'}


@contextmanager
def session(target, hdc_path):
    """Refuse a shared daemon; preserve agent.so and clean this invocation's resources."""
    if not target or target.strip() != target or re.search(r'[^a-zA-Z0-9.:_-]', target):
        raise ValueError('Pass the resolved full target explicitly')
    if importlib.metadata.version('hmdriver2') != '1.4.4':
        raise RuntimeError('This adapter was reviewed for hmdriver2==1.4.4')
    from hmdriver2 import logger
    from hmdriver2.driver import Driver
    logger.setLevel(logging.WARNING)
    before = service_pids(hdc(hdc_path, target, 'shell', 'ps', '-ef'))
    existing = hdc(hdc_path, target, 'shell',
                   'if [ -e /data/local/tmp/agent.so ]; then echo PRESENT; else echo ABSENT; fi')
    if before or existing.strip() not in ('ABSENT', 'PRESENT'):
        raise RuntimeError('Existing singleness daemon or invalid agent probe; preserve active session')
    backup = '/data/local/tmp/semantic-agent-backup-' + uuid.uuid4().hex
    if existing.strip() == 'PRESENT':
        hdc(hdc_path, target, 'shell', 'mv', '/data/local/tmp/agent.so', backup)
    driver = None
    body_error = None
    try:
        driver = Driver(target)
        yield driver
    except BaseException as exc:
        body_error = exc
        raise
    finally:
        cleanup_errors = []
        def cleanup(*args):
            try:
                return hdc(hdc_path, target, *args)
            except Exception as exc:
                cleanup_errors.append(f'{args}: {exc}')
                return ''
        # Driver caches even an incompletely initialized instance.
        obj = driver if driver is not None else Driver._instance.get(target)
        if obj is not None:
            client = getattr(obj, '_client', None)
            if client:
                if client.sock:
                    client.sock.close()
                    client.sock = None
                # release() can create a forward when init failed before local_port was evaluated.
                port = client.__dict__.get('local_port')
                if port is not None:
                    cleanup('fport', 'rm', f'tcp:{port}', 'tcp:8012')
                obj._client = None
            Driver._instance.pop(target, None)
        after = service_pids(cleanup('shell', 'ps', '-ef'))
        for pid in after - before:
            cleanup('shell', 'kill', '-9', pid)
        cleanup('shell', 'rm', '-f', '/data/local/tmp/agent.so')
        if existing.strip() == 'PRESENT':
            cleanup('shell', 'mv', backup, '/data/local/tmp/agent.so')
        remaining = service_pids(cleanup('shell', 'ps', '-ef')) - before
        if remaining:
            cleanup_errors.append(f'Owned daemon still running: {sorted(remaining)}')
        if cleanup_errors:
            message = f'Cleanup incomplete; backup path {backup}: ' + '; '.join(cleanup_errors)
            if body_error is not None:
                body_error.add_note(message)
            else:
                raise RuntimeError(message)


def wait_count(driver, selector, expected, timeout=4, poll=0.1):
    """One exact selector; no hidden retries, API failures propagate immediately.

    timeout bounds polling, not an in-flight RPC (driver socket timeout is 20 s).
    """
    if len(selector) != 1:
        raise ValueError('1.4.4 selector chaining is not reliable; use one unique ID')
    start = time.monotonic()
    attempts = 0
    while True:
        attempts += 1
        count = driver(**selector).count
        elapsed = time.monotonic() - start
        if count == expected:
            return {'selector': selector, 'expected': expected, 'observed': count,
                    'attempts': attempts, 'elapsedMs': round(elapsed * 1000, 1)}
        if elapsed >= timeout:
            raise TimeoutError(f'{selector}: expected {expected}, observed {count}; '
                               f'{elapsed:.3f}s / polling budget {timeout}s')
        time.sleep(min(poll, timeout - elapsed))


def unique(driver, selector):
    if len(selector) != 1:
        raise ValueError('Use one unique selector')
    obj = driver(**selector)
    # 1.4.4's public count + find_component performs two independent searches.
    # Bind the sole result of one search, so the checked set is the selected set.
    components = obj._UiObject__find_components()
    if not components or len(components) != 1:
        raise AssertionError(f'Not unique: {selector}; observed {len(components or [])}')
    obj._component = components[0]
    return obj
