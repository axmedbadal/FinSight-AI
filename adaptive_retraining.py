"""
Adaptive Model Retraining System
==============================

A comprehensive system for continuous model improvement and adaptive retraining.

Features:
- Model performance monitoring and drift detection
- Automated retraining triggers and pipeline
- Data management and versioning
- Deployment management with A/B testing
- Resource optimization and monitoring
- Ensemble model management
- Real-time alerting and notifications

Author: Claude
Date: 2025-11-06
"""

import json
import logging
import os
import threading
import time
import warnings

try:
    import schedule
    SCHEDULE_AVAILABLE = True
except ImportError:
    SCHEDULE_AVAILABLE = False
import hashlib
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import psutil
from sklearn.base import BaseEstimator
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GridSearchCV, cross_val_score, train_test_split

from db_layer import get_sync_connection as _db_get_sync_connection
from db_layer import pg_compatible_ddl as _pg_ddl

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')

@dataclass
class ModelMetrics:
    """Container for model performance metrics"""
    accuracy: float
    precision: float
    recall: float
    f1_score: float
    auc_roc: float
    timestamp: datetime
    data_size: int
    feature_count: int
    training_time: float
    model_type: str
    version: str

@dataclass
class DriftMetrics:
    """Container for data/model drift metrics"""
    feature_drift: dict[str, float]
    prediction_drift: float
    concept_drift: float
    timestamp: datetime
    threshold_exceeded: bool

@dataclass
class RetrainingConfig:
    """Configuration for retraining parameters"""
    performance_threshold: float = 0.85
    drift_threshold: float = 0.1
    min_data_points: int = 1000
    retraining_frequency_hours: int = 24
    max_retraining_time_hours: int = 6
    rollback_on_failure: bool = True
    enable_ab_testing: bool = True
    ab_test_size: float = 0.2
    memory_limit_gb: float = 8.0
    cpu_threshold: float = 0.8
    gpu_threshold: float = 0.8

class PerformanceMonitor:
    """Monitor model performance and detect degradation"""
    
    def __init__(self, window_size: int = 100):
        self.window_size = window_size
        self.prediction_history = deque(maxlen=window_size)
        self.performance_history = deque(maxlen=window_size)
        self.baseline_metrics = None
        self.degradation_threshold = 0.05
        
    def update_baseline(self, metrics: ModelMetrics):
        """Update baseline performance metrics"""
        if self.baseline_metrics is None:
            self.baseline_metrics = metrics
            logging.info("Baseline metrics established")
        else:
            # Update baseline with rolling average
            self.baseline_metrics = self._calculate_rolling_baseline(metrics)
    
    def add_prediction(self, true_label: Any, predicted_label: Any, 
                      prediction_confidence: float):
        """Add new prediction for performance tracking"""
        self.prediction_history.append({
            'true_label': true_label,
            'predicted_label': predicted_label,
            'confidence': prediction_confidence,
            'timestamp': datetime.now()
        })
    
    def calculate_current_metrics(self) -> ModelMetrics:
        """Calculate current model performance metrics"""
        if len(self.prediction_history) < 10:
            logging.warning("Insufficient prediction history for metrics calculation")
            return None
            
        predictions = list(self.prediction_history)
        true_labels = [p['true_label'] for p in predictions]
        pred_labels = [p['predicted_label'] for p in predictions]
        
        # Calculate metrics
        accuracy = accuracy_score(true_labels, pred_labels)
        precision = precision_score(true_labels, pred_labels, average='weighted', zero_division=0)
        recall = recall_score(true_labels, pred_labels, average='weighted', zero_division=0)
        f1 = f1_score(true_labels, pred_labels, average='weighted', zero_division=0)
        
        # AUC-ROC calculation (assuming binary or multi-class with probabilities)
        try:
            confidences = [p['confidence'] for p in predictions]
            auc_roc = roc_auc_score(true_labels, confidences)
        except Exception:
            auc_roc = 0.5
            
        return ModelMetrics(
            accuracy=accuracy,
            precision=precision,
            recall=recall,
            f1_score=f1,
            auc_roc=auc_roc,
            timestamp=datetime.now(),
            data_size=len(predictions),
            feature_count=0,  # Would be populated from actual model
            training_time=0.0,
            model_type="current",
            version="current"
        )
    
    def detect_performance_degradation(self, current_metrics: ModelMetrics) -> bool:
        """Detect if performance has degraded significantly"""
        if self.baseline_metrics is None:
            return False
            
        accuracy_drop = self.baseline_metrics.accuracy - current_metrics.accuracy
        f1_drop = self.baseline_metrics.f1_score - current_metrics.f1_score
        
        return (accuracy_drop > self.degradation_threshold or 
                f1_drop > self.degradation_threshold)
    
    def _calculate_rolling_baseline(self, new_metrics: ModelMetrics) -> ModelMetrics:
        """Calculate rolling baseline from historical metrics"""
        self.performance_history.append(new_metrics)
        
        if len(self.performance_history) < 10:
            return self.baseline_metrics
            
        # Calculate rolling averages
        accuracies = [m.accuracy for m in list(self.performance_history)[-10:]]
        precisions = [m.precision for m in list(self.performance_history)[-10:]]
        recalls = [m.recall for m in list(self.performance_history)[-10:]]
        f1_scores = [m.f1_score for m in list(self.performance_history)[-10:]]
        
        return ModelMetrics(
            accuracy=np.mean(accuracies),
            precision=np.mean(precisions),
            recall=np.mean(recalls),
            f1_score=np.mean(f1_scores),
            auc_roc=np.mean([m.auc_roc for m in list(self.performance_history)[-10:]]),
            timestamp=datetime.now(),
            data_size=new_metrics.data_size,
            feature_count=new_metrics.feature_count,
            training_time=new_metrics.training_time,
            model_type=new_metrics.model_type,
            version=new_metrics.version
        )

class DriftDetector:
    """Detect data and model drift"""
    
    def __init__(self, reference_data: pd.DataFrame | None = None):
        self.reference_data = reference_data
        self.reference_stats = None
        self.feature_drift_threshold = 0.1
        
        if reference_data is not None:
            self._calculate_reference_statistics()
    
    def _calculate_reference_statistics(self):
        """Calculate reference statistics for drift detection"""
        if self.reference_data is None:
            return
            
        self.reference_stats = {
            column: {
                'mean': self.reference_data[column].mean(),
                'std': self.reference_data[column].std(),
                'median': self.reference_data[column].median(),
                'q25': self.reference_data[column].quantile(0.25),
                'q75': self.reference_data[column].quantile(0.75)
            }
            for column in self.reference_data.select_dtypes(include=[np.number]).columns
        }
    
    def detect_feature_drift(self, current_data: pd.DataFrame) -> dict[str, float]:
        """Detect drift in feature distributions"""
        drift_scores = {}
        
        if self.reference_stats is None:
            logging.warning("No reference data available for drift detection")
            return drift_scores
            
        for column in current_data.select_dtypes(include=[np.number]).columns:
            if column not in self.reference_stats:
                continue
                
            ref_stats = self.reference_stats[column]
            current_stats = {
                'mean': current_data[column].mean(),
                'std': current_data[column].std(),
                'median': current_data[column].median()
            }
            
            # Calculate drift score using statistical distance
            mean_drift = abs(current_stats['mean'] - ref_stats['mean']) / (ref_stats['std'] + 1e-8)
            std_drift = abs(current_stats['std'] - ref_stats['std']) / (ref_stats['std'] + 1e-8)
            
            # Combined drift score
            drift_scores[column] = (mean_drift + std_drift) / 2
            
        return drift_scores
    
    def detect_prediction_drift(self, current_predictions: list[Any], 
                               reference_predictions: list[Any]) -> float:
        """Detect drift in prediction distributions"""
        if len(current_predictions) == 0 or len(reference_predictions) == 0:
            return 0.0
            
        # Convert to probability distributions
        current_dist = pd.Series(current_predictions).value_counts(normalize=True)
        ref_dist = pd.Series(reference_predictions).value_counts(normalize=True)
        
        # Calculate KL divergence or JS divergence
        all_classes = set(current_dist.index) | set(ref_dist.index)
        current_probs = [current_dist.get(cls, 0) for cls in all_classes]
        ref_probs = [ref_dist.get(cls, 0) for cls in all_classes]
        
        # Jensen-Shannon divergence
        return self._js_divergence(current_probs, ref_probs)
    
    def detect_concept_drift(self, X: pd.DataFrame, y: pd.Series) -> float:
        """Detect concept drift using window-based analysis"""
        if len(X) < 100:
            return 0.0
            
        # Split data into windows
        window_size = max(50, len(X) // 10)
        windows = [X.iloc[i:i+window_size] for i in range(0, len(X)-window_size, window_size//2)]
        
        if len(windows) < 2:
            return 0.0
            
        drift_scores = []
        
        # Calculate distribution differences between consecutive windows
        for i in range(len(windows)-1):
            window1_data = windows[i]
            window2_data = windows[i+1]
            
            # Calculate feature statistics for both windows
            stats1 = window1_data.describe()
            stats2 = window2_data.describe()
            
            # Calculate drift between windows
            drift = 0
            for col in stats1.columns:
                if col in stats2.columns:
                    mean_diff = abs(stats1.loc['mean', col] - stats2.loc['mean', col])
                    std_diff = abs(stats1.loc['std', col] - stats2.loc['std', col])
                    drift += (mean_diff + std_diff)
            
            drift_scores.append(drift / len(stats1.columns))
        
        return np.mean(drift_scores) if drift_scores else 0.0
    
    def _js_divergence(self, p: list[float], q: list[float]) -> float:
        """Calculate Jensen-Shannon divergence between two probability distributions"""
        p = np.array(p)
        q = np.array(q)
        
        # Normalize
        p = p / (np.sum(p) + 1e-8)
        q = q / (np.sum(q) + 1e-8)
        
        # Calculate M = (P + Q) / 2
        m = (p + q) / 2
        
        # Calculate JS divergence
        js = 0
        js += 0.5 * self._kl_divergence(p, m)
        js += 0.5 * self._kl_divergence(q, m)
        
        return js
    
    def _kl_divergence(self, p: np.ndarray, q: np.ndarray) -> float:
        """Calculate KL divergence"""
        p = p / (np.sum(p) + 1e-8)
        q = q / (np.sum(q) + 1e-8)
        
        # Add small epsilon to avoid log(0)
        epsilon = 1e-15
        p = np.clip(p, epsilon, 1.0)
        q = np.clip(q, epsilon, 1.0)
        
        return np.sum(p * np.log(p / q))

class DataManager:
    """Manage data collection, validation, and versioning"""
    
    def __init__(self, data_directory: str = "data"):
        self.data_directory = Path(data_directory)
        self.data_directory.mkdir(exist_ok=True)
        
        self.data_versions = {}
        self.data_quality_checks = {}
        self._initialize_database()
    
    def _initialize_database(self):
        """Initialize SQLite database for data tracking"""
        self.db_path = self.data_directory / "data_tracker.db"
        
        with _db_get_sync_connection(self.db_path) as conn:
            conn.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS data_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    version_id TEXT UNIQUE,
                    timestamp DATETIME,
                    file_path TEXT,
                    size INTEGER,
                    checksum TEXT,
                    feature_count INTEGER,
                    row_count INTEGER,
                    data_type TEXT
                )
            '''))
            
            conn.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS data_quality (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    version_id TEXT,
                    timestamp DATETIME,
                    completeness REAL,
                    uniqueness REAL,
                    validity REAL,
                    consistency REAL,
                    anomaly_count INTEGER,
                    FOREIGN KEY (version_id) REFERENCES data_versions (version_id)
                )
            '''))
    
    def collect_new_data(self, data_source: str, data_config: dict) -> str:
        """Collect new data from source"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        version_id = f"{data_source}_{timestamp}"
        
        # Simulate data collection (in real implementation, this would use actual data sources)
        try:
            # For demo purposes, create sample data
            sample_data = self._generate_sample_data()
            file_path = self.data_directory / f"{version_id}.csv"
            sample_data.to_csv(file_path, index=False)
            
            # Calculate file checksum
            checksum = self._calculate_checksum(file_path)
            
            # Store version information
            self._store_data_version(version_id, file_path, checksum, sample_data)
            
            # Perform quality checks
            quality_metrics = self._perform_quality_checks(sample_data)
            self._store_quality_metrics(version_id, quality_metrics)
            
            logging.info(f"Collected new data: {version_id}")
            return version_id
            
        except Exception as e:
            logging.error(f"Error collecting data from {data_source}: {e!s}")
            raise
    
    def validate_data_quality(self, data: pd.DataFrame, version_id: str) -> bool:
        """Validate data quality metrics"""
        quality_metrics = self._perform_quality_checks(data)
        
        # Define quality thresholds
        quality_thresholds = {
            'completeness': 0.95,  # 95% of data should be non-null
            'uniqueness': 0.90,    # 90% of rows should be unique
            'validity': 0.90,      # 90% of data should be valid
            'consistency': 0.95,   # 95% consistency across related fields
            'max_anomalies': 50    # Maximum number of anomalies allowed
        }
        
        # Check against thresholds
        is_valid = (
            quality_metrics['completeness'] >= quality_thresholds['completeness'] and
            quality_metrics['uniqueness'] >= quality_thresholds['uniqueness'] and
            quality_metrics['validity'] >= quality_thresholds['validity'] and
            quality_metrics['consistency'] >= quality_thresholds['consistency'] and
            quality_metrics['anomaly_count'] <= quality_thresholds['max_anomalies']
        )
        
        if not is_valid:
            logging.warning(f"Data quality validation failed for {version_id}")
            logging.warning(f"Quality metrics: {quality_metrics}")
        
        return is_valid
    
    def get_latest_data_version(self, data_source: str) -> str | None:
        """Get the latest data version for a source"""
        query = """
            SELECT version_id FROM data_versions 
            WHERE version_id LIKE ? 
            ORDER BY timestamp DESC 
            LIMIT 1
        """
        
        with _db_get_sync_connection(self.db_path) as conn:
            cursor = conn.execute(query, (f"{data_source}_%",))
            result = cursor.fetchone()
            return result[0] if result else None
    
    def load_data_version(self, version_id: str) -> pd.DataFrame | None:
        """Load data for a specific version"""
        with _db_get_sync_connection(self.db_path) as conn:
            cursor = conn.execute("SELECT file_path FROM data_versions WHERE version_id = ?", 
                                (version_id,))
            result = cursor.fetchone()
            
        if result:
            file_path = result[0]
            if os.path.exists(file_path):
                return pd.read_csv(file_path)
        
        return None
    
    def list_data_versions(self, limit: int = 10) -> list[dict]:
        """List recent data versions"""
        query = """
            SELECT version_id, timestamp, size, feature_count, row_count, data_type
            FROM data_versions 
            ORDER BY timestamp DESC 
            LIMIT ?
        """
        
        with _db_get_sync_connection(self.db_path) as conn:
            cursor = conn.execute(query, (limit,))
            columns = [desc[0] for desc in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    def _generate_sample_data(self) -> pd.DataFrame:
        """Generate sample data for demonstration"""
        np.random.seed(int(time.time()) % 2**32)
        n_samples = 1000
        
        data = {
            'feature_1': np.random.normal(0, 1, n_samples),
            'feature_2': np.random.normal(5, 2, n_samples),
            'feature_3': np.random.exponential(2, n_samples),
            'feature_4': np.random.uniform(-10, 10, n_samples),
            'categorical_1': np.random.choice(['A', 'B', 'C'], n_samples),
            'categorical_2': np.random.choice(['X', 'Y', 'Z'], n_samples),
            'target': np.random.choice([0, 1], n_samples, p=[0.6, 0.4])
        }
        
        # Add some missing values
        missing_indices = np.random.choice(n_samples, size=int(0.05 * n_samples), replace=False)
        for feature in ['feature_1', 'feature_2']:
            for idx in missing_indices[:len(missing_indices)//2]:
                data[feature][idx] = np.nan
        
        return pd.DataFrame(data)
    
    def _calculate_checksum(self, file_path: Path) -> str:
        """Calculate SHA256 checksum of file"""
        hash_sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_sha256.update(chunk)
        return hash_sha256.hexdigest()
    
    def _store_data_version(self, version_id: str, file_path: Path, 
                           checksum: str, data: pd.DataFrame):
        """Store data version information"""
        try:
            with _db_get_sync_connection(self.db_path) as conn:
                conn.execute('''
                    INSERT INTO data_versions 
                    (version_id, timestamp, file_path, size, checksum, feature_count, row_count, data_type)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    version_id,
                    datetime.now(),
                    str(file_path),
                    file_path.stat().st_size,
                    checksum,
                    len(data.columns),
                    len(data),
                    'csv'
                ))
        except Exception as e:
            logging.warning(f"Could not store data version: {e}")
    
    def _perform_quality_checks(self, data: pd.DataFrame) -> dict[str, float]:
        """Perform comprehensive data quality checks"""
        total_cells = data.size
        non_null_cells = data.count().sum()
        
        # Completeness: proportion of non-null values
        completeness = non_null_cells / total_cells
        
        # Uniqueness: proportion of unique rows
        uniqueness = data.drop_duplicates().shape[0] / data.shape[0]
        
        # Validity: proportion of valid values (simplified check)
        validity = 1.0  # Would implement domain-specific validation
        
        # Consistency: simplified consistency check
        consistency = 1.0  # Would implement cross-field validation
        
        # Anomaly detection using simple statistical methods
        anomaly_count = 0
        for col in data.select_dtypes(include=[np.number]).columns:
            if data[col].notna().sum() > 0:
                z_scores = np.abs((data[col] - data[col].mean()) / data[col].std())
                anomaly_count += (z_scores > 3).sum()
        
        return {
            'completeness': completeness,
            'uniqueness': uniqueness,
            'validity': validity,
            'consistency': consistency,
            'anomaly_count': anomaly_count
        }
    
    def _store_quality_metrics(self, version_id: str, metrics: dict[str, float]):
        """Store data quality metrics"""
        try:
            with _db_get_sync_connection(self.db_path) as conn:
                # TimescaleDB data_quality has: metric_name, value, timestamp
                for key in ['completeness', 'uniqueness', 'validity', 'consistency', 'anomaly_count']:
                    if key in metrics:
                        conn.execute('''
                            INSERT INTO data_quality (metric_name, value, timestamp)
                            VALUES (?, ?, ?)
                        ''', (f"{version_id}_{key}", float(metrics[key]), datetime.now()))
        except Exception as e:
            logging.warning(f"Could not store quality metrics: {e}")

class ModelTrainer:
    """Handle model training with hyperparameter optimization"""
    
    def __init__(self, models_directory: str = "models"):
        self.models_directory = Path(models_directory)
        self.models_directory.mkdir(exist_ok=True)
        
        self.training_history = []
        self.best_models = {}
    
    def train_model(self, X_train: pd.DataFrame, y_train: pd.Series, 
                   model_config: dict) -> tuple[BaseEstimator, ModelMetrics]:
        """Train a model with hyperparameter optimization"""
        
        start_time = time.time()
        
        # Get model type and hyperparameters
        model_type = model_config.get('type', 'random_forest')
        hyperparams = model_config.get('hyperparameters', {})
        
        # Initialize model
        model = self._initialize_model(model_type, hyperparams)
        
        # Train model
        try:
            model.fit(X_train, y_train)
            
            # Calculate training metrics
            train_predictions = model.predict(X_train)
            training_time = time.time() - start_time
            
            metrics = ModelMetrics(
                accuracy=accuracy_score(y_train, train_predictions),
                precision=precision_score(y_train, train_predictions, average='weighted', zero_division=0),
                recall=recall_score(y_train, train_predictions, average='weighted', zero_division=0),
                f1_score=f1_score(y_train, train_predictions, average='weighted', zero_division=0),
                auc_roc=0.5,  # Would need probabilities for proper calculation
                timestamp=datetime.now(),
                data_size=len(X_train),
                feature_count=X_train.shape[1],
                training_time=training_time,
                model_type=model_type,
                version="training"
            )
            
            # Store training history
            self.training_history.append({
                'model_type': model_type,
                'hyperparams': hyperparams,
                'metrics': metrics,
                'timestamp': datetime.now()
            })
            
            logging.info(f"Model training completed: {model_type}")
            return model, metrics
            
        except Exception as e:
            logging.error(f"Model training failed: {e!s}")
            raise
    
    def hyperparameter_optimization(self, X_train: pd.DataFrame, y_train: pd.Series,
                                  model_type: str, param_grid: dict, cv_folds: int = 5) -> dict:
        """Perform hyperparameter optimization using GridSearchCV"""
        
        self._initialize_model(model_type)
        safe_n_jobs = max(1, os.cpu_count() // 2)
        
        try:
            if model_type == 'random_forest':
                grid_search = GridSearchCV(
                    RandomForestClassifier(random_state=42),
                    param_grid,
                    cv=cv_folds,
                    scoring='f1_weighted',
                    n_jobs=safe_n_jobs,
                    verbose=0
                )
            elif model_type == 'gradient_boosting':
                grid_search = GridSearchCV(
                    GradientBoostingClassifier(random_state=42),
                    param_grid,
                    cv=cv_folds,
                    scoring='f1_weighted',
                    n_jobs=safe_n_jobs,
                    verbose=0
                )
            elif model_type == 'logistic_regression':
                grid_search = GridSearchCV(
                    LogisticRegression(random_state=42, max_iter=1000),
                    param_grid,
                    cv=cv_folds,
                    scoring='f1_weighted',
                    n_jobs=safe_n_jobs,
                    verbose=0
                )
            else:
                raise ValueError(f"Unsupported model type: {model_type}")
            
            grid_search.fit(X_train, y_train)
            
            results = {
                'best_params': grid_search.best_params_,
                'best_score': grid_search.best_score_,
                'cv_results': grid_search.cv_results_,
                'best_estimator': grid_search.best_estimator_
            }
            
            logging.info(f"Hyperparameter optimization completed for {model_type}")
            logging.info(f"Best score: {grid_search.best_score_:.4f}")
            logging.info(f"Best params: {grid_search.best_params_}")
            
            return results
            
        except Exception as e:
            logging.error(f"Hyperparameter optimization failed: {e!s}")
            raise
    
    def cross_validate_model(self, model: BaseEstimator, X: pd.DataFrame, 
                           y: pd.Series, cv_folds: int = 5) -> dict[str, float]:
        """Perform cross-validation on model"""
        
        try:
            cv_scores = cross_val_score(model, X, y, cv=cv_folds, scoring='f1_weighted')
            
            cv_results = {
                'mean_f1': cv_scores.mean(),
                'std_f1': cv_scores.std(),
                'scores': cv_scores.tolist()
            }
            
            logging.info(f"Cross-validation completed: mean F1 = {cv_results['mean_f1']:.4f} ± {cv_results['std_f1']:.4f}")
            
            return cv_results
            
        except Exception as e:
            logging.error(f"Cross-validation failed: {e!s}")
            raise
    
    def _initialize_model(self, model_type: str, hyperparameters: dict | None = None) -> BaseEstimator:
        """Initialize model with given hyperparameters"""
        if hyperparameters is None:
            hyperparameters = {}
        
        if model_type == 'random_forest':
            params = {'random_state': 42, 'n_estimators': 100, 'max_depth': 10}
            params.update(hyperparameters)
            return RandomForestClassifier(**params)
        
        elif model_type == 'gradient_boosting':
            params = {'random_state': 42, 'n_estimators': 100, 'learning_rate': 0.1}
            params.update(hyperparameters)
            return GradientBoostingClassifier(**params)
        
        elif model_type == 'logistic_regression':
            params = {'random_state': 42, 'max_iter': 1000}
            params.update(hyperparameters)
            return LogisticRegression(**params)
        
        else:
            raise ValueError(f"Unsupported model type: {model_type}")

class ModelSelector:
    """Handle model selection and ensemble management"""
    
    def __init__(self, models_directory: str = "models"):
        self.models_directory = Path(models_directory)
        self.models_directory.mkdir(exist_ok=True)
        
        self.ensemble_models = {}
        self.model_weights = {}
        self.performance_tracker = {}
    
    def add_model(self, model_id: str, model: BaseEstimator, 
                 performance_metrics: ModelMetrics, weight: float = 1.0):
        """Add model to ensemble"""
        self.ensemble_models[model_id] = model
        self.performance_tracker[model_id] = performance_metrics
        self.model_weights[model_id] = weight
        
        logging.info(f"Added model {model_id} to ensemble with weight {weight}")
    
    def remove_model(self, model_id: str):
        """Remove model from ensemble"""
        if model_id in self.ensemble_models:
            del self.ensemble_models[model_id]
            del self.performance_tracker[model_id]
            del self.model_weights[model_id]
            logging.info(f"Removed model {model_id} from ensemble")
    
    def update_model_weights(self, performance_weights: dict[str, float]):
        """Update model weights based on performance"""
        total_weight = sum(performance_weights.values())
        if total_weight > 0:
            for model_id in self.model_weights:
                self.model_weights[model_id] = performance_weights.get(model_id, 0) / total_weight
        
        logging.info(f"Updated model weights: {self.model_weights}")
    
    def select_best_models(self, criteria: str = 'f1_score', top_k: int = 3) -> list[str]:
        """Select top-k best performing models"""
        if not self.performance_tracker:
            return []
        
        # Sort models by performance criteria
        sorted_models = sorted(
            self.performance_tracker.items(),
            key=lambda x: getattr(x[1], criteria),
            reverse=True
        )
        
        # Return top-k models
        best_models = [model_id for model_id, _ in sorted_models[:top_k]]
        
        logging.info(f"Selected best models by {criteria}: {best_models}")
        return best_models
    
    def create_ensemble_weights(self) -> dict[str, float]:
        """Create ensemble weights based on model performance"""
        if not self.performance_tracker:
            return {}
        
        # Weight models by F1 score
        weights = {}
        for model_id, metrics in self.performance_tracker.items():
            weights[model_id] = max(0.1, metrics.f1_score)  # Minimum weight of 0.1
        
        # Normalize weights
        total_weight = sum(weights.values())
        if total_weight > 0:
            for model_id in weights:
                weights[model_id] /= total_weight
        
        self.model_weights = weights
        logging.info(f"Created ensemble weights: {weights}")
        return weights
    
    def ensemble_predict(self, X: pd.DataFrame, prediction_method: str = 'weighted_average') -> np.ndarray:
        """Make ensemble predictions"""
        if not self.ensemble_models:
            raise ValueError("No models in ensemble")
        
        predictions = []
        weights = []
        
        # Get predictions from all models
        for model_id, model in self.ensemble_models.items():
            try:
                pred = model.predict(X)
                predictions.append(pred)
                weights.append(self.model_weights.get(model_id, 1.0))
            except Exception as e:
                logging.warning(f"Error getting prediction from model {model_id}: {e!s}")
                continue
        
        if not predictions:
            raise ValueError("No valid predictions available")
        
        predictions = np.array(predictions)
        weights = np.array(weights)
        
        if prediction_method == 'weighted_average':
            # Weighted voting for classification
            final_predictions = []
            for i in range(X.shape[0]):
                vote_counts = {}
                for j, pred_class in enumerate(predictions[:, i]):
                    vote_counts[pred_class] = vote_counts.get(pred_class, 0) + weights[j]
                
                # Select class with highest weighted votes
                final_predictions.append(max(vote_counts, key=vote_counts.get))
            
            return np.array(final_predictions)
        
        elif prediction_method == 'majority_vote':
            # Simple majority voting
            final_predictions = []
            for i in range(X.shape[0]):
                pred_classes = predictions[:, i]
                unique, counts = np.unique(pred_classes, return_counts=True)
                final_predictions.append(unique[np.argmax(counts)])
            
            return np.array(final_predictions)
        
        else:
            raise ValueError(f"Unknown prediction method: {prediction_method}")
    
    def compare_models(self, X_test: pd.DataFrame, y_test: pd.Series) -> pd.DataFrame:
        """Compare performance of all models in ensemble"""
        comparison_results = []
        
        for model_id, model in self.ensemble_models.items():
            try:
                predictions = model.predict(X_test)
                
                metrics = {
                    'model_id': model_id,
                    'accuracy': accuracy_score(y_test, predictions),
                    'precision': precision_score(y_test, predictions, average='weighted', zero_division=0),
                    'recall': recall_score(y_test, predictions, average='weighted', zero_division=0),
                    'f1_score': f1_score(y_test, predictions, average='weighted', zero_division=0),
                    'weight': self.model_weights.get(model_id, 0)
                }
                
                comparison_results.append(metrics)
                
            except Exception as e:
                logging.warning(f"Error evaluating model {model_id}: {e!s}")
                continue
        
        return pd.DataFrame(comparison_results)

class ResourceManager:
    """Manage system resources during retraining"""
    
    def __init__(self, config: RetrainingConfig):
        self.config = config
        self.active_processes = {}
        self.resource_usage_history = deque(maxlen=100)
        self.resource_limits = {
            'memory_gb': config.memory_limit_gb,
            'cpu_threshold': config.cpu_threshold,
            'gpu_threshold': config.gpu_threshold
        }
    
    def check_resource_availability(self) -> bool:
        """Check if sufficient resources are available for retraining."""
        vm = psutil.virtual_memory()
        current_memory_gb = vm.used / (1024**3)
        available_memory_gb = vm.available / (1024**3)

        # On 8 GB hosts total OS used RAM regularly sits near memory_limit_gb;
        # only fail when total usage exceeds the limit AND free headroom is < 0.5 GB.
        if (
            current_memory_gb > self.resource_limits['memory_gb']
            and available_memory_gb < 0.5
        ):
            logging.warning(
                f"Insufficient memory: used={current_memory_gb:.2f}GB > "
                f"{self.resource_limits['memory_gb']}GB "
                f"(available={available_memory_gb:.2f}GB)"
            )
            return False

        # Sample CPU briefly (up to 3 readings 1s apart when busy) so a transient
        # startup/import spike doesn't abort retraining; only reject on sustained saturation.
        cpu_hard_cap = min(max(self.resource_limits['cpu_threshold'], 0.95), 1.0)
        current_cpu_percent = psutil.cpu_percent(interval=0.5)
        if current_cpu_percent / 100 > cpu_hard_cap:
            samples = [current_cpu_percent]
            for _ in range(2):
                time.sleep(1.0)
                samples.append(psutil.cpu_percent(interval=0.5))
            avg_cpu = sum(samples) / len(samples)
            if min(samples) / 100 > cpu_hard_cap and avg_cpu / 100 > cpu_hard_cap:
                logging.warning(
                    f"High CPU usage sustained: {avg_cpu:.1f}% > {cpu_hard_cap*100:.1f}%"
                )
                return False
            current_cpu_percent = samples[-1]
        elif current_cpu_percent > 95.0:
            logging.warning(
                f"CPU busy ({current_cpu_percent:.1f}%); proceeding with throttled workers"
            )

        logging.info(
            f"Resources available: Memory={current_memory_gb:.2f}GB "
            f"(avail={available_memory_gb:.2f}GB), CPU={current_cpu_percent:.1f}%"
        )
        return True
    
    def optimize_data_processing(self, data_size: int) -> dict[str, Any]:
        """Optimize data processing based on available resources"""
        memory_gb = psutil.virtual_memory().available / (1024**3)
        
        optimization_config = {
            'batch_size': 1000,
            'n_jobs': 1,
            'use_processes': False,
            'chunk_data': False
        }
        
        # Adjust batch size based on available memory
        if memory_gb > 4:
            optimization_config['batch_size'] = min(5000, data_size // 10)
            optimization_config['n_jobs'] = min(4, psutil.cpu_count())
        elif memory_gb > 2:
            optimization_config['batch_size'] = min(2000, data_size // 20)
            optimization_config['n_jobs'] = 2
        else:
            optimization_config['batch_size'] = 1000
            optimization_config['n_jobs'] = 1
            optimization_config['chunk_data'] = True
        
        # For very large datasets, use chunking
        if data_size > 100000:
            optimization_config['chunk_data'] = True
        
        logging.info(f"Data processing optimization: {optimization_config}")
        return optimization_config
    
    def monitor_resource_usage(self) -> dict[str, float]:
        """Monitor current resource usage"""
        memory = psutil.virtual_memory()
        cpu_percent = psutil.cpu_percent(interval=1)
        
        resource_usage = {
            'memory_percent': memory.percent,
            'memory_used_gb': memory.used / (1024**3),
            'memory_available_gb': memory.available / (1024**3),
            'cpu_percent': cpu_percent,
            'disk_usage_percent': psutil.disk_usage('/').percent,
            'timestamp': datetime.now().isoformat()
        }
        
        self.resource_usage_history.append(resource_usage)
        
        return resource_usage
    
    def schedule_training_job(self, job_id: str, training_function: Callable, 
                            max_duration_hours: int | None = None) -> str:
        """Schedule a training job with resource constraints"""
        if max_duration_hours is None:
            max_duration_hours = self.config.max_retraining_time_hours
        
        # Check resource availability first
        if not self.check_resource_availability():
            raise ResourceError("Insufficient resources for training job")
        
        # Store job information
        self.active_processes[job_id] = {
            'start_time': datetime.now(),
            'max_duration_hours': max_duration_hours,
            'status': 'scheduled'
        }
        
        logging.info(f"Scheduled training job {job_id} with max duration {max_duration_hours} hours")
        return job_id
    
    def get_job_status(self, job_id: str) -> dict[str, Any]:
        """Get status of training job"""
        if job_id not in self.active_processes:
            return {'status': 'not_found'}
        
        job_info = self.active_processes[job_id].copy()
        job_info['duration_hours'] = (datetime.now() - job_info['start_time']).total_seconds() / 3600
        
        # Check if job has exceeded maximum duration
        if job_info['duration_hours'] > job_info['max_duration_hours']:
            job_info['status'] = 'timeout'
            logging.warning(f"Training job {job_id} has exceeded maximum duration")
        
        return job_info
    
    def cleanup_completed_jobs(self):
        """Clean up completed or failed training jobs"""
        completed_jobs = []
        
        for job_id, job_info in self.active_processes.items():
            if job_info['status'] in ['completed', 'failed', 'timeout']:
                completed_jobs.append(job_id)
        
        for job_id in completed_jobs:
            del self.active_processes[job_id]
            logging.info(f"Cleaned up job {job_id}")

class ResourceError(Exception):
    """Custom exception for resource-related errors"""

class ModelDeployer:
    """Handle model deployment and versioning"""
    
    def __init__(self, models_directory: str = "models"):
        self.models_directory = Path(models_directory)
        self.versions_directory = self.models_directory / "versions"
        self.versions_directory.mkdir(exist_ok=True)
        
        self.deployment_history = []
        self.current_active_version = None
        self.ab_test_configs = {}
    
    def deploy_model(self, model: BaseEstimator, version: str, 
                    metadata: dict[str, Any], deployment_strategy: str = 'immediate') -> str:
        """Deploy a model with specified strategy"""
        
        # Create version directory
        version_path = self.versions_directory / version
        version_path.mkdir(exist_ok=True)
        
        # Save model
        model_path = version_path / "model.pkl"
        joblib.dump(model, model_path)
        
        # Save metadata
        metadata_path = version_path / "metadata.json"
        with open(metadata_path, 'w') as f:
            json.dump(metadata, f, indent=2, default=str)
        
        # Create deployment record
        deployment_record = {
            'version': version,
            'timestamp': datetime.now(),
            'strategy': deployment_strategy,
            'status': 'deployed',
            'model_path': str(model_path),
            'metadata': metadata
        }
        
        self.deployment_history.append(deployment_record)
        
        # Update active version if immediate deployment
        if deployment_strategy == 'immediate':
            self.current_active_version = version
            logging.info(f"Model version {version} deployed immediately and set as active")
        else:
            logging.info(f"Model version {version} scheduled for deployment with {deployment_strategy} strategy")
        
        return version
    
    def rollback_model(self, target_version: str) -> bool:
        """Rollback to a previous model version"""
        
        # Check if target version exists
        target_path = self.versions_directory / target_version
        if not target_path.exists():
            logging.error(f"Target version {target_version} does not exist")
            return False
        
        try:
            # Update active version
            self.current_active_version = target_version
            
            # Log rollback action
            rollback_record = {
                'action': 'rollback',
                'target_version': target_version,
                'timestamp': datetime.now(),
                'previous_version': self.current_active_version
            }
            self.deployment_history.append(rollback_record)
            
            logging.info(f"Successfully rolled back to model version {target_version}")
            return True
            
        except Exception as e:
            logging.error(f"Rollback failed: {e!s}")
            return False
    
    def setup_ab_test(self, control_version: str, test_version: str, 
                     test_config: dict[str, Any]) -> str:
        """Setup A/B test for model comparison"""
        
        test_id = f"ab_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        ab_test_config = {
            'test_id': test_id,
            'control_version': control_version,
            'test_version': test_version,
            'start_time': datetime.now(),
            'test_size': test_config.get('test_size', 0.2),
            'duration_hours': test_config.get('duration_hours', 24),
            'success_criteria': test_config.get('success_criteria', 'f1_score'),
            'min_improvement': test_config.get('min_improvement', 0.05),
            'status': 'running'
        }
        
        self.ab_test_configs[test_id] = ab_test_config
        logging.info(f"A/B test {test_id} setup between versions {control_version} and {test_version}")
        
        return test_id
    
    def get_ab_test_results(self, test_id: str) -> dict[str, Any]:
        """Get results from A/B test"""
        
        if test_id not in self.ab_test_configs:
            return {'error': 'A/B test not found'}
        
        test_config = self.ab_test_configs[test_id].copy()
        
        # In a real implementation, this would analyze actual test results
        # For demo purposes, we'll simulate results
        test_config['results'] = {
            'control_metrics': {'f1_score': 0.85, 'accuracy': 0.87},
            'test_metrics': {'f1_score': 0.89, 'accuracy': 0.91},
            'improvement': {'f1_score': 0.04, 'accuracy': 0.04},
            'winner': 'test_version'
        }
        
        test_config['status'] = 'completed'
        
        return test_config
    
    def list_model_versions(self) -> list[dict[str, Any]]:
        """List all available model versions"""
        versions = []
        
        for version_dir in self.versions_directory.iterdir():
            if version_dir.is_dir():
                version_info = {
                    'version': version_dir.name,
                    'path': str(version_dir),
                    'created': datetime.fromtimestamp(version_dir.stat().st_ctime),
                    'modified': datetime.fromtimestamp(version_dir.stat().st_mtime)
                }
                
                # Load metadata if available
                metadata_path = version_dir / "metadata.json"
                if metadata_path.exists():
                    with open(metadata_path, 'r') as f:
                        version_info['metadata'] = json.load(f)
                
                versions.append(version_info)
        
        # Sort by creation time (newest first)
        versions.sort(key=lambda x: x['created'], reverse=True)
        
        return versions
    
    def get_active_model(self) -> tuple[BaseEstimator, dict[str, Any]] | None:
        """Get currently active model and its metadata"""
        
        if self.current_active_version is None:
            return None
        
        version_path = self.versions_directory / self.current_active_version
        model_path = version_path / "model.pkl"
        metadata_path = version_path / "metadata.json"
        
        if model_path.exists() and metadata_path.exists():
            model = joblib.load(model_path)
            
            with open(metadata_path, 'r') as f:
                metadata = json.load(f)
            
            return model, metadata
        
        return None

class AdaptiveRetrainingSystem:
    """Main orchestrator for adaptive retraining system"""
    
    def __init__(self, config: RetrainingConfig):
        self.config = config
        self.performance_monitor = PerformanceMonitor()
        self.drift_detector = DriftDetector()
        self.data_manager = DataManager()
        self.model_trainer = ModelTrainer()
        self.model_selector = ModelSelector()
        self.resource_manager = ResourceManager(config)
        self.model_deployer = ModelDeployer()
        
        self.retraining_history = []
        self.alerts = []
        self.running = False
        
        self._setup_logging()
        self._setup_schedules()
    
    def _setup_logging(self):
        """Setup logging configuration"""
        log_directory = Path("logs")
        log_directory.mkdir(exist_ok=True)
        
        log_file = log_directory / "adaptive_retraining.log"
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler()
            ]
        )
        
        self.logger = logging.getLogger(__name__)
        self._retrain_lock = threading.Lock()
        self.logger.info("Adaptive Retraining System initialized")
    
    def _setup_schedules(self):
        """Setup scheduled tasks"""
        if not SCHEDULE_AVAILABLE:
            self.logger.warning("schedule package not available, adaptive retraining scheduling disabled")
            return
        schedule.every(1).hours.do(self._periodic_performance_check)
        schedule.every(6).hours.do(self._periodic_drift_check)
        schedule.every(self.config.retraining_frequency_hours).hours.do(self._scheduled_retraining)
    
    def start_monitoring(self):
        """Start the adaptive retraining monitoring system"""
        self.running = True
        self.logger.info("Starting adaptive retraining monitoring system")
        
        if not SCHEDULE_AVAILABLE:
            self.logger.warning("schedule package not installed — adaptive scheduler disabled")
            return
        
        # Start scheduler in a separate thread
        def run_scheduler():
            while self.running:
                schedule.run_pending()
                time.sleep(60)  # Check every minute
        
        scheduler_thread = threading.Thread(target=run_scheduler, daemon=True)
        scheduler_thread.start()
    
    async def run_adaptive_training(self):
        """Run adaptive retraining.
        
        Called by SystemOrchestrator after model training completes.
        Delegates to start_monitoring() which launches the scheduler in a daemon thread.
        """
        self.logger.info("Adaptive retraining triggered")
        if not self.running:
            self.start_monitoring()
        else:
            self.logger.info("Adaptive retraining already running, skipping duplicate start")
        return True

    def stop_monitoring(self):
        """Stop the monitoring system"""
        self.running = False
        self.logger.info("Stopped adaptive retraining monitoring system")
    
    def add_prediction(self, true_label: Any, predicted_label: Any, 
                      prediction_confidence: float, features: pd.DataFrame):
        """Add new prediction for monitoring"""
        self.performance_monitor.add_prediction(true_label, predicted_label, prediction_confidence)
        
        # Update drift detector if we have feature data
        if features is not None and not features.empty:
            # Check for immediate performance degradation
            current_metrics = self.performance_monitor.calculate_current_metrics()
            if current_metrics and self.performance_monitor.detect_performance_degradation(current_metrics):
                self._trigger_emergency_retraining("Performance degradation detected")
    
    def trigger_retraining(self, reason: str = "manual") -> str:
        """Trigger model retraining with concurrency lock"""
        if not self._retrain_lock.acquire(blocking=False):
            self.logger.warning("Retraining already in progress, skipping duplicate trigger")
            return f"skipped_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        retraining_id = f"retraining_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self.logger.info(f"Starting retraining: {retraining_id} (Reason: {reason})")
        
        try:
            # Check resources
            if not self.resource_manager.check_resource_availability():
                raise ResourceError("Insufficient resources for retraining")
            
            # Collect new data
            latest_data_version = self.data_manager.collect_new_data("training_data", {})
            new_data = self.data_manager.load_data_version(latest_data_version)
            
            if new_data is None or len(new_data) < self.config.min_data_points:
                raise ValueError(f"Insufficient data for retraining: {len(new_data) if new_data else 0} rows")
            
            # Validate data quality
            if not self.data_manager.validate_data_quality(new_data, latest_data_version):
                raise ValueError("Data quality validation failed")
            
            # Prepare training data
            if 'target' not in new_data.columns:
                raise ValueError("Target column not found in training data")
            
            # Filter to numeric columns only (sklearn can't handle strings)
            X = new_data.drop('target', axis=1)
            numeric_cols = X.select_dtypes(include=[np.number]).columns.tolist()
            if not numeric_cols:
                raise ValueError("No numeric feature columns found for training")
            X = X[numeric_cols]
            # Replace NaN with median to prevent GradientBoosting/LogisticRegression failures
            X = X.fillna(X.median())
            y = new_data['target']
            
            # Split data
            X_train, X_test, y_train, y_test = train_test_split(
                X, y, test_size=0.2, random_state=42, stratify=y
            )
            
            # Train multiple models
            model_configs = [
                {'type': 'random_forest', 'hyperparameters': {'n_estimators': 100}},
                {'type': 'gradient_boosting', 'hyperparameters': {'n_estimators': 100}},
                {'type': 'logistic_regression', 'hyperparameters': {'C': 1.0}}
            ]
            
            trained_models = []
            for config in model_configs:
                try:
                    model, metrics = self.model_trainer.train_model(X_train, y_train, config)
                    trained_models.append((model, metrics, config))
                    self.logger.info(f"Trained {config['type']}: F1={metrics.f1_score:.4f}")
                except Exception as e:
                    self.logger.error(f"Failed to train {config['type']}: {e!s}")
                    continue
            
            if not trained_models:
                raise ValueError("No models trained successfully")
            
            # Select best models
            best_models = sorted(trained_models, key=lambda x: x[1].f1_score, reverse=True)[:2]
            
            # Update ensemble
            for i, (model, metrics, config) in enumerate(best_models):
                model_id = f"model_{i+1}"
                self.model_selector.add_model(model_id, model, metrics, weight=1.0/len(best_models))
            
            # Evaluate ensemble
            ensemble_predictions = self.model_selector.ensemble_predict(X_test)
            ensemble_metrics = ModelMetrics(
                accuracy=accuracy_score(y_test, ensemble_predictions),
                precision=precision_score(y_test, ensemble_predictions, average='weighted', zero_division=0),
                recall=recall_score(y_test, ensemble_predictions, average='weighted', zero_division=0),
                f1_score=f1_score(y_test, ensemble_predictions, average='weighted', zero_division=0),
                auc_roc=0.5,
                timestamp=datetime.now(),
                data_size=len(X_test),
                feature_count=X.shape[1],
                training_time=sum(m.training_time for _, m, _ in trained_models),
                model_type="ensemble",
                version=retraining_id
            )
            
            # Deploy model — handle case where no model has been deployed yet
            active = self.model_deployer.get_active_model()
            if active is not None:
                _current_model, _current_metadata = active
            else:
                _current_model, _current_metadata = None, {}
            
            deployment_strategy = 'ab_test' if self.config.enable_ab_testing else 'immediate'
            version_id = retraining_id
            
            # Prepare metadata
            metadata = {
                'retraining_id': retraining_id,
                'reason': reason,
                'data_version': latest_data_version,
                'training_time': ensemble_metrics.training_time,
                'metrics': asdict(ensemble_metrics),
                'model_count': len(best_models),
                'created_at': datetime.now().isoformat()
            }
            
            # Deploy model
            self.model_deployer.deploy_model(
                self.model_selector.ensemble_models, version_id, metadata, deployment_strategy
            )
            
            # Update baseline performance
            self.performance_monitor.update_baseline(ensemble_metrics)
            
            # Store retraining history
            retraining_record = {
                'retraining_id': retraining_id,
                'timestamp': datetime.now(),
                'reason': reason,
                'status': 'completed',
                'metrics': ensemble_metrics,
                'data_version': latest_data_version,
                'models_trained': len(trained_models),
                'best_f1_score': max(m[1].f1_score for m in trained_models)
            }
            
            self.retraining_history.append(retraining_record)
            
            # Free memory before cleanup
            del X, X_train, X_test, y_train, y_test, new_data
            import gc
            gc.collect()

            self.logger.info(f"Retraining completed successfully: {retraining_id}")
            
            # Send success alert
            self._send_alert("retraining_success", 
                           f"Retraining completed successfully. F1 Score: {ensemble_metrics.f1_score:.4f}")
            
            return retraining_id
            
        except Exception as e:
            error_msg = f"Retraining failed: {e!s}"
            self.logger.error(error_msg)
            
            # Send failure alert
            self._send_alert("retraining_failure", error_msg)
            
            # Rollback if configured
            if self.config.rollback_on_failure:
                self.logger.info("Rolling back to previous model version")
                # In a real implementation, this would restore the previous model
            
            raise
        finally:
            self._retrain_lock.release()
    
    def _periodic_performance_check(self):
        """Periodic performance monitoring"""
        try:
            current_metrics = self.performance_monitor.calculate_current_metrics()
            if current_metrics is None:
                return
            
            if self.performance_monitor.detect_performance_degradation(current_metrics):
                self.logger.warning("Performance degradation detected in periodic check")
                self._trigger_emergency_retraining("Periodic performance check failed")
            
        except Exception as e:
            self.logger.error(f"Error in periodic performance check: {e!s}")
    
    def _periodic_drift_check(self):
        """Periodic drift detection"""
        try:
            # Get latest data
            latest_data_version = self.data_manager.get_latest_data_version("training_data")
            if latest_data_version:
                current_data = self.data_manager.load_data_version(latest_data_version)
                if current_data is not None:
                    drift_scores = self.drift_detector.detect_feature_drift(current_data)
                    
                    # Check if any drift exceeds threshold
                    max_drift = max(drift_scores.values()) if drift_scores else 0
                    if max_drift > self.config.drift_threshold:
                        self.logger.warning(f"Significant drift detected: {max_drift:.4f}")
                        self._trigger_emergency_retraining(f"Data drift detected: {max_drift:.4f}")
            
        except Exception as e:
            self.logger.error(f"Error in periodic drift check: {e!s}")
    
    def _scheduled_retraining(self):
        """Scheduled retraining based on time"""
        self.logger.info("Triggering scheduled retraining")
        try:
            self.trigger_retraining("Scheduled retraining")
        except Exception as e:
            self.logger.error(f"Scheduled retraining failed: {e!s}")
    
    def _trigger_emergency_retraining(self, reason: str):
        """Trigger emergency retraining"""
        self.logger.warning(f"Triggering emergency retraining: {reason}")
        try:
            self.trigger_retraining(reason)
        except Exception as e:
            self.logger.error(f"Emergency retraining failed: {e!s}")
    
    def _send_alert(self, alert_type: str, message: str):
        """Send alert notification"""
        alert = {
            'type': alert_type,
            'message': message,
            'timestamp': datetime.now(),
            'retraining_id': None
        }
        
        self.alerts.append(alert)
        self.logger.warning(f"ALERT [{alert_type}]: {message}")
    
    def get_system_status(self) -> dict[str, Any]:
        """Get comprehensive system status"""
        self.model_deployer.get_active_model()
        
        status = {
            'system_status': 'running' if self.running else 'stopped',
            'timestamp': datetime.now(),
            'active_model_version': self.model_deployer.current_active_version,
            'retraining_count': len(self.retraining_history),
            'active_alerts': len([a for a in self.alerts if (datetime.now() - a['timestamp']).seconds < 3600]),
            'resource_usage': self.resource_manager.monitor_resource_usage(),
            'model_count': len(self.model_selector.ensemble_models),
            'latest_retraining': self.retraining_history[-1] if self.retraining_history else None,
            'scheduled_tasks': len(schedule.jobs) if SCHEDULE_AVAILABLE else 0,
            'data_versions': len(self.data_manager.list_data_versions(limit=100))
        }
        
        return status
    
    def generate_report(self) -> dict[str, Any]:
        """Generate comprehensive system report"""
        status = self.get_system_status()
        model_comparison = None
        
        # Get model comparison if we have test data
        try:
            latest_data_version = self.data_manager.get_latest_data_version("training_data")
            if latest_data_version:
                current_data = self.data_manager.load_data_version(latest_data_version)
                if current_data is not None and 'target' in current_data.columns:
                    X = current_data.drop('target', axis=1).iloc[:100]  # Sample for comparison
                    y = current_data['target'].iloc[:100]
                    model_comparison = self.model_selector.compare_models(X, y).to_dict('records')
        except Exception as e:
            self.logger.warning(f"Could not generate model comparison: {e!s}")
        
        report = {
            'system_status': status,
            'performance_summary': {
                'baseline_metrics': asdict(self.performance_monitor.baseline_metrics) if self.performance_monitor.baseline_metrics else None,
                'current_metrics': asdict(self.performance_monitor.calculate_current_metrics()) if len(self.performance_monitor.prediction_history) > 0 else None,
                'prediction_count': len(self.performance_monitor.prediction_history)
            },
            'retraining_history': [
                {
                    'retraining_id': r['retraining_id'],
                    'timestamp': r['timestamp'].isoformat(),
                    'reason': r['reason'],
                    'status': r['status'],
                    'f1_score': r['metrics'].f1_score
                }
                for r in self.retraining_history[-10:]  # Last 10 retraining sessions
            ],
            'model_ensemble': {
                'model_count': len(self.model_selector.ensemble_models),
                'weights': self.model_selector.model_weights,
                'performance': {
                    model_id: asdict(metrics) for model_id, metrics in self.model_selector.performance_tracker.items()
                }
            },
            'data_management': {
                'total_versions': len(self.data_manager.list_data_versions(limit=1000)),
                'latest_versions': self.data_manager.list_data_versions(limit=5)
            },
            'deployment_info': {
                'available_versions': self.model_deployer.list_model_versions(),
                'active_version': self.model_deployer.current_active_version,
                'deployment_history': len(self.model_deployer.deployment_history)
            },
            'model_comparison': model_comparison,
            'alerts': {
                'recent_alerts': self.alerts[-10:],  # Last 10 alerts
                'alert_summary': {
                    alert_type: len([a for a in self.alerts if a['type'] == alert_type])
                    for alert_type in {a['type'] for a in self.alerts}
                }
            }
        }
        
        return report

def main():
    """Main function for running the adaptive retraining system"""
    
    # Initialize configuration
    config = RetrainingConfig(
        performance_threshold=0.85,
        drift_threshold=0.1,
        min_data_points=1000,
        retraining_frequency_hours=6,
        max_retraining_time_hours=4,
        rollback_on_failure=True,
        enable_ab_testing=True,
        ab_test_size=0.2,
        memory_limit_gb=8.0,
        cpu_threshold=0.8,
        gpu_threshold=0.8
    )
    
    # Initialize the system
    retraining_system = AdaptiveRetrainingSystem(config)
    
    # Start monitoring
    retraining_system.start_monitoring()
    
    try:
        # Simulate some predictions and monitoring
        print("Starting Adaptive Retraining System...")
        print("System is now monitoring and will automatically retrain when needed.")
        print("Press Ctrl+C to stop the system.")
        
        # Simulate data collection and predictions
        for i in range(10):
            # Simulate prediction monitoring
            true_label = np.random.choice([0, 1])
            predicted_label = np.random.choice([0, 1])
            confidence = np.random.uniform(0.5, 1.0)
            
            # Create sample features (empty for demo)
            features = pd.DataFrame()
            
            # Add prediction to monitoring
            retraining_system.add_prediction(true_label, predicted_label, confidence, features)
            
            time.sleep(2)  # Simulate time between predictions
        
        # Get system status
        status = retraining_system.get_system_status()
        print("\nSystem Status:")
        print(json.dumps(status, indent=2, default=str))
        
        # Generate comprehensive report
        report = retraining_system.generate_report()
        print("\nSystem Report generated successfully!")
        print(f"Report includes {len(report)} sections")
        
        # Trigger manual retraining for demonstration
        print("\nTriggering manual retraining...")
        retraining_id = retraining_system.trigger_retraining("Manual demonstration")
        print(f"Retraining initiated: {retraining_id}")
        
        # Keep the system running
        while True:
            time.sleep(60)
            
    except KeyboardInterrupt:
        print("\nShutting down system...")
    finally:
        retraining_system.stop_monitoring()
        print("System stopped successfully.")

if __name__ == "__main__":
    main()