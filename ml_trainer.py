"""
ML Trainer for Deep Learning Price Prediction

This module provides comprehensive deep learning training capabilities for financial price prediction,
including LSTM/GRU models, attention mechanisms, multi-horizon forecasting, and adaptive retraining.

Author: FinSight AI Team
Date: 2025-11-06
"""

import gc
import json
import logging
import os
import pickle
import warnings
from collections import defaultdict, deque
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.preprocessing import MinMaxScaler, StandardScaler
from torch import nn, optim
from torch.utils.data import DataLoader, TensorDataset

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')

# Limit PyTorch CPU threads to prevent 100% CPU usage
torch.set_num_threads(2)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class NumpyEncoder(json.JSONEncoder):
    """Custom encoder for NumPy data types."""
    def default(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return super().default(obj)


@dataclass
class ModelConfig:
    """Configuration class for model architecture and training."""
    # Architecture settings
    model_type: str = "lstm"  # lstm, gru, bilstm, attention
    input_features: int = 50
    sequence_length: int = 60
    hidden_dim: int = 128
    num_layers: int = 2
    dropout: float = 0.2
    output_dim: int = 1
    bidirectional: bool = False
    
    # Attention mechanism settings
    attention_dim: int = 64
    num_heads: int = 8
    
    # Training settings
    batch_size: int = 32
    learning_rate: float = 0.001
    num_epochs: int = 100
    patience: int = 10
    min_delta: float = 0.0001
    validation_split: float = 0.2
    
    # Optimization
    weight_decay: float = 1e-5
    clip_grad_norm: float = 1.0
    
    # Prediction settings
    prediction_horizons: list[int] = None  # [1, 4, 24] for 1h, 4h, 1d
    confidence_interval: float = 0.95
    
    # Ensemble settings
    ensemble_size: int = 5
    use_ensemble: bool = True
    
    # Adaptive retraining settings
    retrain_trigger_threshold: float = 0.05  # 5% performance degradation
    retrain_min_interval_hours: int = 24
    data_drift_threshold: float = 0.1
    
    def __post_init__(self):
        if self.prediction_horizons is None:
            self.prediction_horizons = [1, 4, 24]


@dataclass
class TrainingMetrics:
    """Container for training and validation metrics."""
    train_loss: list[float]
    val_loss: list[float]
    train_metrics: dict[str, list[float]]
    val_metrics: dict[str, list[float]]
    final_train_loss: float
    final_val_loss: float
    final_train_metrics: dict[str, float]
    final_val_metrics: dict[str, float]
    training_time: float
    epoch_completed: int
    best_epoch: int
    early_stopped: bool
    model_params: int


class AttentionLayer(nn.Module):
    """Multi-head attention layer for feature importance weighting."""
    
    def __init__(self, input_dim: int, attention_dim: int = 64, num_heads: int = 8):
        super().__init__()
        self.input_dim = input_dim
        self.attention_dim = attention_dim
        self.num_heads = num_heads
        
        self.query = nn.Linear(input_dim, attention_dim)
        self.key = nn.Linear(input_dim, attention_dim)
        self.value = nn.Linear(input_dim, attention_dim)
        self.output_projection = nn.Linear(attention_dim, input_dim)
        
        self.layer_norm = nn.LayerNorm(input_dim)
        self.dropout = nn.Dropout(0.1)
        
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        batch_size, seq_len, _features = x.size()
        
        # Linear transformations for Q, K, V
        Q = self.query(x).view(batch_size, seq_len, self.num_heads, -1).transpose(1, 2)
        K = self.key(x).view(batch_size, seq_len, self.num_heads, -1).transpose(1, 2)
        V = self.value(x).view(batch_size, seq_len, self.num_heads, -1).transpose(1, 2)
        
        # Scaled dot-product attention
        scores = torch.matmul(Q, K.transpose(-2, -1)) / np.sqrt(self.attention_dim // self.num_heads)
        attention_weights = torch.softmax(scores, dim=-1)
        context = torch.matmul(attention_weights, V)
        
        # Concatenate heads and project back
        context = context.transpose(1, 2).contiguous().view(batch_size, seq_len, -1)
        attention_output = self.output_projection(context)
        
        # Residual connection and layer norm
        output = self.layer_norm(x + self.dropout(attention_output))
        
        return output


class PricePredictionModel(nn.Module):
    """Advanced LSTM/GRU model with attention mechanisms for price prediction."""
    
    def __init__(self, config: ModelConfig):
        super().__init__()
        
        self.config = config
        self.hidden_dim = config.hidden_dim
        self.num_layers = config.num_layers
        self.output_dim = config.output_dim
        self.sequence_length = config.sequence_length
        
        # Choose the recurrent layer type
        if config.model_type.lower() == "lstm":
            self.rnn = nn.LSTM(
                input_size=config.input_features,
                hidden_size=config.hidden_dim,
                num_layers=config.num_layers,
                dropout=config.dropout if config.num_layers > 1 else 0,
                bidirectional=config.bidirectional,
                batch_first=True
            )
        elif config.model_type.lower() == "gru":
            self.rnn = nn.GRU(
                input_size=config.input_features,
                hidden_size=config.hidden_dim,
                num_layers=config.num_layers,
                dropout=config.dropout if config.num_layers > 1 else 0,
                bidirectional=config.bidirectional,
                batch_first=True
            )
        elif config.model_type.lower() == "bilstm":
            self.rnn = nn.LSTM(
                input_size=config.input_features,
                hidden_size=config.hidden_dim,
                num_layers=config.num_layers,
                dropout=config.dropout if config.num_layers > 1 else 0,
                bidirectional=True,
                batch_first=True
            )
        elif config.model_type.lower() == "attention":
            self.rnn = nn.LSTM(
                input_size=config.input_features,
                hidden_size=config.hidden_dim,
                num_layers=config.num_layers,
                dropout=config.dropout if config.num_layers > 1 else 0,
                bidirectional=config.bidirectional,
                batch_first=True
            )
        else:
            raise ValueError(f"Unsupported model type: {config.model_type}")
        
        # Calculate final hidden size considering bidirectional
        is_bidirectional = config.bidirectional or config.model_type.lower() == "bilstm"
        final_hidden_dim = config.hidden_dim * (2 if is_bidirectional else 1)
        
        # Attention mechanism
        if config.model_type.lower() == "attention":
            self.attention = AttentionLayer(
                input_dim=final_hidden_dim,
                attention_dim=config.attention_dim,
                num_heads=config.num_heads
            )
        else:
            self.attention = None
        
        # Multi-horizon prediction heads
        self.horizon_heads = nn.ModuleDict()
        for horizon in config.prediction_horizons:
            self.horizon_heads[str(horizon)] = nn.Sequential(
                nn.Linear(final_hidden_dim, final_hidden_dim // 2),
                nn.ReLU(),
                nn.Dropout(config.dropout),
                nn.Linear(final_hidden_dim // 2, config.output_dim)
            )
        
        # Uncertainty estimation heads for confidence intervals
        self.uncertainty_heads = nn.ModuleDict()
        for horizon in config.prediction_horizons:
            self.uncertainty_heads[str(horizon)] = nn.Sequential(
                nn.Linear(final_hidden_dim, final_hidden_dim // 2),
                nn.ReLU(),
                nn.Dropout(config.dropout),
                nn.Linear(final_hidden_dim // 2, 2)  # For mean and variance
            )
        
        # Feature importance layer
        self.feature_importance = nn.Linear(config.input_features, 1)
        
        # Initialize weights
        self._init_weights()
        
    def _init_weights(self):
        """Initialize model weights using Xavier initialization."""
        for name, param in self.rnn.named_parameters():
            if 'weight_ih' in name:
                nn.init.xavier_uniform_(param.data)
            elif 'weight_hh' in name:
                nn.init.orthogonal_(param.data)
            elif 'bias' in name:
                nn.init.constant_(param.data, 0)
        
        for module in self.horizon_heads.modules():
            if isinstance(module, nn.Linear):
                nn.init.xavier_uniform_(module.weight)
                nn.init.constant_(module.bias, 0)
                
        for module in self.uncertainty_heads.modules():
            if isinstance(module, nn.Linear):
                nn.init.xavier_uniform_(module.weight)
                nn.init.constant_(module.bias, 0)
    
    def forward(self, x: torch.Tensor, return_attention: bool = False) -> dict[str, torch.Tensor]:
        _batch_size, _seq_len, _features = x.size()
        
        # RNN forward pass
        rnn_out, hidden = self.rnn(x)
        
        # Apply attention if specified
        if self.attention is not None:
            attended_out = self.attention(rnn_out)
            final_hidden = attended_out[:, -1, :]  # Take last time step
        else:
            final_hidden = rnn_out[:, -1, :]  # Take last time step
        
        # Multi-horizon predictions
        predictions = {}
        uncertainties = {}
        
        for horizon in self.config.prediction_horizons:
            predictions[str(horizon)] = self.horizon_heads[str(horizon)](final_hidden)
            
            # Uncertainty estimation (aleatoric + epistemic)
            uncertainty_output = self.uncertainty_heads[str(horizon)](final_hidden)
            mean_pred = uncertainty_output[:, 0]
            log_var = uncertainty_output[:, 1]  # Use log-variance for numerical stability
            uncertainties[str(horizon)] = {
                'mean': mean_pred,
                'log_var': log_var,
                'std': torch.exp(0.5 * log_var)
            }
        
        # Feature importance scores
        feature_importance = torch.softmax(self.feature_importance(x).squeeze(-1), dim=-1)
        
        if return_attention and self.attention is not None:
            # Compute attention weights for visualization
            attention_weights = self.attention.get_attention_weights()
            return {
                'predictions': predictions,
                'uncertainties': uncertainties,
                'feature_importance': feature_importance,
                'attention_weights': attention_weights,
                'hidden_states': hidden
            }
        
        return {
            'predictions': predictions,
            'uncertainties': uncertainties,
            'feature_importance': feature_importance,
            'hidden_states': hidden
        }
    
    def get_model_parameters(self) -> int:
        """Get total number of model parameters."""
        return sum(p.numel() for p in self.parameters() if p.requires_grad)


class DataPreprocessor:
    """Handles data preprocessing and sequence creation for time series prediction."""
    
    def __init__(self, config: ModelConfig):
        self.config = config
        self.scaler = StandardScaler()
        self.feature_scaler = StandardScaler()
        self.target_scaler = MinMaxScaler()
        
    def prepare_sequences(self, data: np.ndarray, 
                         target_col: str = 'close',
                         feature_cols: list[str] | None = None,
                         split_idx: int | None = None) -> tuple[np.ndarray, np.ndarray]:
        """Create sequences for time series prediction.
        
        Args:
            split_idx: Row index at which to split train/test for scaler fitting.
                If provided, feature_scaler and target_scaler are fit ONLY on
                data[:split_idx] (train) and transformed on data[split_idx:]
                (test).  This eliminates look-ahead bias from the scaling step.
                If None, fit_transform is applied to the entire dataset (legacy
                behaviour — introduces look-ahead bias).
        """
        
        # Handle feature columns
        if feature_cols is None:
            # Use all numeric columns except timestamp and target
            numeric_cols = [col for col in data.columns if col != 'timestamp' and col != target_col]
            feature_cols = numeric_cols
        
        # Extract features and target
        features = data[feature_cols].values
        target = data[target_col].values
        
        # Scale features and target — fit ONLY on training portion to avoid
        # look-ahead bias when a split_idx is provided.
        if split_idx is not None and split_idx > 0:
            self.feature_scaler.fit(features[:split_idx])
            self.target_scaler.fit(target[:split_idx].reshape(-1, 1))
            features_scaled = self.feature_scaler.transform(features)
            target_scaled = self.target_scaler.transform(target.reshape(-1, 1)).flatten()
        else:
            features_scaled = self.feature_scaler.fit_transform(features)
            target_scaled = self.target_scaler.fit_transform(target.reshape(-1, 1)).flatten()
        
        # Create sequences
        X, y = [], []
        
        for i in range(self.config.sequence_length, len(data)):
            # Feature sequence
            X.append(features_scaled[i-self.config.sequence_length:i])
            
            # Multi-horizon targets
            targets = {}
            for horizon in self.config.prediction_horizons:
                if i + horizon <= len(data):
                    targets[str(horizon)] = target_scaled[i + horizon - 1]
                else:
                    # Pad with last value if not enough data
                    targets[str(horizon)] = target_scaled[-1]
            
            y.append(targets)
        
        return np.array(X), y
    
    def inverse_transform_target(self, scaled_values: np.ndarray) -> np.ndarray:
        """Inverse transform target values to original scale."""
        return self.target_scaler.inverse_transform(scaled_values.reshape(-1, 1)).flatten()
    
    def save_scalers(self, path: str):
        """Save fitted scalers."""
        scalers = {
            'feature_scaler': self.feature_scaler,
            'target_scaler': self.target_scaler
        }
        joblib.dump(scalers, path)
    
    def load_scalers(self, path: str):
        """Load fitted scalers."""
        scalers = joblib.load(path)
        self.feature_scaler = scalers['feature_scaler']
        self.target_scaler = scalers['target_scaler']


class EnsemblePredictor:
    """Ensemble predictor for robust price forecasting."""
    
    def __init__(self, models: list[PricePredictionModel], config: ModelConfig):
        self.models = models
        self.config = config
        
    def predict(self, x: torch.Tensor) -> dict[str, dict[str, np.ndarray]]:
        """Make ensemble predictions with uncertainty quantification."""
        
        all_predictions = defaultdict(list)
        all_uncertainties = defaultdict(lambda: defaultdict(list))
        
        # Collect predictions from all models
        for model in self.models:
            model.eval()
            with torch.no_grad():
                output = model(x)
                
                for horizon in self.config.prediction_horizons:
                    horizon_str = str(horizon)
                    prediction = output['predictions'][horizon_str].numpy()
                    uncertainty = output['uncertainties'][horizon_str]
                    
                    all_predictions[horizon_str].append(prediction)
                    
                    # Collect uncertainty components
                    all_uncertainties[horizon_str]['mean'].append(uncertainty['mean'].numpy())
                    all_uncertainties[horizon_str]['std'].append(uncertainty['std'].numpy())
        
        # Aggregate predictions
        ensemble_predictions = {}
        ensemble_uncertainties = {}
        
        for horizon in self.config.prediction_horizons:
            horizon_str = str(horizon)
            
            # Mean prediction across ensemble
            predictions_array = np.array(all_predictions[horizon_str])
            mean_pred = np.mean(predictions_array, axis=0)
            std_pred = np.std(predictions_array, axis=0)
            
            # Combine epistemic and aleatoric uncertainty
            aleatoric_std = np.mean(all_uncertainties[horizon_str]['std'], axis=0)
            total_std = np.sqrt(std_pred**2 + aleatoric_std**2)
            
            # Confidence intervals
            confidence_interval = self.config.confidence_interval
            1 - confidence_interval
            z_score = 1.96  # Approximation for 95% confidence interval
            
            lower_bound = mean_pred - z_score * total_std
            upper_bound = mean_pred + z_score * total_std
            
            ensemble_predictions[horizon_str] = mean_pred
            ensemble_uncertainties[horizon_str] = {
                'total_std': total_std,
                'epistemic_std': std_pred,
                'aleatoric_std': aleatoric_std,
                'confidence_interval': (lower_bound, upper_bound),
                'confidence_level': confidence_interval
            }
        
        return {
            'predictions': ensemble_predictions,
            'uncertainties': ensemble_uncertainties
        }


class ModelTrainer:
    """Comprehensive trainer for deep learning price prediction models."""
    
    def __init__(self, config: ModelConfig, model_dir: str = "models"):
        self.config = config
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize components
        self.preprocessor = DataPreprocessor(config)
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        
        # Training state
        self.current_model = None
        self.training_history = []
        self.performance_metrics = {}
        self.model_version = 0
        
        # Adaptive retraining state
        self.last_retrain_time = None
        self.performance_history = deque(maxlen=50)  # Keep last 50 performance metrics
        self.data_drift_detector = DataDriftDetector()
        
        # Memory management
        torch.cuda.empty_cache() if torch.cuda.is_available() else None
        
        logger.info(f"Initialized ModelTrainer with device: {self.device}")
        logger.info(f"Model directory: {self.model_dir}")
    
    def create_model(self, config: ModelConfig | None = None) -> PricePredictionModel:
        """Create a new model instance (optionally with an explicit config)."""
        model = PricePredictionModel(config or self.config)
        return model.to(self.device)
    
    def prepare_data(self, data: pd.DataFrame, 
                    target_col: str = 'close',
                    feature_cols: list[str] | None = None) -> tuple[DataLoader, DataLoader]:
        """Prepare data for training."""
        
        logger.info("Preparing data for training...")
        
        # Determine scaler split point BEFORE creating sequences so scalers
        # are fit only on the training portion (no look-ahead bias).
        train_row_count = int(len(data) * (1 - self.config.validation_split))
        
        # Create sequences — pass split_idx so scaler is fit on train data only
        X, y = self.preprocessor.prepare_sequences(
            data, target_col, feature_cols, split_idx=train_row_count
        )
        
        # Split into train/validation
        split_idx = int(len(X) * (1 - self.config.validation_split))
        
        X_train, X_val = X[:split_idx], X[split_idx:]
        y_train, y_val = y[:split_idx], y[split_idx:]
        
        # Convert to PyTorch tensors
        X_train_tensor = torch.FloatTensor(X_train).to(self.device)
        X_val_tensor = torch.FloatTensor(X_val).to(self.device)
        
        # Handle multi-horizon targets
        y_train_tensor = {}
        y_val_tensor = {}
        
        for horizon in self.config.prediction_horizons:
            horizon_str = str(horizon)
            y_train_tensor[horizon_str] = torch.FloatTensor([target[horizon_str] for target in y_train]).to(self.device)
            y_val_tensor[horizon_str] = torch.FloatTensor([target[horizon_str] for target in y_val]).to(self.device)
        
        # Create datasets
        train_dataset = TensorDataset(X_train_tensor, *y_train_tensor.values())
        val_dataset = TensorDataset(X_val_tensor, *y_val_tensor.values())
        
        # Create data loaders
        train_loader = DataLoader(
            train_dataset, 
            batch_size=self.config.batch_size, 
            shuffle=True,
            drop_last=True
        )
        
        val_loader = DataLoader(
            val_dataset, 
            batch_size=self.config.batch_size, 
            shuffle=False,
            drop_last=False
        )
        
        logger.info(f"Data prepared: {len(train_loader)} training batches, {len(val_loader)} validation batches")
        
        return train_loader, val_loader
    
    def train_single_model(self, train_loader: DataLoader, 
                          val_loader: DataLoader,
                          model: PricePredictionModel) -> TrainingMetrics:
        """Train a single model."""
        
        logger.info("Starting model training...")
        
        # Initialize training components
        optimizer = optim.Adam(
            model.parameters(), 
            lr=self.config.learning_rate,
            weight_decay=self.config.weight_decay
        )
        
        scheduler = optim.lr_scheduler.ReduceLROnPlateau(
            optimizer, 
            mode='min', 
            factor=0.5, 
            patience=5
        )
        
        criterion = nn.MSELoss()
        
        # Training tracking
        train_losses = []
        val_losses = []
        train_metrics_history = defaultdict(list)
        val_metrics_history = defaultdict(list)
        
        best_val_loss = float('inf')
        patience_counter = 0
        best_epoch = 0
        
        start_time = datetime.now()
        
        for epoch in range(self.config.num_epochs):
            # Training phase
            model.train()
            train_loss = 0.0
            train_samples = 0
            
            for batch_idx, batch in enumerate(train_loader):
                X_batch = batch[0]  # Features
                
                optimizer.zero_grad()
                
                # Forward pass
                output = model(X_batch)
                
                # Calculate loss for each prediction horizon
                total_loss = 0
                for i, horizon in enumerate(self.config.prediction_horizons):
                    horizon_str = str(horizon)
                    y_batch = batch[i + 1]  # Target for this horizon
                    pred = output['predictions'][horizon_str].squeeze()
                    
                    # MSE loss for regression
                    loss = criterion(pred, y_batch)
                    total_loss += loss
                
                # Backward pass
                total_loss.backward()
                
                # Gradient clipping
                if self.config.clip_grad_norm > 0:
                    torch.nn.utils.clip_grad_norm_(model.parameters(), self.config.clip_grad_norm)
                
                optimizer.step()
                
                train_loss += total_loss.item()
                train_samples += X_batch.size(0)
            
            avg_train_loss = train_loss / train_samples
            train_losses.append(avg_train_loss)
            
            # Validation phase
            model.eval()
            val_loss = 0.0
            val_samples = 0
            val_predictions = defaultdict(list)
            val_targets = defaultdict(list)
            
            with torch.no_grad():
                for batch in val_loader:
                    X_batch = batch[0]
                    output = model(X_batch)
                    
                    # Calculate validation loss
                    total_loss = 0
                    for i, horizon in enumerate(self.config.prediction_horizons):
                        horizon_str = str(horizon)
                        y_batch = batch[i + 1]
                        pred = output['predictions'][horizon_str].squeeze(-1)
                        loss = criterion(pred, y_batch)
                        total_loss += loss
                        
                        # Store for metrics
                        val_predictions[horizon_str].extend(pred.cpu().numpy())
                        val_targets[horizon_str].extend(y_batch.cpu().numpy())
                    
                    val_loss += total_loss.item()
                    val_samples += X_batch.size(0)
            
            avg_val_loss = val_loss / val_samples
            val_losses.append(avg_val_loss)
            
            # Calculate validation metrics
            val_metrics = {}
            
            for horizon in self.config.prediction_horizons:
                horizon_str = str(horizon)
                
                # Calculate metrics
                val_pred = np.array(val_predictions[horizon_str])
                val_target = np.array(val_targets[horizon_str])
                
                # Inverse transform for actual values
                val_pred_actual = self.preprocessor.inverse_transform_target(val_pred)
                val_target_actual = self.preprocessor.inverse_transform_target(val_target)
                
                val_mae = mean_absolute_error(val_target_actual, val_pred_actual)
                val_rmse = np.sqrt(mean_squared_error(val_target_actual, val_pred_actual))
                val_r2 = r2_score(val_target_actual, val_pred_actual)
                
                val_metrics[f'horizon_{horizon}_mae'] = val_mae
                val_metrics[f'horizon_{horizon}_rmse'] = val_rmse
                val_metrics[f'horizon_{horizon}_r2'] = val_r2
                
                val_metrics_history[f'horizon_{horizon}_mae'].append(val_mae)
                val_metrics_history[f'horizon_{horizon}_rmse'].append(val_rmse)
                val_metrics_history[f'horizon_{horizon}_r2'].append(val_r2)
            
            # Learning rate scheduling
            scheduler.step(avg_val_loss)
            
            # Early stopping check
            if avg_val_loss < best_val_loss - self.config.min_delta:
                best_val_loss = avg_val_loss
                best_epoch = epoch
                patience_counter = 0
                
                # Save best model checkpoint
                checkpoint_path = self.model_dir / "checkpoints" / f"best_model_epoch_{epoch}.pth"
                checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
                torch.save({
                    'epoch': epoch,
                    'model_state_dict': model.state_dict(),
                    'optimizer_state_dict': optimizer.state_dict(),
                    'val_loss': avg_val_loss,
                    'config': asdict(self.config)
                }, checkpoint_path)
                
            else:
                patience_counter += 1
            
            # Log progress
            if epoch % 10 == 0 or epoch == self.config.num_epochs - 1:
                logger.info(f"Epoch {epoch}/{self.config.num_epochs}")
                logger.info(f"  Train Loss: {avg_train_loss:.6f}")
                logger.info(f"  Val Loss: {avg_val_loss:.6f}")
                logger.info(f"  Best Val Loss: {best_val_loss:.6f} (epoch {best_epoch})")
                
                # Log validation metrics
                for horizon in self.config.prediction_horizons:
                    horizon_str = str(horizon)
                    mae_key = f'horizon_{horizon_str}_mae'
                    r2_key = f'horizon_{horizon_str}_r2'
                    if mae_key in val_metrics and r2_key in val_metrics:
                        logger.info(f"  Horizon {horizon}h - MAE: {val_metrics[mae_key]:.6f}, R²: {val_metrics[r2_key]:.4f}")
            
            # Early stopping
            if patience_counter >= self.config.patience:
                logger.info(f"Early stopping at epoch {epoch}")
                break
            
            # Memory cleanup
            if epoch % 10 == 0:
                gc.collect()
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
        
        # Load best model
        if best_epoch > 0:
            best_checkpoint_path = self.model_dir / "checkpoints" / f"best_model_epoch_{best_epoch}.pth"
            checkpoint = torch.load(best_checkpoint_path, map_location=self.device)
            model.load_state_dict(checkpoint['model_state_dict'])
        
        training_time = (datetime.now() - start_time).total_seconds()
        
        # Final metrics
        final_train_loss = train_losses[-1]
        final_val_loss = val_losses[-1]
        
        # Calculate final training metrics
        final_train_metrics = {}
        final_val_metrics = {}
        
        for horizon in self.config.prediction_horizons:
            final_val_metrics[f'horizon_{horizon}_mae'] = val_metrics_history[f'horizon_{horizon}_mae'][-1]
            final_val_metrics[f'horizon_{horizon}_rmse'] = val_metrics_history[f'horizon_{horizon}_rmse'][-1]
            final_val_metrics[f'horizon_{horizon}_r2'] = val_metrics_history[f'horizon_{horizon}_r2'][-1]
        
        return TrainingMetrics(
            train_loss=train_losses,
            val_loss=val_losses,
            train_metrics=train_metrics_history,
            val_metrics=val_metrics_history,
            final_train_loss=final_train_loss,
            final_val_loss=final_val_loss,
            final_train_metrics=final_train_metrics,
            final_val_metrics=final_val_metrics,
            training_time=training_time,
            epoch_completed=epoch + 1,
            best_epoch=best_epoch,
            early_stopped=patience_counter >= self.config.patience,
            model_params=model.get_model_parameters()
        )
    
    def train_ensemble(self, data: pd.DataFrame, 
                      target_col: str = 'close',
                      feature_cols: list[str] | None = None) -> dict[str, Any]:
        """Train an ensemble of models for robust prediction."""
        
        logger.info(f"Training ensemble of {self.config.ensemble_size} models...")
        
        # Prepare data
        train_loader, val_loader = self.prepare_data(data, target_col, feature_cols)
        
        # Train multiple models
        models = []
        training_metrics = []
        
        for i in range(self.config.ensemble_size):
            logger.info(f"Training model {i+1}/{self.config.ensemble_size}")
            
            # Create new model with slightly different initialization
            model = self.create_model()
            
            # Add small random perturbation to weights for diversity
            for param in model.parameters():
                if param.requires_grad:
                    param.data.add_(torch.randn_like(param.data) * 0.01)
            
            # Train model
            metrics = self.train_single_model(train_loader, val_loader, model)
            
            models.append(model)
            training_metrics.append(metrics)
            
            # Clear memory
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        
        # Create ensemble predictor
        ensemble_predictor = EnsemblePredictor(models, self.config)
        
        # Evaluate ensemble performance
        ensemble_performance = self.evaluate_ensemble(ensemble_predictor, val_loader)
        
        # Save ensemble
        ensemble_info = {
            'models': models,
            'predictor': ensemble_predictor,
            'training_metrics': training_metrics,
            'ensemble_performance': ensemble_performance,
            'config': asdict(self.config),
            'timestamp': datetime.now().isoformat(),
            'version': self.model_version
        }
        
        self.save_ensemble(ensemble_info)
        
        logger.info(f"Ensemble training completed. Average R² score: {np.mean([p.get('r2_score', 0) for p in ensemble_performance.values()]):.4f}")
        
        return ensemble_info
    
    def evaluate_ensemble(self, ensemble_predictor: EnsemblePredictor, 
                         data_loader: DataLoader) -> dict[str, dict[str, float]]:
        """Evaluate ensemble performance on validation data."""
        
        all_predictions = defaultdict(lambda: defaultdict(list))
        defaultdict(list)
        
        # Collect predictions from all models
        for batch in data_loader:
            X_batch = batch[0]
            output = ensemble_predictor.predict(X_batch)
            
            for horizon in self.config.prediction_horizons:
                horizon_str = str(horizon)
                predictions = output['predictions'][horizon_str]
                targets = batch[self.config.prediction_horizons.index(horizon) + 1]
                
                all_predictions[horizon_str]['predictions'].extend(predictions)
                all_predictions[horizon_str]['targets'].extend(targets.cpu().numpy())
        
        # Calculate metrics for each horizon
        performance = {}
        
        for horizon in self.config.prediction_horizons:
            horizon_str = str(horizon)
            
            predictions = np.array(all_predictions[horizon_str]['predictions'])
            targets = np.array(all_predictions[horizon_str]['targets'])
            
            # Inverse transform to actual values
            pred_actual = self.preprocessor.inverse_transform_target(predictions)
            target_actual = self.preprocessor.inverse_transform_target(targets)
            
            # Calculate metrics
            mae = mean_absolute_error(target_actual, pred_actual)
            rmse = np.sqrt(mean_squared_error(target_actual, pred_actual))
            r2 = r2_score(target_actual, pred_actual)
            mape = np.mean(np.abs((target_actual - pred_actual) / target_actual)) * 100
            
            performance[horizon_str] = {
                'mae': mae,
                'rmse': rmse,
                'r2_score': r2,
                'mape': mape
            }
        
        return performance
    
    def save_ensemble(self, ensemble_info: dict[str, Any]):
        """Save trained ensemble model."""
        
        self.model_version += 1
        version_dir = self.model_dir / f"version_{self.model_version}"
        version_dir.mkdir(exist_ok=True)
        
        # Save model weights
        models_dir = version_dir / "models"
        models_dir.mkdir(exist_ok=True)
        
        for i, model in enumerate(ensemble_info['models']):
            model_path = models_dir / f"model_{i}.pth"
            torch.save(model.state_dict(), model_path)
        
        # Save scalers
        scalers_dir = version_dir / "scalers"
        scalers_dir.mkdir(exist_ok=True)
        scalers_path = scalers_dir / "preprocessor.pkl"
        self.preprocessor.save_scalers(str(scalers_path))
        
        # Save metadata
        metadata = {
            'version': self.model_version,
            'timestamp': ensemble_info['timestamp'],
            'config': ensemble_info['config'],
            'performance': ensemble_info['ensemble_performance'],
            'training_time': np.mean([tm.training_time for tm in ensemble_info['training_metrics']]),
            'total_models': len(ensemble_info['models']),
            'model_params': ensemble_info['training_metrics'][0].model_params if ensemble_info['training_metrics'] else 0
        }
        
        metadata_path = version_dir / "metadata.json"
        with open(metadata_path, 'w') as f:
            json.dump(metadata, f, indent=2, cls=NumpyEncoder)
        
        # Save training history
        history_path = version_dir / "training_history.pkl"
        with open(history_path, 'wb') as f:
            pickle.dump(ensemble_info['training_metrics'], f)
        
        # Update model registry
        self.update_model_registry(metadata)

        # Save a fitted calibrator alongside the ensemble version (and at the
        # canonical data/models/calibration.pkl path when training into prod).
        try:
            cal_path = version_dir / "calibration.pkl"
            cal = ModelCalibrator.fit_from_feature_files(output_path=cal_path)
            if self.model_dir.resolve() == Path("models").resolve():
                cal.save(str(Path("data") / "models" / "calibration.pkl"))
        except Exception as e:
            logger.warning(f"Calibrator update skipped: {e}")

        logger.info(f"Ensemble saved to {version_dir}")
        
    def update_model_registry(self, metadata: dict[str, Any]):
        """Update model registry with new model information."""
        
        registry_path = self.model_dir / "model_registry.json"
        
        if registry_path.exists():
            with open(registry_path, 'r') as f:
                registry = json.load(f)
        else:
            registry = {'models': []}
        
        # Add new model entry
        model_entry = {
            'version': metadata['version'],
            'timestamp': metadata['timestamp'],
            'performance': metadata['performance'],
            'training_time': metadata['training_time'],
            'total_models': metadata['total_models'],
            'model_params': metadata['model_params'],
            'status': 'active'
        }
        
        registry['models'].append(model_entry)
        
        # Update best model tracking
        if len(registry['models']) > 1:
            # Calculate average R² score for the new model
            new_model_r2_scores = [perf['r2_score'] for perf in metadata['performance'].values()]
            new_model_avg_r2 = np.mean(new_model_r2_scores) if new_model_r2_scores else 0.0
            
            # Find best previous model
            best_previous_r2 = -float('inf')
            for model in registry['models'][:-1]:
                if model.get('performance'):
                    r2_scores = [perf['r2_score'] for perf in model['performance'].values()]
                    avg_r2 = np.mean(r2_scores) if r2_scores else -float('inf')
                    best_previous_r2 = max(best_previous_r2, avg_r2)
            
            # Set status based on comparison
            if new_model_avg_r2 >= best_previous_r2:
                model_entry['status'] = 'active'
            else:
                model_entry['status'] = 'archived'
        
        # Save updated registry
        with open(registry_path, 'w') as f:
            json.dump(registry, f, indent=2, cls=NumpyEncoder)
    
    def load_latest_model(self) -> tuple[EnsemblePredictor | None, dict[str, Any] | None]:
        """Load the latest trained ensemble model."""
        
        registry_path = self.model_dir / "model_registry.json"
        
        if not registry_path.exists():
            logger.warning("No model registry found. No models have been trained yet.")
            return None, None
        
        with open(registry_path, 'r') as f:
            registry = json.load(f)
        
        if not registry['models']:
            logger.warning("No models in registry.")
            return None, None
        
        # Get the latest model
        latest_version = max(model['version'] for model in registry['models'])
        latest_model_info = next(m for m in registry['models'] if m['version'] == latest_version)
        
        version_dir = self.model_dir / f"version_{latest_version}"

        # Load metadata BEFORE building the architecture: a freshly created
        # ModelTrainer uses config defaults (input_features=50, horizons
        # [1,4,24]), which do not match checkpoints trained on a different
        # feature count/horizon set. Use the architecture saved with the
        # model so load_state_dict does not fail after a restart.
        metadata_path = version_dir / "metadata.json"
        metadata: dict[str, Any] = {}
        if metadata_path.exists():
            with open(metadata_path, 'r') as f:
                metadata = json.load(f)
        saved_config = metadata.get('config') or {}

        model_config = self.config
        if saved_config:
            overrides = {
                name: saved_config[name]
                for name in (
                    'model_type', 'input_features', 'sequence_length',
                    'hidden_dim', 'num_layers', 'dropout', 'output_dim',
                    'bidirectional', 'attention_dim', 'num_heads',
                    'prediction_horizons',
                )
                if saved_config.get(name) is not None
            }
            model_config = replace(self.config, **overrides)
            # Keep the trainer in sync with what was actually loaded.
            for name, value in overrides.items():
                setattr(self.config, name, value)

        # Load models
        models = []
        models_dir = version_dir / "models"

        for i in range(latest_model_info['total_models']):
            model_path = models_dir / f"model_{i}.pth"
            model = self.create_model(model_config)
            model.load_state_dict(torch.load(model_path, map_location=self.device))
            models.append(model)

        # Load scalers
        scalers_path = version_dir / "scalers" / "preprocessor.pkl"
        self.preprocessor.load_scalers(str(scalers_path))

        # Create ensemble predictor
        ensemble_predictor = EnsemblePredictor(models, model_config)

        logger.info(f"Loaded model version {latest_version}")

        return ensemble_predictor, metadata
    
    def predict(self, data: pd.DataFrame, 
               target_col: str = 'close',
               feature_cols: list[str] | None = None) -> dict[str, Any]:
        """Make predictions using the latest trained model."""
        
        # Load latest model
        ensemble_predictor, metadata = self.load_latest_model()
        
        if ensemble_predictor is None:
            raise ValueError("No trained model found. Please train a model first.")
        
        # Prepare data
        X, _ = self.preprocessor.prepare_sequences(data, target_col, feature_cols)
        X_tensor = torch.FloatTensor(X).to(self.device)
        
        # Make predictions
        predictions = ensemble_predictor.predict(X_tensor)
        
        # Add metadata
        result = {
            'predictions': predictions,
            'model_version': metadata.get('version'),
            'prediction_timestamp': datetime.now().isoformat(),
            'data_shape': data.shape,
            'prediction_horizons': self.config.prediction_horizons
        }
        
        return result
    
    def should_retrain(self, recent_performance: dict[str, float]) -> tuple[bool, str]:
        """Determine if the model should be retrained based on performance degradation."""
        
        # Check time-based retraining
        if self.last_retrain_time is not None:
            hours_since_retrain = (datetime.now() - self.last_retrain_time).total_seconds() / 3600
            if hours_since_retrain < self.config.retrain_min_interval_hours:
                return False, f"Not enough time since last retrain ({hours_since_retrain:.1f}h)"
        
        # Check performance degradation
        if len(self.performance_history) > 0:
            recent_score = np.mean(list(recent_performance.values()))
            historical_scores = np.mean(list(score.values()) for score in self.performance_history)
            
            if recent_score < historical_scores * (1 - self.config.retrain_trigger_threshold):
                self.last_retrain_time = datetime.now()
                return True, f"Performance degraded by {((1 - recent_score/historical_scores) * 100):.1f}%"
        
        # Check data drift
        # This would require implementing data drift detection logic
        # For now, we'll return False
        
        return False, "No retraining needed"
    
    def retrain_model(self, data: pd.DataFrame, 
                     target_col: str = 'close',
                     feature_cols: list[str] | None = None,
                     force_retrain: bool = False) -> dict[str, Any]:
        """Retrain the model with new data."""
        
        if not force_retrain:
            # Check if retraining is needed
            recent_performance = self.get_recent_performance()
            should_retrain, reason = self.should_retrain(recent_performance)
            
            if not should_retrain:
                logger.info(f"Retraining not needed: {reason}")
                return None
        
        logger.info("Starting model retraining...")
        
        # Train new ensemble
        ensemble_info = self.train_ensemble(data, target_col, feature_cols)
        
        # Update performance history
        ensemble_performance = ensemble_info['ensemble_performance']
        self.performance_history.append(ensemble_performance)
        self.last_retrain_time = datetime.now()
        
        logger.info(f"Model retrained successfully. Performance: {ensemble_performance}")
        
        return ensemble_info
    
    def get_recent_performance(self) -> dict[str, float]:
        """Get recent model performance metrics."""
        
        ensemble_predictor, metadata = self.load_latest_model()
        
        if ensemble_predictor is None or metadata is None:
            return {}
        
        performance = {}
        for horizon in self.config.prediction_horizons:
            horizon_str = str(horizon)
            if horizon_str in metadata['performance']:
                performance[horizon_str] = metadata['performance'][horizon_str].get('r2_score', 0)
        
        return performance
    
    def cross_validate(self, data: pd.DataFrame, 
                      n_splits: int = 5,
                      target_col: str = 'close',
                      feature_cols: list[str] | None = None) -> dict[str, Any]:
        """Perform time series cross-validation."""
        
        logger.info(f"Starting {n_splits}-fold time series cross-validation...")
        
        # Prepare sequences
        X, y = self.preprocessor.prepare_sequences(data, target_col, feature_cols)
        
        # Initialize time series split
        tscv = TimeSeriesSplit(n_splits=n_splits)
        
        cv_results = {
            'fold_results': [],
            'overall_metrics': {}
        }
        
        for fold, (train_idx, val_idx) in enumerate(tscv.split(X)):
            logger.info(f"Processing fold {fold + 1}/{n_splits}")
            
            # Split data
            X_train, X_val = X[train_idx], X[val_idx]
            
            # Convert to tensors
            X_train_tensor = torch.FloatTensor(X_train).to(self.device)
            X_val_tensor = torch.FloatTensor(X_val).to(self.device)
            
            # Create simple model for CV (faster training)
            cv_config = ModelConfig(
                model_type=self.config.model_type,
                input_features=self.config.input_features,
                sequence_length=self.config.sequence_length,
                hidden_dim=self.config.hidden_dim // 2,  # Smaller for faster training
                num_layers=1,
                dropout=self.config.dropout,
                output_dim=self.config.output_dim,
                prediction_horizons=self.config.prediction_horizons[:1],  # Only first horizon for speed
                num_epochs=min(20, self.config.num_epochs // 5),  # Faster training
                batch_size=self.config.batch_size
            )
            
            cv_model = PricePredictionModel(cv_config).to(self.device)
            
            # Quick training
            optimizer = optim.Adam(cv_model.parameters(), lr=cv_config.learning_rate)
            criterion = nn.MSELoss()
            
            cv_model.train()
            for epoch in range(cv_config.num_epochs):
                optimizer.zero_grad()
                output = cv_model(X_train_tensor)
                loss = criterion(output['predictions']['1'].squeeze(), torch.FloatTensor([y[i]['1'] for i in train_idx]).to(self.device))
                loss.backward()
                optimizer.step()
            
            # Validation
            cv_model.eval()
            with torch.no_grad():
                output = cv_model(X_val_tensor)
                predictions = output['predictions']['1'].cpu().numpy()
                targets = np.array([y[i]['1'] for i in val_idx])
                
                # Inverse transform
                pred_actual = self.preprocessor.inverse_transform_target(predictions)
                target_actual = self.preprocessor.inverse_transform_target(targets)
                
                # Calculate metrics
                mae = mean_absolute_error(target_actual, pred_actual)
                rmse = np.sqrt(mean_squared_error(target_actual, pred_actual))
                r2 = r2_score(target_actual, pred_actual)
            
            cv_results['fold_results'].append({
                'fold': fold + 1,
                'mae': mae,
                'rmse': rmse,
                'r2_score': r2
            })
            
            logger.info(f"Fold {fold + 1} - MAE: {mae:.6f}, RMSE: {rmse:.6f}, R²: {r2:.4f}")
        
        # Calculate overall metrics
        mae_scores = [r['mae'] for r in cv_results['fold_results']]
        rmse_scores = [r['rmse'] for r in cv_results['fold_results']]
        r2_scores = [r['r2_score'] for r in cv_results['fold_results']]
        
        cv_results['overall_metrics'] = {
            'mean_mae': np.mean(mae_scores),
            'std_mae': np.std(mae_scores),
            'mean_rmse': np.mean(rmse_scores),
            'std_rmse': np.std(rmse_scores),
            'mean_r2': np.mean(r2_scores),
            'std_r2': np.std(r2_scores)
        }
        
        logger.info("Cross-validation completed:")
        logger.info(f"  Mean MAE: {cv_results['overall_metrics']['mean_mae']:.6f} ± {cv_results['overall_metrics']['std_mae']:.6f}")
        logger.info(f"  Mean RMSE: {cv_results['overall_metrics']['mean_rmse']:.6f} ± {cv_results['overall_metrics']['std_rmse']:.6f}")
        logger.info(f"  Mean R²: {cv_results['overall_metrics']['mean_r2']:.4f} ± {cv_results['overall_metrics']['std_r2']:.4f}")
        
        return cv_results


class DataDriftDetector:
    """Detect data drift in input features."""
    
    def __init__(self, drift_threshold: float = 0.1):
        self.drift_threshold = drift_threshold
        self.baseline_stats = {}
    
    def fit_baseline(self, data: pd.DataFrame):
        """Fit baseline statistics for drift detection."""
        numeric_cols = data.select_dtypes(include=[np.number]).columns
        
        for col in numeric_cols:
            self.baseline_stats[col] = {
                'mean': data[col].mean(),
                'std': data[col].std(),
                'skewness': data[col].skew(),
                'kurtosis': data[col].kurtosis()
            }
    
    def detect_drift(self, data: pd.DataFrame) -> dict[str, Any]:
        """Detect data drift compared to baseline."""
        
        drift_results = {
            'has_drift': False,
            'drifted_features': [],
            'drift_scores': {},
            'overall_drift_score': 0.0
        }
        
        total_drift_score = 0.0
        num_features = 0
        
        numeric_cols = data.select_dtypes(include=[np.number]).columns
        
        for col in numeric_cols:
            if col in self.baseline_stats:
                # Calculate drift using multiple statistical tests
                current_mean = data[col].mean()
                current_std = data[col].std()
                
                # Mean drift (normalized difference)
                mean_drift = abs(current_mean - self.baseline_stats[col]['mean']) / (self.baseline_stats[col]['std'] + 1e-8)
                
                # Standard deviation drift
                std_drift = abs(current_std - self.baseline_stats[col]['std']) / (self.baseline_stats[col]['std'] + 1e-8)
                
                # Combined drift score
                drift_score = (mean_drift + std_drift) / 2
                
                drift_results['drift_scores'][col] = drift_score
                
                if drift_score > self.drift_threshold:
                    drift_results['drifted_features'].append(col)
                    drift_results['has_drift'] = True
                
                total_drift_score += drift_score
                num_features += 1
        
        if num_features > 0:
            drift_results['overall_drift_score'] = total_drift_score / num_features
        
        return drift_results


class ModelCalibrator:
    """Calibrates continuous model scores into true probabilities using Platt Scaling (Logistic Regression)."""
    
    def __init__(self):
        self.model = LogisticRegression()
        self.is_fitted = False
        
    def fit(self, scores: np.ndarray, price_movements: np.ndarray):
        """
        Fit the logistic regression calibration model.
        
        Args:
            scores: continuous prediction scores from the ML model/feature pattern
            price_movements: binary target (1 for positive price movement, 0 for negative/zero)
        """
        X = np.array(scores).reshape(-1, 1)
        y = np.array(price_movements).astype(int)
        
        if len(np.unique(y)) < 2:
            logger.warning("Calibration target has only one class. Adding dummy classes to fit the calibrator.")
            X = np.concatenate([X, [[-1.0], [1.0]]], axis=0)
            y = np.concatenate([y, [0, 1]], axis=0)
            
        self.model.fit(X, y)
        self.is_fitted = True
        logger.info("ModelCalibrator successfully fitted.")
        
    def predict_probability(self, score: float) -> float:
        """
        Predict the calibrated probability for a given score.

        Args:
            score: continuous prediction score

        Returns:
            calibrated probability (float between 0 and 1)
        """
        if self is None or not getattr(self, 'is_fitted', False):
            # Unfitted calibrator: map the [-1, 1] score linearly to a [0, 1]
            # probability. A raw sigmoid would squash scores near 0 (e.g. 0.92
            # -> 0.72) and distort downstream confidence, so keep the scale.
            return float(max(0.0, min(1.0, (score + 1.0) / 2.0)))

        X = np.array([[score]])
        probs = self.model.predict_proba(X)
        return float(probs[0, 1])
        
    def save(self, filepath: str):
        """Save the calibrator model to disk."""
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        with open(filepath, 'wb') as f:
            pickle.dump(self, f)
        logger.info(f"ModelCalibrator saved to {filepath}")
        
    @classmethod
    def fit_from_feature_files(
        cls,
        features_dir: str | Path = "data/processed/features",
        output_path: str | Path = "data/models/calibration.pkl",
    ) -> 'ModelCalibrator':
        """Fit a calibrator from latest per-symbol feature CSVs and save it."""
        import glob as _glob

        scores: list[float] = []
        targets: list[int] = []
        pattern = str(Path(features_dir) / "features_*USDT_*.csv")
        files = sorted(_glob.glob(pattern))
        # Use latest file per symbol so samples aren't duplicated across dates.
        latest_by_symbol: dict[str, str] = {}
        for fpath in files:
            parts = Path(fpath).stem.split('_')
            if len(parts) >= 2:
                latest_by_symbol[parts[1]] = fpath

        for fpath in latest_by_symbol.values():
            try:
                df = pd.read_csv(fpath)
                if 'close' not in df.columns or len(df) < 10:
                    continue
                close = pd.to_numeric(df['close'], errors='coerce')
                next_up = (close.shift(-1) > close).astype(float)
                rsi = (
                    pd.to_numeric(df['rsi'], errors='coerce')
                    if 'rsi' in df.columns
                    else pd.Series(np.nan, index=df.index)
                )
                ma_cols = [c for c in ('ma_20', 'ma_50', 'sma_20', 'sma_50') if c in df.columns]
                for idx in range(1, len(df) - 1):
                    if pd.isna(next_up.iloc[idx]):
                        continue
                    score_sum = 0.0
                    feat_cnt = 0
                    rsi_val = rsi.iloc[idx]
                    if pd.notna(rsi_val):
                        score_sum += (50.0 - float(rsi_val)) / 50.0
                        feat_cnt += 1
                    for mc in ma_cols[:2]:
                        cur_v = pd.to_numeric(df[mc].iloc[idx], errors='coerce')
                        prev_v = pd.to_numeric(df[mc].iloc[idx - 1], errors='coerce')
                        if pd.notna(cur_v) and pd.notna(prev_v) and abs(float(prev_v)) > 1e-6:
                            trend = (float(cur_v) - float(prev_v)) / float(prev_v)
                            score_sum += float(np.tanh(trend * 20.0))
                            feat_cnt += 1
                    if feat_cnt > 0:
                        scores.append(float(np.clip(score_sum / feat_cnt, -1.0, 1.0)))
                        targets.append(int(next_up.iloc[idx]))
            except Exception as e:
                logger.warning(f"Skipping calibration file {fpath}: {e}")

        calibrator = cls()
        if len(scores) >= 20:
            calibrator.fit(np.array(scores), np.array(targets))
        else:
            logger.warning("Insufficient historical rows for calibration; saving default calibrator")
        calibrator.save(str(output_path))
        return calibrator

    @classmethod
    def load(cls, filepath: str) -> 'ModelCalibrator':
        """Load the calibrator model from disk."""
        if not os.path.exists(filepath):
            logger.warning(f"Calibrator file not found at {filepath}. Returning unfitted calibrator.")
            return cls()
        try:
            with open(filepath, 'rb') as f:
                calibrator = pickle.load(f)
            logger.info(f"ModelCalibrator loaded from {filepath}")
            return calibrator
        except Exception as e:
            logger.error(f"Failed to load ModelCalibrator: {e}. Returning unfitted calibrator.")
            return cls()


def main():
    """Main function for testing the ML trainer."""
    
    logger.info("Starting ML Trainer demonstration...")
    
    # Create sample data
    from feature_engineer import FeatureEngineer, create_sample_data
    
    logger.info("Creating sample data...")
    sample_data = create_sample_data('1h', 1000)
    
    # Create and process features
    fe = FeatureEngineer(output_dir="data/processed/features")
    processed_features = fe.process_dataset(sample_data, symbol="SAMPLE")
    
    logger.info(f"Generated {len(processed_features.columns)} features")
    
    # Initialize trainer with configuration
    config = ModelConfig(
        model_type="lstm",
        input_features=len([col for col in processed_features.columns if col not in ['timestamp', 'close']]),
        sequence_length=60,
        hidden_dim=128,
        num_layers=2,
        dropout=0.2,
        prediction_horizons=[1, 4, 24],
        ensemble_size=3,
        num_epochs=50,
        batch_size=32
    )
    
    logger.info(f"Model configuration: {config}")
    
    # Initialize trainer
    trainer = ModelTrainer(config, model_dir="models")
    
    # Train ensemble
    ensemble_info = trainer.train_ensemble(processed_features, target_col='close')
    
    logger.info("Training completed successfully!")
    logger.info(f"Ensemble performance: {ensemble_info['ensemble_performance']}")
    
    # Make predictions
    predictions = trainer.predict(processed_features.tail(100))
    logger.info(f"Prediction results: {predictions}")
    
    # Cross-validation
    cv_results = trainer.cross_validate(processed_features, n_splits=3)
    logger.info(f"Cross-validation results: {cv_results['overall_metrics']}")
    
    logger.info("ML Trainer demonstration completed!")


if __name__ == "__main__":
    main()