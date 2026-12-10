"""
Lightweight smoke tests for python main.py modes: backtest, analyze, train.

Each mode is run ONCE per class via a class-scoped fixture to keep
total test time manageable.
"""

import pytest
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run_mode(mode, extra_args=None, timeout=120):
    cmd = [
        sys.executable,
        str(ROOT / 'main.py'),
        '--mode', mode,
        '--symbols', 'BTCUSDT',
    ]
    if extra_args:
        cmd.extend(extra_args)

    proc = subprocess.Popen(
        cmd,
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    # communicate() drains the pipes and enforces a real wall-clock timeout.
    # The previous readline() loop could block forever if the child went silent.
    timed_out = False
    try:
        output, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        output, _ = proc.communicate()
    return {
        'proc': proc,
        'output': output or '',
        'timed_out': timed_out,
    }


@pytest.mark.integration
class TestBacktestModeSmoke:
    TIMEOUT = 180

    @pytest.fixture(scope='class')
    def backtest_output(self):
        return _run_mode('backtest', timeout=self.TIMEOUT)

    def test_exit_code(self, backtest_output):
        assert not backtest_output['timed_out'], \
            f'Backtest timed out after {self.TIMEOUT}s'
        assert backtest_output['proc'].returncode == 0, \
            f"Exit code {backtest_output['proc'].returncode}, expected 0"

    def test_no_tracebacks(self, backtest_output):
        assert 'Traceback' not in backtest_output['output'], \
            'Unhandled exception in backtest output'

    def test_completes(self, backtest_output):
        out = backtest_output['output'].lower()
        assert 'system shutdown complete' in out or \
            'stopped successfully' in out, \
            'Backtest did not shut down cleanly'


@pytest.mark.integration
class TestAnalyzeModeSmoke:
    TIMEOUT = 180

    @pytest.fixture(scope='class')
    def analyze_output(self):
        return _run_mode('analyze', timeout=self.TIMEOUT)

    def test_exit_code(self, analyze_output):
        assert not analyze_output['timed_out'], \
            f'Analyze timed out after {self.TIMEOUT}s'
        assert analyze_output['proc'].returncode in (0, 1), \
            f"Exit code {analyze_output['proc'].returncode}, expected 0 or 1"

    def test_no_tracebacks(self, analyze_output):
        assert 'Traceback' not in analyze_output['output'], \
            'Unhandled exception in analyze output'

    def test_completes(self, analyze_output):
        out = analyze_output['output'].lower()
        assert 'system shutdown complete' in out or \
            'stopped successfully' in out or \
            'shutdown complete' in out, \
            'Analyze did not shut down cleanly'


@pytest.mark.integration
@pytest.mark.slow
class TestTrainModeSmoke:
    TIMEOUT = 300

    @pytest.fixture(scope='class')
    def train_output(self, tmp_path_factory):
        # Never train into the production models/ directory: the smoke test
        # uses 2 epochs / 1 model, which would overwrite the real ensemble
        # with a throwaway checkpoint. Point models_dir at a temp dir instead.
        tmp = tmp_path_factory.mktemp('train_smoke')
        config = json.loads((ROOT / 'config.json').read_text())
        config['models_dir'] = str(tmp / 'models')
        config_path = tmp / 'config.json'
        config_path.write_text(json.dumps(config))
        return _run_mode(
            'train',
            # Keep the smoke test fast: one model, two epochs still exercises
            # the full load -> feature-engineer -> train -> save -> shutdown path.
            extra_args=['--config', str(config_path),
                        '--model-type', 'lstm', '--epochs', '2',
                        '--ensemble-size', '1', '--sequence-length', '20'],
            timeout=self.TIMEOUT,
        )

    def test_exit_code(self, train_output):
        assert not train_output['timed_out'], \
            f'Train timed out after {self.TIMEOUT}s'
        assert train_output['proc'].returncode == 0, \
            f"Exit code {train_output['proc'].returncode}, expected 0"

    def test_no_tracebacks(self, train_output):
        assert 'Traceback' not in train_output['output'], \
            'Unhandled exception in train output'

    def test_completes(self, train_output):
        out = train_output['output'].lower()
        assert 'system shutdown complete' in out or \
            'stopped successfully' in out, \
            'Train did not shut down cleanly'
