"""
Persistence and recovery system for state management and data integrity.
Provides automatic state saving, system restart recovery, and integrity checking.
"""

import logging
import json
import pickle
import hashlib
import sqlite3
import threading
from typing import Any, Dict, List, Optional, Callable, Union, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from enum import Enum
import time
import uuid

from ..exceptions import (
    StateSaveError, StateLoadError, DataCorruptionError, 
    PersistenceError, FinSightError
)


class StateType(Enum):
    """Types of application state."""
    SYSTEM_CONFIG = "system_config"
    MODEL_STATE = "model_state"
    AGENT_STATE = "agent_state"
    CACHE_STATE = "cache_state"
    USER_SESSION = "user_session"
    PROCESS_STATE = "process_state"
    BACKUP_STATE = "backup_state"
    MONITORING_STATE = "monitoring_state"


class StorageBackend(Enum):
    """Storage backend types."""
    FILE = "file"
    DATABASE = "database"
    CLOUD = "cloud"
    MEMORY = "memory"


@dataclass
class StateRecord:
    """Represents a state record in storage."""
    state_id: str
    state_type: StateType
    component: str
    data: Any
    created_at: datetime
    last_modified: datetime
    version: int
    checksum: str
    size_bytes: int
    metadata: Dict[str, Any] = field(default_factory=dict)
    tags: List[str] = field(default_factory=list)


@dataclass
class IntegrityCheck:
    """Results of data integrity check."""
    state_id: str
    check_timestamp: datetime
    is_valid: bool
    checksum_matches: bool
    structure_valid: bool
    size_reasonable: bool
    issues: List[str]
    recommendations: List[str]


class StateManager:
    """Manages application state persistence and recovery."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or self._default_config()
        self.logger = logging.getLogger('state_manager')
        
        # Storage configuration
        self.storage_backend = StorageBackend(self.config.get('storage_backend', 'file'))
        self.storage_path = Path(self.config.get('storage_path', './state_data'))
        self.storage_path.mkdir(exist_ok=True)
        
        # State storage
        self.state_registry: Dict[str, StateRecord] = {}
        self.active_states: Dict[str, Any] = {}
        
        # Auto-save configuration
        self.auto_save_enabled = self.config.get('auto_save_enabled', True)
        self.auto_save_interval = self.config.get('auto_save_interval', 300)  # 5 minutes
        self.max_versions = self.config.get('max_versions', 10)
        
        # Threading
        self.auto_save_thread: Optional[threading.Thread] = None
        self.save_lock = threading.Lock()
        self.save_in_progress = False
        
        # Initialize storage
        self._initialize_storage()
        
        # Start auto-save if enabled
        if self.auto_save_enabled:
            self._start_auto_save()
    
    def _default_config(self) -> Dict:
        """Default configuration for state manager."""
        return {
            'storage_backend': 'file',
            'storage_path': './state_data',
            'auto_save_enabled': True,
            'auto_save_interval': 300,  # 5 minutes
            'max_versions': 10,
            'encryption_enabled': False,
            'compression_enabled': True,
            'backup_enabled': True,
            'integrity_checking': True,
            'cleanup_interval': 86400  # 24 hours
        }
    
    def _initialize_storage(self):
        """Initialize the storage backend."""
        if self.storage_backend == StorageBackend.DATABASE:
            self._initialize_database()
        else:
            self._initialize_file_storage()
    
    def _initialize_database(self):
        """Initialize database storage."""
        db_path = self.storage_path / 'state_manager.db'
        
        try:
            with sqlite3.connect(str(db_path)) as conn:
                conn.execute('''
                    CREATE TABLE IF NOT EXISTS state_records (
                        state_id TEXT PRIMARY KEY,
                        state_type TEXT NOT NULL,
                        component TEXT NOT NULL,
                        data BLOB NOT NULL,
                        created_at TEXT NOT NULL,
                        last_modified TEXT NOT NULL,
                        version INTEGER NOT NULL,
                        checksum TEXT NOT NULL,
                        size_bytes INTEGER NOT NULL,
                        metadata TEXT,
                        tags TEXT
                    )
                ''')
                
                conn.execute('''
                    CREATE INDEX IF NOT EXISTS idx_state_type 
                    ON state_records(state_type)
                ''')
                
                conn.execute('''
                    CREATE INDEX IF NOT EXISTS idx_component 
                    ON state_records(component)
                ''')
                
                self.logger.info("Database storage initialized")
                
        except Exception as e:
            self.logger.error(f"Failed to initialize database: {e}")
            raise StateLoadError(
                state_type="database",
                storage_location=str(db_path),
                error=str(e)
            )
    
    def _initialize_file_storage(self):
        """Initialize file storage."""
        # Ensure directories exist
        for state_type in StateType:
            (self.storage_path / state_type.value).mkdir(exist_ok=True)
        
        # Load existing state registry
        self._load_state_registry()
    
    def _start_auto_save(self):
        """Start the auto-save thread."""
        self.auto_save_thread = threading.Thread(target=self._auto_save_loop, daemon=True)
        self.auto_save_thread.start()
        self.logger.info("Auto-save thread started")
    
    def _auto_save_loop(self):
        """Auto-save loop running in separate thread."""
        while True:
            try:
                time.sleep(self.auto_save_interval)
                
                if not self.save_in_progress and self.active_states:
                    self._auto_save_states()
                    
            except Exception as e:
                self.logger.error(f"Error in auto-save loop: {e}")
                time.sleep(60)  # Wait before retry
    
    def _auto_save_states(self):
        """Automatically save active states."""
        with self.save_lock:
            if self.save_in_progress:
                return
            
            self.save_in_progress = True
        
        try:
            self.logger.debug("Starting auto-save of active states")
            
            for state_id, data in self.active_states.items():
                try:
                    if state_id in self.state_registry:
                        record = self.state_registry[state_id]
                        # Only save if modified
                        if data != record.data:
                            self.save_state(state_id, data, auto_save=True)
                except Exception as e:
                    self.logger.error(f"Auto-save failed for state {state_id}: {e}")
            
            self.logger.debug("Auto-save completed")
            
        finally:
            self.save_in_progress = False
    
    def save_state(self, state_id: str, data: Any, state_type: Optional[StateType] = None,
                  component: str = "default", tags: Optional[List[str]] = None,
                  metadata: Optional[Dict[str, Any]] = None, auto_save: bool = False) -> bool:
        """Save application state."""
        try:
            with self.save_lock:
                # Determine state type if not provided
                if state_type is None:
                    state_type = StateType.SYSTEM_CONFIG
                
                # Create state record
                timestamp = datetime.now()
                
                # Calculate checksum
                serialized_data = self._serialize_data(data)
                checksum = self._calculate_checksum(serialized_data)
                
                # Create or update record
                if state_id in self.state_registry:
                    record = self.state_registry[state_id]
                    record.data = data
                    record.last_modified = timestamp
                    record.version += 1
                    record.checksum = checksum
                    record.size_bytes = len(serialized_data)
                else:
                    record = StateRecord(
                        state_id=state_id,
                        state_type=state_type,
                        component=component,
                        data=data,
                        created_at=timestamp,
                        last_modified=timestamp,
                        version=1,
                        checksum=checksum,
                        size_bytes=len(serialized_data),
                        metadata=metadata or {},
                        tags=tags or []
                    )
                
                # Save to storage
                self._save_to_storage(record, serialized_data)
                
                # Update registry
                self.state_registry[state_id] = record
                self.active_states[state_id] = data
                
                # Clean up old versions
                if not auto_save:
                    self._cleanup_old_versions(state_id)
                
                self.logger.debug(f"Saved state {state_id} (version {record.version})")
                return True
                
        except Exception as e:
            self.logger.error(f"Failed to save state {state_id}: {e}")
            raise StateSaveError(
                state_type=state_type.value if state_type else "unknown",
                storage_location=str(self.storage_path),
                error=str(e)
            )
    
    def load_state(self, state_id: str) -> Optional[Any]:
        """Load application state."""
        try:
            # Check cache first
            if state_id in self.active_states:
                return self.active_states[state_id]
            
            # Load from registry
            if state_id not in self.state_registry:
                self.logger.warning(f"State {state_id} not found in registry")
                return None
            
            record = self.state_registry[state_id]
            
            # Load from storage
            data = self._load_from_storage(record)
            
            if data is not None:
                # Update cache
                self.active_states[state_id] = data
                
                # Verify integrity if enabled
                if self.config.get('integrity_checking', True):
                    self._verify_state_integrity(state_id, data)
                
                self.logger.debug(f"Loaded state {state_id} (version {record.version})")
                return data
            else:
                raise StateLoadError(
                    state_type=record.state_type.value,
                    storage_location=str(self.storage_path),
                    error="Data load returned None"
                )
                
        except Exception as e:
            self.logger.error(f"Failed to load state {state_id}: {e}")
            raise StateLoadError(
                state_type="unknown",
                storage_location=str(self.storage_path),
                error=str(e)
            )
    
    def delete_state(self, state_id: str) -> bool:
        """Delete application state."""
        try:
            if state_id not in self.state_registry:
                self.logger.warning(f"State {state_id} not found for deletion")
                return False
            
            # Remove from storage
            record = self.state_registry[state_id]
            self._delete_from_storage(record)
            
            # Remove from cache and registry
            self.active_states.pop(state_id, None)
            del self.state_registry[state_id]
            
            self.logger.info(f"Deleted state {state_id}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to delete state {state_id}: {e}")
            return False
    
    def list_states(self, state_type: Optional[StateType] = None, 
                   component: Optional[str] = None) -> List[Dict]:
        """List available states."""
        states = []
        
        for record in self.state_registry.values():
            # Apply filters
            if state_type and record.state_type != state_type:
                continue
            if component and record.component != component:
                continue
            
            states.append({
                'state_id': record.state_id,
                'state_type': record.state_type.value,
                'component': record.component,
                'created_at': record.created_at.isoformat(),
                'last_modified': record.last_modified.isoformat(),
                'version': record.version,
                'size_bytes': record.size_bytes,
                'tags': record.tags,
                'metadata': record.metadata
            })
        
        return sorted(states, key=lambda x: x['last_modified'], reverse=True)
    
    def export_state(self, state_id: str, export_path: str) -> bool:
        """Export state to external file."""
        try:
            data = self.load_state(state_id)
            if data is None:
                return False
            
            record = self.state_registry[state_id]
            
            # Export with metadata
            export_data = {
                'state_id': record.state_id,
                'state_type': record.state_type.value,
                'component': record.component,
                'created_at': record.created_at.isoformat(),
                'last_modified': record.last_modified.isoformat(),
                'version': record.version,
                'metadata': record.metadata,
                'tags': record.tags,
                'data': data
            }
            
            with open(export_path, 'w') as f:
                json.dump(export_data, f, indent=2, default=str)
            
            self.logger.info(f"Exported state {state_id} to {export_path}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to export state {state_id}: {e}")
            return False
    
    def import_state(self, import_path: str, state_id: Optional[str] = None) -> bool:
        """Import state from external file."""
        try:
            with open(import_path, 'r') as f:
                import_data = json.load(f)
            
            # Use provided state_id or generate new one
            if state_id is None:
                state_id = import_data.get('state_id', str(uuid.uuid4()))
            
            # Create record from import data
            record = StateRecord(
                state_id=state_id,
                state_type=StateType(import_data['state_type']),
                component=import_data.get('component', 'imported'),
                data=import_data['data'],
                created_at=datetime.fromisoformat(import_data['created_at']),
                last_modified=datetime.fromisoformat(import_data['last_modified']),
                version=import_data.get('version', 1),
                checksum='',
                size_bytes=0,
                metadata=import_data.get('metadata', {}),
                tags=import_data.get('tags', [])
            )
            
            # Calculate checksum
            serialized_data = self._serialize_data(record.data)
            record.checksum = self._calculate_checksum(serialized_data)
            record.size_bytes = len(serialized_data)
            
            # Save state
            return self.save_state(
                state_id, 
                record.data,
                state_type=record.state_type,
                component=record.component,
                tags=record.tags,
                metadata=record.metadata
            )
            
        except Exception as e:
            self.logger.error(f"Failed to import state from {import_path}: {e}")
            return False
    
    def check_integrity(self, state_id: Optional[str] = None) -> List[IntegrityCheck]:
        """Perform integrity check on states."""
        if state_id:
            # Check specific state
            return [self._check_single_state_integrity(state_id)]
        else:
            # Check all states
            checks = []
            for sid in list(self.state_registry.keys()):
                try:
                    check = self._check_single_state_integrity(sid)
                    checks.append(check)
                except Exception as e:
                    self.logger.error(f"Integrity check failed for {sid}: {e}")
                    # Create failed check
                    checks.append(IntegrityCheck(
                        state_id=sid,
                        check_timestamp=datetime.now(),
                        is_valid=False,
                        checksum_matches=False,
                        structure_valid=False,
                        size_reasonable=False,
                        issues=[f"Integrity check failed: {e}"],
                        recommendations=["Investigate storage corruption"]
                    ))
            return checks
    
    def _check_single_state_integrity(self, state_id: str) -> IntegrityCheck:
        """Check integrity of a single state."""
        if state_id not in self.state_registry:
            return IntegrityCheck(
                state_id=state_id,
                check_timestamp=datetime.now(),
                is_valid=False,
                checksum_matches=False,
                structure_valid=False,
                size_reasonable=False,
                issues=[f"State {state_id} not found in registry"],
                recommendations=["Recreate state from backup if available"]
            )
        
        record = self.state_registry[state_id]
        issues = []
        recommendations = []
        
        try:
            # Load data
            data = self.load_state(state_id)
            if data is None:
                issues.append("Failed to load state data")
                recommendations.append("Check storage accessibility")
            
            # Verify checksum
            serialized_data = self._serialize_data(data)
            expected_checksum = self._calculate_checksum(serialized_data)
            checksum_matches = expected_checksum == record.checksum
            
            if not checksum_matches:
                issues.append("Checksum mismatch - data may be corrupted")
                recommendations.append("Restore from backup if available")
            
            # Check structure
            structure_valid = self._validate_data_structure(data, record.state_type)
            if not structure_valid:
                issues.append("Data structure validation failed")
                recommendations.append("Verify data format compatibility")
            
            # Check size reasonableness
            size_reasonable = 0 < record.size_bytes < 100 * 1024 * 1024  # Less than 100MB
            if not size_reasonable:
                issues.append(f"State size ({record.size_bytes} bytes) is unreasonable")
                recommendations.append("Consider data compression or splitting")
            
            is_valid = checksum_matches and structure_valid and size_reasonable and data is not None
            
            return IntegrityCheck(
                state_id=state_id,
                check_timestamp=datetime.now(),
                is_valid=is_valid,
                checksum_matches=checksum_matches,
                structure_valid=structure_valid,
                size_reasonable=size_reasonable,
                issues=issues,
                recommendations=recommendations
            )
            
        except Exception as e:
            return IntegrityCheck(
                state_id=state_id,
                check_timestamp=datetime.now(),
                is_valid=False,
                checksum_matches=False,
                structure_valid=False,
                size_reasonable=False,
                issues=[f"Integrity check exception: {e}"],
                recommendations=["Investigate system error"]
            )
    
    def _serialize_data(self, data: Any) -> bytes:
        """Serialize data for storage."""
        if self.config.get('compression_enabled', True):
            import gzip
            serialized = pickle.dumps(data, protocol=pickle.HIGHEST_PROTOCOL)
            return gzip.compress(serialized)
        else:
            return pickle.dumps(data, protocol=pickle.HIGHEST_PROTOCOL)
    
    def _deserialize_data(self, serialized_data: bytes) -> Any:
        """Deserialize data from storage."""
        if self.config.get('compression_enabled', True):
            import gzip
            try:
                compressed_data = gzip.decompress(serialized_data)
                return pickle.loads(compressed_data)
            except Exception:
                # Fallback to uncompressed
                return pickle.loads(serialized_data)
        else:
            return pickle.loads(serialized_data)
    
    def _calculate_checksum(self, data: bytes) -> str:
        """Calculate checksum for data."""
        return hashlib.sha256(data).hexdigest()
    
    def _validate_data_structure(self, data: Any, state_type: StateType) -> bool:
        """Validate data structure based on state type."""
        try:
            if state_type == StateType.SYSTEM_CONFIG:
                return isinstance(data, dict)
            elif state_type == StateType.MODEL_STATE:
                return hasattr(data, 'predict') or hasattr(data, 'save')  # Model-like object
            elif state_type == StateType.AGENT_STATE:
                return isinstance(data, dict) and 'status' in data
            else:
                return data is not None
        except Exception:
            return False
    
    def _save_to_storage(self, record: StateRecord, serialized_data: bytes):
        """Save state record to storage."""
        if self.storage_backend == StorageBackend.FILE:
            self._save_to_file(record, serialized_data)
        elif self.storage_backend == StorageBackend.DATABASE:
            self._save_to_database(record, serialized_data)
    
    def _load_from_storage(self, record: StateRecord) -> Any:
        """Load state record from storage."""
        if self.storage_backend == StorageBackend.FILE:
            return self._load_from_file(record)
        elif self.storage_backend == StorageBackend.DATABASE:
            return self._load_from_database(record)
    
    def _delete_from_storage(self, record: StateRecord):
        """Delete state record from storage."""
        if self.storage_backend == StorageBackend.FILE:
            self._delete_from_file(record)
        elif self.storage_backend == StorageBackend.DATABASE:
            self._delete_from_database(record)
    
    def _save_to_file(self, record: StateRecord, serialized_data: bytes):
        """Save state to file storage."""
        state_dir = self.storage_path / record.state_type.value
        file_path = state_dir / f"{record.state_id}.state"
        
        with open(file_path, 'wb') as f:
            # Save metadata and data
            metadata = {
                'state_id': record.state_id,
                'state_type': record.state_type.value,
                'component': record.component,
                'created_at': record.created_at.isoformat(),
                'last_modified': record.last_modified.isoformat(),
                'version': record.version,
                'checksum': record.checksum,
                'size_bytes': record.size_bytes,
                'metadata': record.metadata,
                'tags': record.tags
            }
            
            # Save metadata and serialized data
            pickle.dump({
                'metadata': metadata,
                'data': serialized_data
            }, f, protocol=pickle.HIGHEST_PROTOCOL)
    
    def _load_from_file(self, record: StateRecord) -> Any:
        """Load state from file storage."""
        state_dir = self.storage_path / record.state_type.value
        file_path = state_dir / f"{record.state_id}.state"
        
        if not file_path.exists():
            raise FileNotFoundError(f"State file not found: {file_path}")
        
        with open(file_path, 'rb') as f:
            saved_data = pickle.load(f)
            return self._deserialize_data(saved_data['data'])
    
    def _delete_from_file(self, record: StateRecord):
        """Delete state from file storage."""
        state_dir = self.storage_path / record.state_type.value
        file_path = state_dir / f"{record.state_id}.state"
        
        if file_path.exists():
            file_path.unlink()
    
    def _save_to_database(self, record: StateRecord, serialized_data: bytes):
        """Save state to database storage."""
        db_path = self.storage_path / 'state_manager.db'
        
        with sqlite3.connect(str(db_path)) as conn:
            conn.execute('''
                INSERT OR REPLACE INTO state_records
                (state_id, state_type, component, data, created_at, last_modified,
                 version, checksum, size_bytes, metadata, tags)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                record.state_id,
                record.state_type.value,
                record.component,
                serialized_data,
                record.created_at.isoformat(),
                record.last_modified.isoformat(),
                record.version,
                record.checksum,
                record.size_bytes,
                json.dumps(record.metadata),
                json.dumps(record.tags)
            ))
    
    def _load_from_database(self, record: StateRecord) -> Any:
        """Load state from database storage."""
        db_path = self.storage_path / 'state_manager.db'
        
        with sqlite3.connect(str(db_path)) as conn:
            cursor = conn.execute(
                'SELECT data FROM state_records WHERE state_id = ?',
                (record.state_id,)
            )
            row = cursor.fetchone()
            
            if row is None:
                raise FileNotFoundError(f"State not found in database: {record.state_id}")
            
            return self._deserialize_data(row[0])
    
    def _delete_from_database(self, record: StateRecord):
        """Delete state from database storage."""
        db_path = self.storage_path / 'state_manager.db'
        
        with sqlite3.connect(str(db_path)) as conn:
            conn.execute('DELETE FROM state_records WHERE state_id = ?', (record.state_id,))
    
    def _load_state_registry(self):
        """Load state registry from storage."""
        # For file storage, we would scan all state files
        # For database storage, we would query the database
        
        if self.storage_backend == StorageBackend.FILE:
            for state_type_dir in self.storage_path.iterdir():
                if state_type_dir.is_dir() and state_type_dir.name in [st.value for st in StateType]:
                    for state_file in state_type_dir.glob("*.state"):
                        try:
                            with open(state_file, 'rb') as f:
                                saved_data = pickle.load(f)
                                metadata = saved_data['metadata']
                                
                                # Create record
                                record = StateRecord(
                                    state_id=metadata['state_id'],
                                    state_type=StateType(metadata['state_type']),
                                    component=metadata['component'],
                                    data=None,  # Will be loaded on demand
                                    created_at=datetime.fromisoformat(metadata['created_at']),
                                    last_modified=datetime.fromisoformat(metadata['last_modified']),
                                    version=metadata['version'],
                                    checksum=metadata['checksum'],
                                    size_bytes=metadata['size_bytes'],
                                    metadata=metadata['metadata'],
                                    tags=metadata['tags']
                                )
                                
                                self.state_registry[record.state_id] = record
                                
                        except Exception as e:
                            self.logger.warning(f"Failed to load state file {state_file}: {e}")
    
    def _cleanup_old_versions(self, state_id: str):
        """Clean up old versions of a state."""
        # This would involve maintaining version history
        # For now, we'll implement simple cleanup logic
        pass
    
    def _verify_state_integrity(self, state_id: str, data: Any):
        """Verify state integrity during load."""
        if not self.config.get('integrity_checking', True):
            return
        
        record = self.state_registry[state_id]
        
        # Quick validation
        if data is None:
            raise DataCorruptionError(
                data_source=f"state_{state_id}",
                corruption_type="null_data"
            )
    
    def get_state_info(self, state_id: str) -> Optional[Dict]:
        """Get information about a state."""
        if state_id not in self.state_registry:
            return None
        
        record = self.state_registry[state_id]
        
        return {
            'state_id': record.state_id,
            'state_type': record.state_type.value,
            'component': record.component,
            'created_at': record.created_at.isoformat(),
            'last_modified': record.last_modified.isoformat(),
            'version': record.version,
            'size_bytes': record.size_bytes,
            'checksum': record.checksum,
            'metadata': record.metadata,
            'tags': record.tags,
            'in_cache': state_id in self.active_states
        }
    
    def stop(self):
        """Stop the state manager and cleanup resources."""
        # Stop auto-save thread
        if self.auto_save_thread and self.auto_save_thread.is_alive():
            self.auto_save_thread.join(timeout=10)
        
        # Perform final save of active states
        if self.active_states:
            self.logger.info("Performing final save of active states")
            for state_id, data in self.active_states.items():
                try:
                    self.save_state(state_id, data, auto_save=True)
                except Exception as e:
                    self.logger.error(f"Final save failed for {state_id}: {e}")
        
        self.logger.info("State manager stopped")


class SystemRestartRecovery:
    """Handles system restart recovery procedures."""
    
    def __init__(self, state_manager: StateManager, config: Optional[Dict] = None):
        self.state_manager = state_manager
        self.config = config or self._default_config()
        self.logger = logging.getLogger('system_restart_recovery')
        
        self.recovery_procedures: Dict[str, Callable] = {}
        self._register_default_procedures()
    
    def _default_config(self) -> Dict:
        """Default configuration for system restart recovery."""
        return {
            'auto_recovery_enabled': True,
            'recovery_timeout': 300,  # 5 minutes
            'integrity_check_required': True,
            'state_backup_enabled': True,
            'recovery_order': [
                'system_config',
                'agent_state',
                'model_state',
                'cache_state'
            ]
        }
    
    def _register_default_procedures(self):
        """Register default recovery procedures."""
        self.register_recovery_procedure('system_config', self._recover_system_config)
        self.register_recovery_procedure('agent_state', self._recover_agent_state)
        self.register_recovery_procedure('model_state', self._recover_model_state)
        self.register_recovery_procedure('cache_state', self._recover_cache_state)
    
    def register_recovery_procedure(self, procedure_name: str, procedure_func: Callable):
        """Register a recovery procedure."""
        self.recovery_procedures[procedure_name] = procedure_func
    
    def perform_recovery(self, recovery_scope: Optional[List[str]] = None) -> Dict[str, Any]:
        """Perform system restart recovery."""
        recovery_start = datetime.now()
        recovery_results = {}
        
        try:
            self.logger.info("Starting system restart recovery")
            
            # Determine recovery scope
            if recovery_scope is None:
                recovery_scope = self.config.get('recovery_order', list(self.recovery_procedures.keys()))
            
            # Step 1: Integrity check
            if self.config.get('integrity_check_required', True):
                integrity_results = self._perform_integrity_check()
                recovery_results['integrity_check'] = integrity_results
                
                if not integrity_results['overall_valid']:
                    recovery_results['recovery_successful'] = False
                    recovery_results['error'] = "Critical integrity issues detected"
                    return recovery_results
            
            # Step 2: Restore states in order
            for procedure_name in recovery_scope:
                if procedure_name in self.recovery_procedures:
                    try:
                        self.logger.info(f"Running recovery procedure: {procedure_name}")
                        procedure_result = self.recovery_procedures[procedure_name]()
                        recovery_results[procedure_name] = {
                            'success': True,
                            'result': procedure_result,
                            'timestamp': datetime.now().isoformat()
                        }
                        self.logger.info(f"Recovery procedure {procedure_name} completed successfully")
                        
                    except Exception as e:
                        self.logger.error(f"Recovery procedure {procedure_name} failed: {e}")
                        recovery_results[procedure_name] = {
                            'success': False,
                            'error': str(e),
                            'timestamp': datetime.now().isoformat()
                        }
            
            # Step 3: Verify recovery
            recovery_success = self._verify_recovery(recovery_scope, recovery_results)
            
            recovery_results['recovery_successful'] = recovery_success
            recovery_results['recovery_duration_seconds'] = (datetime.now() - recovery_start).total_seconds()
            
            if recovery_success:
                self.logger.info(f"System restart recovery completed successfully in {recovery_results['recovery_duration_seconds']:.1f} seconds")
            else:
                self.logger.error("System restart recovery completed with errors")
            
            return recovery_results
            
        except Exception as e:
            self.logger.error(f"System restart recovery failed: {e}")
            recovery_results['recovery_successful'] = False
            recovery_results['error'] = str(e)
            return recovery_results
    
    def _perform_integrity_check(self) -> Dict[str, Any]:
        """Perform integrity check of all states."""
        integrity_checks = self.state_manager.check_integrity()
        
        valid_count = sum(1 for check in integrity_checks if check.is_valid)
        total_count = len(integrity_checks)
        
        return {
            'overall_valid': valid_count == total_count,
            'valid_states': valid_count,
            'total_states': total_count,
            'checks': integrity_checks,
            'timestamp': datetime.now().isoformat()
        }
    
    def _verify_recovery(self, recovery_scope: List[str], recovery_results: Dict[str, Any]) -> bool:
        """Verify that recovery was successful."""
        # Check that all procedures completed successfully
        for procedure_name in recovery_scope:
            if procedure_name not in recovery_results:
                return False
            
            result = recovery_results[procedure_name]
            if not result.get('success', False):
                return False
        
        return True
    
    def _recover_system_config(self) -> Dict[str, Any]:
        """Recover system configuration."""
        config_states = self.state_manager.list_states(state_type=StateType.SYSTEM_CONFIG)
        
        recovered_configs = {}
        for state_info in config_states:
            state_id = state_info['state_id']
            try:
                config_data = self.state_manager.load_state(state_id)
                if config_data:
                    recovered_configs[state_id] = config_data
                    self.logger.info(f"Recovered system config: {state_id}")
            except Exception as e:
                self.logger.warning(f"Failed to recover config {state_id}: {e}")
        
        return {
            'recovered_configs': recovered_configs,
            'count': len(recovered_configs)
        }
    
    def _recover_agent_state(self) -> Dict[str, Any]:
        """Recover agent states."""
        agent_states = self.state_manager.list_states(state_type=StateType.AGENT_STATE)
        
        recovered_agents = {}
        for state_info in agent_states:
            state_id = state_info['state_id']
            try:
                agent_data = self.state_manager.load_state(state_id)
                if agent_data:
                    recovered_agents[state_id] = agent_data
                    self.logger.info(f"Recovered agent state: {state_id}")
            except Exception as e:
                self.logger.warning(f"Failed to recover agent {state_id}: {e}")
        
        return {
            'recovered_agents': recovered_agents,
            'count': len(recovered_agents)
        }
    
    def _recover_model_state(self) -> Dict[str, Any]:
        """Recover model states."""
        model_states = self.state_manager.list_states(state_type=StateType.MODEL_STATE)
        
        recovered_models = {}
        for state_info in model_states:
            state_id = state_info['state_id']
            try:
                model_data = self.state_manager.load_state(state_id)
                if model_data:
                    recovered_models[state_id] = model_data
                    self.logger.info(f"Recovered model state: {state_id}")
            except Exception as e:
                self.logger.warning(f"Failed to recover model {state_id}: {e}")
        
        return {
            'recovered_models': recovered_models,
            'count': len(recovered_models)
        }
    
    def _recover_cache_state(self) -> Dict[str, Any]:
        """Recover cache states."""
        cache_states = self.state_manager.list_states(state_type=StateType.CACHE_STATE)
        
        recovered_cache = {}
        for state_info in cache_states:
            state_id = state_info['state_id']
            try:
                cache_data = self.state_manager.load_state(state_id)
                if cache_data:
                    recovered_cache[state_id] = cache_data
                    self.logger.info(f"Recovered cache state: {state_id}")
            except Exception as e:
                self.logger.warning(f"Failed to recover cache {state_id}: {e}")
        
        return {
            'recovered_cache': recovered_cache,
            'count': len(recovered_cache)
        }


# Factory functions
def create_state_manager(config: Optional[Dict] = None) -> StateManager:
    """Create a configured state manager."""
    return StateManager(config)


def create_system_restart_recovery(state_manager: StateManager, 
                                  config: Optional[Dict] = None) -> SystemRestartRecovery:
    """Create a configured system restart recovery."""
    return SystemRestartRecovery(state_manager, config)