"""Backup -> restore round-trip tests for DataBackupManager.

These exercise the real implementation (pickle files on disk plus a JSON
registry) rather than mocks, so a broken checksum or serialization path
fails here instead of only at restore time in production.
"""

from __future__ import annotations

import pandas as pd
import pytest

from error_handling.recovery.data_recovery import DataBackupManager


@pytest.fixture()
def manager(tmp_path) -> DataBackupManager:
    return DataBackupManager(
        {
            "backup_location": str(tmp_path / "backups"),
            "retention_days": 30,
            "compression_enabled": False,
            "checksum_validation": True,
            "max_backups_per_dataset": 10,
        }
    )


@pytest.mark.unit
class TestBackupRestore:
    def test_dict_round_trip_preserves_payload(self, manager) -> None:
        payload = {"symbol": "BTCUSDT", "positions": [1, 2, 3], "nested": {"ok": True}}

        backup = manager.create_backup(payload, "positions.json", data_type="positions")
        restored = manager.restore_backup(backup.backup_id)

        assert restored == payload
        assert backup.checksum
        assert backup.size_bytes > 0
        assert backup.data_type == "positions"

    def test_dataframe_round_trip_preserves_shape_and_values(self, manager) -> None:
        df = pd.DataFrame(
            {
                "timestamp": pd.date_range("2024-01-01", periods=5, freq="h"),
                "close": [100.0, 101.5, 99.0, 102.25, 103.0],
            }
        )

        backup = manager.create_backup(df, "candles.parquet", data_type="market_data")
        restored = manager.restore_backup(backup.backup_id)

        assert isinstance(restored, pd.DataFrame)
        pd.testing.assert_frame_equal(restored, df)

    def test_restore_unknown_backup_returns_none(self, manager) -> None:
        assert manager.restore_backup("does-not-exist") is None

    def test_checksum_mismatch_blocks_restore(self, manager) -> None:
        backup = manager.create_backup({"a": 1}, "tampered.json", data_type="test")

        # Corrupt the file after the checksum was recorded.
        with open(backup.backup_path, "ab") as handle:
            handle.write(b"corruption")

        assert manager.restore_backup(backup.backup_id) is None

    def test_missing_backup_file_returns_none(self, manager) -> None:
        backup = manager.create_backup({"a": 1}, "deleted.json", data_type="test")

        import os

        os.remove(backup.backup_path)

        assert manager.restore_backup(backup.backup_id) is None
