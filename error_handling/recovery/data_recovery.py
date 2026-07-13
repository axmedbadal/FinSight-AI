"""
Data Validation and Recovery System
===================================

A comprehensive data quality management and recovery system for the FinSight AI platform.
This module provides sophisticated data validation, quality assessment, missing data handling,
and recovery procedures to ensure data integrity throughout the trading system.

Key Components:
- DataQualityChecker: Comprehensive data validation and quality assessment
- MissingDataHandler: Intelligent missing data detection and recovery
- BackupManager: Automated data backup and restore functionality
- DataCorruptionRecovery: Recovery procedures for corrupted data

Features:
- Multi-dimensional data quality assessment (completeness, accuracy, consistency)
- Statistical and rule-based validation
- Automated missing data handling with intelligent imputation
- Backup and restore capabilities with integrity verification
- Real-time data quality monitoring and alerting
- Recovery procedures for various data corruption scenarios

Author: FinSight AI Team
Date: 2025-11-06
Version: 2.0.0
"""

import logging
import pandas as pd
import numpy as np
from typing import Any, Callable, Dict, List, Optional, Tuple, Union
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
import json
import hashlib
import pickle
from ..exceptions import (
    DataError, DataValidationError, MissingDataError, 
    DataCorruptionError, FinSightError
)


class DataQualityLevel(Enum):
    """Data quality levels."""
    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"
    CRITICAL = "critical"


@dataclass
class DataQualityMetrics:
    """Metrics for data quality assessment."""
    completeness: float  # 0-1, percentage of non-null values
    accuracy: float  # 0-1, estimated accuracy
    consistency: float  # 0-1, internal consistency
    timeliness: float  # 0-1, how up-to-date the data is
    validity: float  # 0-1, adherence to constraints
    uniqueness: float  # 0-1, absence of duplicates
    overall_score: float  # 0-1, overall quality score
    quality_level: DataQualityLevel
    issues: List[str]
    recommendations: List[str]


@dataclass
class MissingDataInfo:
    """Information about missing data."""
    column: str
    missing_count: int
    missing_percentage: float
    data_type: str
    missing_pattern: str  # 'random', 'systematic', 'complete_case'
    last_seen: Optional[datetime] = None


@dataclass
class DataBackup:
    """Represents a data backup."""
    backup_id: str
    source_path: str
    backup_path: str
    created_at: datetime
    size_bytes: int
    checksum: str
    data_type: str
    metadata: Dict[str, Any]


class DataQualityChecker:
    """Comprehensive data quality checking and validation system.
    
    This class provides sophisticated data quality assessment capabilities including
    statistical validation, rule-based checks, and quality scoring. It can analyze
    various data types (time series, financial data, market data) and provide
    detailed quality reports with actionable recommendations.
    
    Attributes:
        config (Dict): Configuration settings for quality checks
        logger (logging.Logger): Logger for quality assessment events
        validation_rules (Dict): Registered validation rules
        quality_history (Dict): Historical quality metrics
        
    Example:
        >>> checker = DataQualityChecker(config={'completeness_threshold': 0.95})
        >>> metrics = checker.assess_quality(market_data)
        >>> print(f"Quality Score: {metrics.overall_score:.2%}")
    """
    
    def __init__(self, config: Optional[Dict] = None):
        """Initialize data quality checker.
        
        Args:
            config (Optional[Dict]): Configuration dictionary with quality thresholds
                and validation rules. Defaults to system defaults if None.
        """
        self.config = config or self._default_config()
        self.logger = logging.getLogger('data_quality_checker')
        self.validation_rules = {}
        self.quality_history = {}
        
        self._register_default_rules()
    
    def _default_config(self) -> Dict:
        """Default configuration for data quality checker."""
        return {
            'completeness_threshold': 0.95,
            'accuracy_threshold': 0.9,
            'consistency_threshold': 0.9,
            'timeliness_threshold': 0.8,
            'validity_threshold': 0.95,
            'uniqueness_threshold': 0.98,
            'overall_threshold': 0.8,
            'max_missing_percentage': 0.1,
            'backup_enabled': True,
            'backup_retention_days': 30
        }
    
    def _register_default_rules(self):
        """Register default validation rules."""
        self.register_validation_rule('completeness', self._check_completeness)
        self.register_validation_rule('accuracy', self._check_accuracy)
        self.register_validation_rule('consistency', self._check_consistency)
        self.register_validation_rule('timeliness', self._check_timeliness)
        self.register_validation_rule('validity', self._check_validity)
        self.register_validation_rule('uniqueness', self._check_uniqueness)
    
    def register_validation_rule(self, rule_name: str, rule_func: Callable):
        """Register a custom validation rule."""
        self.validation_rules[rule_name] = rule_func
    
    def assess_data_quality(self, data: Union[pd.DataFrame, pd.Series], 
                          data_source: str = "unknown") -> DataQualityMetrics:
        """Assess the quality of data."""
        self.logger.info(f"Assessing data quality for {data_source}")
        
        issues = []
        recommendations = []
        
        # Run all validation rules
        results = {}
        for rule_name, rule_func in self.validation_rules.items():
            try:
                result = rule_func(data)
                results[rule_name] = result
                if not result['passed']:
                    issues.extend(result.get('issues', []))
                    recommendations.extend(result.get('recommendations', []))
            except Exception as e:
                self.logger.error(f"Error in validation rule {rule_name}: {e}")
                issues.append(f"Validation rule {rule_name} failed: {e}")
        
        # Calculate overall metrics
        completeness = results.get('completeness', {}).get('score', 0.0)
        accuracy = results.get('accuracy', {}).get('score', 0.0)
        consistency = results.get('consistency', {}).get('score', 0.0)
        timeliness = results.get('timeliness', {}).get('score', 0.0)
        validity = results.get('validity', {}).get('score', 0.0)
        uniqueness = results.get('uniqueness', {}).get('score', 0.0)
        
        # Calculate overall score (weighted average)
        weights = {
            'completeness': 0.25,
            'accuracy': 0.20,
            'consistency': 0.15,
            'timeliness': 0.15,
            'validity': 0.15,
            'uniqueness': 0.10
        }
        
        overall_score = sum(
            results.get(rule, {}).get('score', 0.0) * weights[rule]
            for rule in weights
        )
        
        # Determine quality level
        quality_level = self._determine_quality_level(overall_score)
        
        # Store in history
        quality_metrics = DataQualityMetrics(
            completeness=completeness,
            accuracy=accuracy,
            consistency=consistency,
            timeliness=timeliness,
            validity=validity,
            uniqueness=uniqueness,
            overall_score=overall_score,
            quality_level=quality_level,
            issues=issues,
            recommendations=recommendations
        )
        
        self._store_quality_history(data_source, quality_metrics)
        
        return quality_metrics
    
    def _check_completeness(self, data: Union[pd.DataFrame, pd.Series]) -> Dict:
        """Check data completeness."""
        if isinstance(data, pd.Series):
            total_count = len(data)
            non_null_count = data.count()
        else:
            total_count = len(data)
            non_null_count = data.count().sum()
        
        completeness = non_null_count / total_count if total_count > 0 else 0
        
        passed = completeness >= self.config['completeness_threshold']
        
        issues = []
        recommendations = []
        
        if not passed:
            missing_percentage = (1 - completeness) * 100
            issues.append(f"Data completeness is {missing_percentage:.1f}% (below threshold)")
            if missing_percentage > self.config['max_missing_percentage'] * 100:
                recommendations.append("Consider imputing missing values or dropping incomplete rows")
        
        return {
            'score': completeness,
            'passed': passed,
            'issues': issues,
            'recommendations': recommendations
        }
    
    def _check_accuracy(self, data: Union[pd.DataFrame, pd.Series]) -> Dict:
        """Check data accuracy using type validation and range checks."""
        # This is a simplified accuracy check
        # In practice, accuracy checking would involve:
        # 1. Range validation (e.g., stock prices should be positive)
        # 2. Format validation (e.g., dates should be valid)
        # 3. Business rule validation
        
        issues = []
        recommendations = []
        accuracy_score = 0.9  # Default accuracy score
        
        if isinstance(data, pd.DataFrame):
            # Check for obvious data type issues
            for col in data.columns:
                if data[col].dtype == 'object':
                    # Check if numeric data is stored as strings
                    numeric_strings = data[col].astype(str).str.match(r'^-?\d+\.?\d*$', na=False)
                    if numeric_strings.any():
                        issues.append(f"Column {col} contains numeric data as strings")
                        recommendations.append(f"Convert {col} to numeric type")
            
            # Check for reasonable ranges in numeric columns
            for col in data.select_dtypes(include=[np.number]).columns:
                if data[col].min() < 0 and col.lower() in ['price', 'volume', 'amount']:
                    issues.append(f"Column {col} contains negative values where unexpected")
                    recommendations.append(f"Validate data source for {col}")
        
        return {
            'score': accuracy_score,
            'passed': accuracy_score >= self.config['accuracy_threshold'],
            'issues': issues,
            'recommendations': recommendations
        }
    
    def _check_consistency(self, data: Union[pd.DataFrame, pd.Series]) -> Dict:
        """Check data consistency."""
        issues = []
        recommendations = []
        consistency_score = 0.85
        
        if isinstance(data, pd.DataFrame):
            # Check for duplicate rows
            duplicate_count = data.duplicated().sum()
            if duplicate_count > 0:
                duplicate_percentage = (duplicate_count / len(data)) * 100
                issues.append(f"Found {duplicate_count} duplicate rows ({duplicate_percentage:.1f}%)")
                recommendations.append("Remove duplicate rows to improve consistency")
            
            for col in data.columns:
                if col.lower().endswith('_id'):
                    non_null_count = data[col].count()
                    if non_null_count > 0:
                        unique_ratio = data[col].nunique() / max(non_null_count, 1)
                        if unique_ratio < 0.5:
                            issues.append(f"Column {col} has many duplicate IDs (unique ratio: {unique_ratio:.2f})")
                            recommendations.append(f"Investigate ID collisions in {col}")
                elif col.lower().endswith('_date') or col.lower().endswith('_timestamp'):
                    non_null_count = data[col].count()
                    if non_null_count > 0 and data[col].dtype == 'object':
                        try:
                            pd.to_datetime(data[col], infer_datetime_format=True)
                        except (ValueError, TypeError):
                            issues.append(f"Column {col} contains invalid date formats")
                            recommendations.append(f"Standardize date format in {col}")
                elif col.lower() in ['close', 'price', 'open', 'high', 'low']:
                    zeros = (data[col] == 0).sum()
                    if zeros > 0 and zeros / max(len(data), 1) > 0.1:
                        issues.append(f"Column {col} has {zeros} zero values")
                        recommendations.append(f"Check data source for {col} — excessive zeros detected")
        
        return {
            'score': consistency_score,
            'passed': consistency_score >= self.config['consistency_threshold'],
            'issues': issues,
            'recommendations': recommendations
        }
    
    def _check_timeliness(self, data: Union[pd.DataFrame, pd.Series]) -> Dict:
        """Check data timeliness."""
        issues = []
        recommendations = []
        
        # Calculate timeliness based on data age
        timeliness_score = 0.8  # Default
        
        # For DataFrame with datetime columns
        if isinstance(data, pd.DataFrame):
            datetime_columns = data.select_dtypes(include=['datetime64']).columns
            if len(datetime_columns) > 0:
                # Find the most recent date
                latest_date = None
                for col in datetime_columns:
                    col_max = data[col].max()
                    if pd.notna(col_max) and (latest_date is None or col_max > latest_date):
                        latest_date = col_max
                
                if latest_date:
                    age_days = (datetime.now() - latest_date).days
                    if age_days > 7:
                        issues.append(f"Data is {age_days} days old")
                        recommendations.append("Consider updating data sources")
                        timeliness_score = max(0.3, 1.0 - (age_days / 30))  # Score decreases with age
        
        return {
            'score': timeliness_score,
            'passed': timeliness_score >= self.config['timeliness_threshold'],
            'issues': issues,
            'recommendations': recommendations
        }
    
    def _check_validity(self, data: Union[pd.DataFrame, pd.Series]) -> Dict:
        """Check data validity against constraints."""
        issues = []
        recommendations = []
        validity_score = 0.9
        
        if isinstance(data, pd.DataFrame):
            # Check for invalid data formats
            for col in data.columns:
                if col.lower() in ['email', 'email_address']:
                    # Check email format
                    email_pattern = data[col].astype(str).str.match(
                        r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', na=False
                    )
                    invalid_emails = (~email_pattern).sum()
                    if invalid_emails > 0:
                        issues.append(f"Found {invalid_emails} invalid email addresses in {col}")
                        recommendations.append(f"Validate and correct email addresses in {col}")
                
                elif col.lower() in ['date', 'timestamp']:
                    # Check date validity
                    try:
                        pd.to_datetime(data[col], errors='raise')
                    except Exception:
                        invalid_dates = data[col].notna().sum() - pd.to_datetime(data[col], errors='coerce').notna().sum()
                        if invalid_dates > 0:
                            issues.append(f"Found {invalid_dates} invalid dates in {col}")
                            recommendations.append(f"Fix invalid date formats in {col}")
        
        return {
            'score': validity_score,
            'passed': validity_score >= self.config['validity_threshold'],
            'issues': issues,
            'recommendations': recommendations
        }
    
    def _check_uniqueness(self, data: Union[pd.DataFrame, pd.Series]) -> Dict:
        """Check data uniqueness."""
        issues = []
        recommendations = []
        
        if isinstance(data, pd.DataFrame):
            # Check overall row uniqueness
            total_rows = len(data)
            unique_rows = data.drop_duplicates().shape[0]
            uniqueness = unique_rows / total_rows if total_rows > 0 else 1
            
            if uniqueness < self.config['uniqueness_threshold']:
                duplicate_count = total_rows - unique_rows
                issues.append(f"Found {duplicate_count} duplicate rows ({((1-uniqueness)*100):.1f}%)")
                recommendations.append("Remove duplicate rows")
            
            # Check for unique columns that should have unique values
            for col in data.columns:
                if col.lower().endswith('_id') or col.lower().endswith('_key'):
                    unique_values = data[col].nunique()
                    null_values = data[col].isnull().sum()
                    if unique_values != (total_rows - null_values):
                        issues.append(f"Column {col} has duplicate values where uniqueness expected")
                        recommendations.append(f"Fix duplicate values in {col}")
        
        elif isinstance(data, pd.Series):
            total_count = len(data)
            unique_count = data.nunique()
            uniqueness = unique_count / total_count if total_count > 0 else 1
        
        return {
            'score': uniqueness,
            'passed': uniqueness >= self.config['uniqueness_threshold'],
            'issues': issues,
            'recommendations': recommendations
        }
    
    def _determine_quality_level(self, overall_score: float) -> DataQualityLevel:
        """Determine quality level based on overall score."""
        if overall_score >= 0.9:
            return DataQualityLevel.EXCELLENT
        elif overall_score >= 0.8:
            return DataQualityLevel.GOOD
        elif overall_score >= 0.7:
            return DataQualityLevel.FAIR
        elif overall_score >= 0.5:
            return DataQualityLevel.POOR
        else:
            return DataQualityLevel.CRITICAL
    
    def _store_quality_history(self, data_source: str, metrics: DataQualityMetrics):
        """Store quality metrics in history."""
        if data_source not in self.quality_history:
            self.quality_history[data_source] = []
        
        self.quality_history[data_source].append({
            'timestamp': datetime.now().isoformat(),
            'metrics': metrics
        })
        
        # Limit history size
        if len(self.quality_history[data_source]) > 100:
            self.quality_history[data_source] = self.quality_history[data_source][-100:]


class MissingDataHandler:
    """Handles missing data detection and recovery."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or self._default_config()
        self.logger = logging.getLogger('missing_data_handler')
        self.missing_data_patterns = {}
        self.imputation_strategies = {}
        
        self._register_default_strategies()
    
    def _default_config(self) -> Dict:
        """Default configuration for missing data handler."""
        return {
            'missing_threshold': 0.05,  # 5% missing data threshold
            'imputation_enabled': True,
            'drop_missing_threshold': 0.5,  # Drop rows/columns with >50% missing
            'validation_required': True,
            'backup_missing_data': True
        }
    
    def _register_default_strategies(self):
        """Register default imputation strategies."""
        self.register_imputation_strategy('mean', self._impute_mean)
        self.register_imputation_strategy('median', self._impute_median)
        self.register_imputation_strategy('mode', self._impute_mode)
        self.register_imputation_strategy('forward_fill', self._impute_forward_fill)
        self.register_imputation_strategy('backward_fill', self._impute_backward_fill)
        self.register_imputation_strategy('interpolate', self._impute_interpolate)
    
    def register_imputation_strategy(self, strategy_name: str, strategy_func: Callable):
        """Register a custom imputation strategy."""
        self.imputation_strategies[strategy_name] = strategy_func
    
    def analyze_missing_data(self, data: Union[pd.DataFrame, pd.Series]) -> List[MissingDataInfo]:
        """Analyze missing data patterns."""
        self.logger.info("Analyzing missing data patterns")
        
        missing_info = []
        
        if isinstance(data, pd.DataFrame):
            for column in data.columns:
                missing_count = data[column].isnull().sum()
                missing_percentage = missing_count / len(data)
                
                if missing_count > 0:
                    pattern = self._analyze_missing_pattern(data[column])
                    
                    missing_info.append(MissingDataInfo(
                        column=column,
                        missing_count=missing_count,
                        missing_percentage=missing_percentage,
                        data_type=str(data[column].dtype),
                        missing_pattern=pattern,
                        last_seen=self._estimate_last_seen(data[column])
                    ))
        
        elif isinstance(data, pd.Series):
            missing_count = data.isnull().sum()
            missing_percentage = missing_count / len(data)
            
            if missing_count > 0:
                pattern = self._analyze_missing_pattern(data)
                
                missing_info.append(MissingDataInfo(
                    column=data.name or "series",
                    missing_count=missing_count,
                    missing_percentage=missing_percentage,
                    data_type=str(data.dtype),
                    missing_pattern=pattern,
                    last_seen=self._estimate_last_seen(data)
                ))
        
        return missing_info
    
    def _analyze_missing_pattern(self, series: pd.Series) -> str:
        """Analyze the pattern of missing data."""
        if len(series) == 0:
            return "unknown"
        
        missing_mask = series.isnull()
        
        # Check if missing data is concentrated in specific areas
        missing_positions = series.index[missing_mask]
        
        if len(missing_positions) == 0:
            return "none"
        
        # Simple pattern detection (can be enhanced)
        missing_positions = sorted(missing_positions)
        
        # Check for contiguous blocks
        contiguous_blocks = []
        current_block = [missing_positions[0]]
        
        for i in range(1, len(missing_positions)):
            if missing_positions[i] - missing_positions[i-1] <= 1:
                current_block.append(missing_positions[i])
            else:
                contiguous_blocks.append(current_block)
                current_block = [missing_positions[i]]
        
        contiguous_blocks.append(current_block)
        
        # Determine pattern
        if len(contiguous_blocks) == 1 and len(contiguous_blocks[0]) > len(series) * 0.5:
            return "complete_case"  # Most data is missing
        
        # Check for systematic patterns (e.g., every 10th value)
        if len(contiguous_blocks) > 1:
            gaps = [contiguous_blocks[i+1][0] - contiguous_blocks[i][-1] 
                   for i in range(len(contiguous_blocks)-1)]
            if len(set(gaps)) == 1:  # Regular gaps
                return "systematic"
        
        return "random"
    
    def _estimate_last_seen(self, series: pd.Series) -> Optional[datetime]:
        """Estimate when data was last available (for time series)."""
        if not isinstance(series.index, pd.DatetimeIndex):
            return None
        
        non_null_values = series.dropna()
        if len(non_null_values) == 0:
            return None
        
        return non_null_values.index.max()
    
    def handle_missing_data(self, data: Union[pd.DataFrame, pd.Series], 
                          strategy: str = 'auto',
                          column_strategies: Optional[Dict[str, str]] = None) -> Union[pd.DataFrame, pd.Series]:
        """Handle missing data using specified strategies."""
        self.logger.info(f"Handling missing data with strategy: {strategy}")
        
        if column_strategies is None:
            column_strategies = {}
        
        if isinstance(data, pd.DataFrame):
            result_data = data.copy()
            
            for column in data.columns:
                column_strategy = column_strategies.get(column, strategy)
                
                if data[column].isnull().any():
                    result_data[column] = self._apply_imputation_strategy(
                        data[column], column_strategy
                    )
            
            return result_data
        
        else:
            if data.isnull().any():
                return self._apply_imputation_strategy(data, strategy)
            return data
    
    def _apply_imputation_strategy(self, series: pd.Series, strategy: str) -> pd.Series:
        """Apply an imputation strategy to a series."""
        if strategy == 'auto':
            # Auto-select strategy based on data type and pattern
            strategy = self._select_auto_strategy(series)
        
        if strategy not in self.imputation_strategies:
            self.logger.warning(f"Unknown imputation strategy: {strategy}, using mean")
            strategy = 'mean'
        
        return self.imputation_strategies[strategy](series)
    
    def _select_auto_strategy(self, series: pd.Series) -> str:
        """Automatically select best imputation strategy."""
        if series.dtype in ['object', 'string']:
            return 'mode'
        elif isinstance(series.index, pd.DatetimeIndex):
            # For time series, use forward fill
            return 'forward_fill'
        elif series.dtype in ['float64', 'int64']:
            # For numeric data, use median for skewed data, mean for normal
            if series.skew() > 1:
                return 'median'
            else:
                return 'mean'
        else:
            return 'forward_fill'
    
    def _impute_mean(self, series: pd.Series) -> pd.Series:
        """Impute missing values with mean."""
        return series.fillna(series.mean())
    
    def _impute_median(self, series: pd.Series) -> pd.Series:
        """Impute missing values with median."""
        return series.fillna(series.median())
    
    def _impute_mode(self, series: pd.Series) -> pd.Series:
        """Impute missing values with mode."""
        mode_value = series.mode().iloc[0] if len(series.mode()) > 0 else None
        return series.fillna(mode_value)
    
    def _impute_forward_fill(self, series: pd.Series) -> pd.Series:
        """Impute missing values with forward fill."""
        return series.fillna(method='ffill')
    
    def _impute_backward_fill(self, series: pd.Series) -> pd.Series:
        """Impute missing values with backward fill."""
        return series.fillna(method='bfill')
    
    def _impute_interpolate(self, series: pd.Series) -> pd.Series:
        """Impute missing values with interpolation."""
        return series.interpolate()


class DataBackupManager:
    """Manages data backups and recovery."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or self._default_config()
        self.logger = logging.getLogger('data_backup_manager')
        self.backup_location = Path(self.config.get('backup_location', './data_backups'))
        self.backup_location.mkdir(exist_ok=True)
        self.backup_registry: Dict[str, DataBackup] = {}
        self.retention_days = self.config.get('retention_days', 30)
        
        # Load existing backup registry
        self._load_backup_registry()
    
    def _default_config(self) -> Dict:
        """Default configuration for backup manager."""
        return {
            'backup_location': './data_backups',
            'retention_days': 30,
            'compression_enabled': True,
            'checksum_validation': True,
            'max_backups_per_dataset': 10
        }
    
    def create_backup(self, data: Any, source_path: str, data_type: str = "unknown") -> DataBackup:
        """Create a backup of data."""
        backup_id = self._generate_backup_id(source_path)
        timestamp = datetime.now()
        
        # Create backup filename
        backup_filename = f"{backup_id}_{timestamp.strftime('%Y%m%d_%H%M%S')}.backup"
        backup_path = self.backup_location / backup_filename
        
        # Prepare metadata
        metadata = {
            'source_path': source_path,
            'backup_type': type(data).__name__,
            'size_estimate': self._estimate_data_size(data),
            'timestamp': timestamp.isoformat()
        }
        
        # Save backup
        self._save_backup(data, backup_path, metadata)
        
        # Create backup record
        backup = DataBackup(
            backup_id=backup_id,
            source_path=source_path,
            backup_path=str(backup_path),
            created_at=timestamp,
            size_bytes=backup_path.stat().st_size,
            checksum=self._calculate_checksum(backup_path),
            data_type=data_type,
            metadata=metadata
        )
        
        # Register backup
        self.backup_registry[backup_id] = backup
        self._save_backup_registry()
        
        # Cleanup old backups
        self._cleanup_old_backups(backup_id)
        
        self.logger.info(f"Created backup {backup_id} for {source_path}")
        return backup
    
    def restore_backup(self, backup_id: str) -> Optional[Any]:
        """Restore data from backup."""
        if backup_id not in self.backup_registry:
            self.logger.error(f"Backup {backup_id} not found in registry")
            return None
        
        backup = self.backup_registry[backup_id]
        backup_path = Path(backup.backup_path)
        
        if not backup_path.exists():
            self.logger.error(f"Backup file {backup_path} does not exist")
            return None
        
        # Validate checksum if enabled
        if self.config.get('checksum_validation', True):
            current_checksum = self._calculate_checksum(backup_path)
            if current_checksum != backup.checksum:
                self.logger.error(f"Checksum mismatch for backup {backup_id}")
                return None
        
        # Restore data
        try:
            data = self._load_backup(backup_path)
            self.logger.info(f"Successfully restored backup {backup_id}")
            return data
        except Exception as e:
            self.logger.error(f"Failed to restore backup {backup_id}: {e}")
            return None
    
    def _generate_backup_id(self, source_path: str) -> str:
        """Generate unique backup ID."""
        # Create hash from source path and timestamp
        content = f"{source_path}_{datetime.now().timestamp()}"
        return hashlib.md5(content.encode()).hexdigest()[:12]
    
    def _estimate_data_size(self, data: Any) -> int:
        """Estimate size of data object."""
        if hasattr(data, 'memory_usage'):
            return int(data.memory_usage(deep=True).sum())
        elif hasattr(data, '__sizeof__'):
            return data.__sizeof__()
        else:
            return 0
    
    def _save_backup(self, data: Any, backup_path: Path, metadata: Dict):
        """Save data to backup file."""
        with open(backup_path, 'wb') as f:
            # Save metadata and data together
            backup_data = {
                'metadata': metadata,
                'data': data
            }
            pickle.dump(backup_data, f, protocol=pickle.HIGHEST_PROTOCOL)
    
    def _load_backup(self, backup_path: Path) -> Any:
        """Load data from backup file."""
        with open(backup_path, 'rb') as f:
            backup_data = pickle.load(f)
            return backup_data['data']
    
    def _calculate_checksum(self, file_path: Path) -> str:
        """Calculate checksum of backup file."""
        import hashlib
        
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()
    
    def _load_backup_registry(self):
        """Load backup registry from disk."""
        registry_path = self.backup_location / "backup_registry.json"
        if registry_path.exists():
            try:
                with open(registry_path, 'r') as f:
                    registry_data = json.load(f)
                
                for backup_id, backup_data in registry_data.items():
                    # Convert string dates back to datetime objects
                    backup_data['created_at'] = datetime.fromisoformat(backup_data['created_at'])
                    self.backup_registry[backup_id] = DataBackup(**backup_data)
                    
            except Exception as e:
                self.logger.error(f"Failed to load backup registry: {e}")
    
    def _save_backup_registry(self):
        """Save backup registry to disk."""
        registry_path = self.backup_location / "backup_registry.json"
        
        # Convert datetime objects to strings for JSON serialization
        registry_data = {}
        for backup_id, backup in self.backup_registry.items():
            backup_dict = backup.__dict__.copy()
            backup_dict['created_at'] = backup.created_at.isoformat()
            registry_data[backup_id] = backup_dict
        
        try:
            with open(registry_path, 'w') as f:
                json.dump(registry_data, f, indent=2)
        except Exception as e:
            self.logger.error(f"Failed to save backup registry: {e}")
    
    def _cleanup_old_backups(self, backup_id_prefix: str):
        """Cleanup old backups for the same data source."""
        # Get all backups for the same source
        source_prefix = backup_id_prefix[:6]  # Use first 6 chars as prefix
        
        matching_backups = [
            (bid, backup) for bid, backup in self.backup_registry.items()
            if bid.startswith(source_prefix)
        ]
        
        # Sort by creation date (newest first)
        matching_backups.sort(key=lambda x: x[1].created_at, reverse=True)
        
        # Keep only the most recent backups
        max_backups = self.config.get('max_backups_per_dataset', 10)
        if len(matching_backups) > max_backups:
            backups_to_remove = matching_backups[max_backups:]
            
            for backup_id, backup in backups_to_remove:
                # Remove file
                try:
                    Path(backup.backup_path).unlink(missing_ok=True)
                except Exception as e:
                    self.logger.warning(f"Failed to remove backup file {backup.backup_path}: {e}")
                
                # Remove from registry
                del self.backup_registry[backup_id]
            
            self._save_backup_registry()
            self.logger.info(f"Cleaned up {len(backups_to_remove)} old backups")


class DataRecoverySystem:
    """Comprehensive data recovery system."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.quality_checker = DataQualityChecker(config.get('quality_checker'))
        self.missing_data_handler = MissingDataHandler(config.get('missing_data_handler'))
        self.backup_manager = DataBackupManager(config.get('backup_manager'))
        self.logger = logging.getLogger('data_recovery_system')
        
        self.recovery_log = []
    
    def validate_and_recover_data(self, data: Any, source_path: str, 
                                data_type: str = "unknown") -> Tuple[Any, DataQualityMetrics]:
        """Complete validation and recovery pipeline."""
        workflow_start = datetime.now()
        
        try:
            self.logger.info(f"Starting data validation and recovery for {source_path}")
            
            # Step 1: Create backup before any modifications
            if self.config.get('backup_enabled', True):
                backup = self.backup_manager.create_backup(data, source_path, data_type)
                self.logger.info(f"Created backup {backup.backup_id}")
            
            # Step 2: Assess data quality
            if hasattr(data, 'shape'):  # pandas object
                quality_metrics = self.quality_checker.assess_data_quality(data, source_path)
            else:
                # For non-pandas data, create basic metrics
                quality_metrics = self._create_basic_quality_metrics(data)
            
            # Step 3: Handle missing data
            if self.config.get('missing_data_handling', True):
                if hasattr(data, 'isnull'):  # pandas object
                    missing_info = self.missing_data_handler.analyze_missing_data(data)
                    
                    if missing_info and any(info.missing_percentage > 0.01 for info in missing_info):
                        data = self.missing_data_handler.handle_missing_data(data)
                        self.logger.info("Applied missing data handling")
            
            # Step 4: Final quality check
            if hasattr(data, 'shape'):
                final_metrics = self.quality_checker.assess_data_quality(data, f"{source_path}_final")
            else:
                final_metrics = self._create_basic_quality_metrics(data)
            
            # Log recovery attempt
            self._log_recovery_attempt(workflow_start, source_path, quality_metrics, final_metrics)
            
            return data, final_metrics
            
        except Exception as e:
            self.logger.error(f"Data recovery failed: {e}")
            raise DataCorruptionError(
                data_source=source_path,
                corruption_type=str(e),
                context={'recovery_failed': True}
            )
    
    def _create_basic_quality_metrics(self, data: Any) -> DataQualityMetrics:
        """Create basic quality metrics for non-pandas data."""
        return DataQualityMetrics(
            completeness=1.0,
            accuracy=1.0,
            consistency=1.0,
            timeliness=1.0,
            validity=1.0,
            uniqueness=1.0,
            overall_score=1.0,
            quality_level=DataQualityLevel.GOOD,
            issues=[],
            recommendations=[]
        )
    
    def _log_recovery_attempt(self, start_time: datetime, source_path: str,
                             initial_metrics: DataQualityMetrics, final_metrics: DataQualityMetrics):
        """Log data recovery attempt."""
        self.recovery_log.append({
            'timestamp': start_time.isoformat(),
            'source_path': source_path,
            'initial_quality': initial_metrics.overall_score,
            'final_quality': final_metrics.overall_score,
            'improvement': final_metrics.overall_score - initial_metrics.overall_score,
            'duration_seconds': (datetime.now() - start_time).total_seconds(),
            'initial_issues': len(initial_metrics.issues),
            'final_issues': len(final_metrics.issues)
        })
    
    def get_data_source_status(self, source_path: str) -> Optional[Dict]:
        """Get status of data source including quality history."""
        # Get quality history
        quality_history = self.quality_checker.quality_history.get(source_path, [])
        
        # Get backup status
        backup_info = []
        for backup in self.backup_manager.backup_registry.values():
            if backup.source_path == source_path:
                backup_info.append({
                    'backup_id': backup.backup_id,
                    'created_at': backup.created_at.isoformat(),
                    'size_bytes': backup.size_bytes,
                    'data_type': backup.data_type
                })
        
        return {
            'source_path': source_path,
            'quality_history': quality_history,
            'backup_count': len(backup_info),
            'latest_backups': backup_info[-5:]  # Last 5 backups
        }


# Factory functions
def create_data_recovery_system(config: Optional[Dict] = None) -> DataRecoverySystem:
    """Create a configured data recovery system."""
    return DataRecoverySystem(config)