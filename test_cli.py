#!/usr/bin/env python3
"""
Smoke test of the main.py CLI: help + every bounded operation mode.

Test mode (--test) caps collection/trading/training so this file always
terminates; each subprocess has a hard timeout so a hung child cannot
stall the suite.
"""

import subprocess
import sys

TIMEOUT = 240


def _run(args):
    return subprocess.run(
        [sys.executable, 'main.py'] + args,
        capture_output=True,
        text=True,
        timeout=TIMEOUT,
    )


def test_cli():
    """Test the CLI help and bounded operation modes."""
    print("Testing FinSight AI Main CLI")
    print("=" * 40)

    print("1. Testing help command...")
    result = _run(['--help'])
    assert result.returncode == 0, f"help failed: {result.stderr}"
    assert 'Operation Modes:' in result.stdout
    print("OK help command works")

    print("\n2. Testing config validation...")
    result = _run([
        '--mode', 'analyze', '--symbols', 'BTCUSDT',
        '--log-level', 'WARNING', '--test', '--dry-run',
    ])
    assert result.returncode == 0, f"analyze failed: {result.stderr[-2000:]}"
    print("OK CLI parsing + analyze mode work")

    print("\n3. Testing bounded operation modes...")
    common = [
        '--symbols', 'BTCUSDT', '--test', '--dry-run',
        '--log-level', 'WARNING',
        '--collection-interval', '1',
        '--monitoring-interval', '1',
    ]
    for mode in ['collect', 'analyze', 'backtest', 'train']:
        result = _run(['--mode', mode] + common)
        assert result.returncode == 0, (
            f"{mode} mode failed (exit {result.returncode}):\n"
            f"{result.stderr[-2000:]}"
        )
        assert 'Traceback' not in result.stderr, (
            f"{mode} mode raised an unhandled exception:\n{result.stderr[-2000:]}"
        )
        print(f"OK {mode} mode ran and shut down cleanly")

    print("\nCLI Testing Complete!")


if __name__ == "__main__":
    test_cli()
