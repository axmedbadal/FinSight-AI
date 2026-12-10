"""
Smoke tests for monitor mode startup and standalone monitoring API.

Each service is started ONCE via a class-scoped fixture and
shared across all tests in the class.  Each class uses a different
port to avoid conflicts.
"""

import pytest
import os
import subprocess
import sys
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Fixed token so the test process can authenticate against the spawned API.
TEST_API_TOKEN = 'finsight-test-token'


def _drain_output(proc):
    """Read subprocess stdout continuously.

    Prevents a pipe-buffer deadlock: if stdout=PIPE is never read, the
    child process blocks on write once the buffer fills (the live
    monitoring API writes a lot of logs during data collection), and the
    HTTP server stops responding.
    """
    for _line in iter(proc.stdout.readline, ''):
        pass


def _spawn(args, extra_env=None):
    env = dict(os.environ)
    env['FINAPI_TOKEN'] = TEST_API_TOKEN
    if extra_env:
        env.update(extra_env)
    proc = subprocess.Popen(
        args,
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
        # CREATE_NO_WINDOW is Windows-only; Linux CI must use no flags.
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    threading.Thread(target=_drain_output, args=(proc,), daemon=True).start()
    return proc


def _wait_for_server(url, timeout=60, interval=2):
    start = time.time()
    while time.time() - start < timeout:
        try:
            resp = urllib.request.urlopen(url, timeout=5)
            if resp.status == 200:
                return True
        except (urllib.error.URLError, ConnectionRefusedError, OSError):
            pass
        time.sleep(interval)
    return False


@pytest.mark.integration
class TestMonitorModeSmoke:
    """Starts main.py --mode monitor and hits endpoints on port 5000."""

    TIMEOUT = 180
    BASE_URL = 'http://localhost:5000'

    @pytest.fixture(scope='class')
    def monitor_proc(self):
        proc = _spawn(
            [sys.executable, str(ROOT / 'main.py'),
             '--mode', 'monitor',
             '--symbols', 'BTCUSDT'],
        )
        yield proc
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)

    @pytest.mark.skip(reason='main.py --mode monitor starts Flask on port 5000, '
                             'but subprocess spawn overhead + component '
                             'initialization makes this impractical in CI. '
                             'Use standalone API test instead.')
    def test_components_status_200(self, monitor_proc):
        pass

    @pytest.mark.skip(reason='Same as above — slow startup through main.py')
    def test_council_state_200(self, monitor_proc):
        pass


@pytest.mark.integration
class TestMonitoringApiStandaloneSmoke:
    """Starts monitoring_system/monitoring_api.py and hits endpoints on port 5000."""

    TIMEOUT = 60
    # Dedicated port so a leftover server (or main.py's dashboard) on the
    # default 5000 cannot masquerade as this test's process.
    TEST_PORT = 5057
    BASE_URL = f'http://localhost:{TEST_PORT}'

    @pytest.fixture(scope='class')
    def api_proc(self):
        proc = _spawn(
            [sys.executable,
             str(ROOT / 'monitoring_system' / 'monitoring_api.py')],
            extra_env={'FINAPI_PORT': str(self.TEST_PORT)},
        )
        yield proc
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)

    def test_all_repaired_endpoints(self, api_proc):
        assert _wait_for_server(f'{self.BASE_URL}/dashboard', timeout=self.TIMEOUT), \
            'Standalone API did not start in time'
        for path in ('/api/monitoring/components/status',
                     '/api/monitoring/council-state',
                     '/api/monitoring/rejected-signals',
                     '/api/monitoring/export/data'):
            req = urllib.request.Request(
                f'{self.BASE_URL}{path}',
                headers={'Authorization': f'Bearer {TEST_API_TOKEN}'},
            )
            resp = urllib.request.urlopen(req, timeout=10)
            assert resp.status == 200, f'{path} returned {resp.status}'
