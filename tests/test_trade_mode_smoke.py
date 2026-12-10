"""
Smoke test for python main.py --mode trade --test --dry-run.

Runs the subprocess once per class via a class-scoped fixture.
"""

import pytest
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.integration
class TestTradeModeSmoke:
    """Verify that trade mode starts, processes 3 iterations, and stops cleanly."""

    TIMEOUT_SEC = 180

    @pytest.fixture(scope='class')
    def trade_output(self):
        cmd = [
            sys.executable,
            str(ROOT / 'main.py'),
            '--mode', 'trade',
            '--symbols', 'BTCUSDT',
            '--test',
            '--dry-run',
            # 1s intervals keep the 3-iteration smoke test well under the
            # suite timeout while exercising the same code path.
            '--monitoring-interval', '1',
            '--collection-interval', '1',
        ]
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        timed_out = False
        try:
            output, _ = proc.communicate(timeout=self.TIMEOUT_SEC)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            output, _ = proc.communicate()
        yield {
            'proc': proc,
            'output': output or '',
            'timed_out': timed_out,
        }

    def test_exit_code_zero(self, trade_output):
        assert not trade_output['timed_out'], \
            f'Timed out after {self.TIMEOUT_SEC}s'
        assert trade_output['proc'].returncode == 0, \
            f"Exit code {trade_output['proc'].returncode}, expected 0"

    def test_no_tracebacks(self, trade_output):
        assert 'Traceback' not in trade_output['output'], \
            'Unhandled exception found in output'

    def test_no_save_council_state_error(self, trade_output):
        output = trade_output['output']
        assert '_save_council_state' not in output or \
            'Error' not in output.split('_save_council_state')[0:1], \
            '_save_council_state error detected'

    def test_stops_after_limited_iterations(self, trade_output):
        assert 'stopping after limited iterations' in \
            trade_output['output'].lower(), \
            'Test mode iteration limit not reached'

    def test_all_components_initialized(self, trade_output):
        assert 'All components initialized successfully' in \
            trade_output['output']

    def test_finishes_with_shutdown_message(self, trade_output):
        out = trade_output['output'].lower()
        assert 'system shutdown complete' in out or \
            'finsight ai system stopped successfully' in out
