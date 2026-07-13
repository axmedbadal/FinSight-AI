#!/usr/bin/env python3
"""
Optimized ML Trainer for FinSight AI

Performance optimizations implemented:
1. Memory-efficient data loading and preprocessing
2. Mixed precision training for GPU acceleration
3. Gradient accumulation for larger effective batch sizes
4. Dynamic batch sizing based on available memory
5. Model checkpointing with compression
6. Parallel data loading with multiple workers
7. Distributed training support
8. Memory monitoring and cleanup

Author: FinSight AI Team
Date: 2025-11-06
Version: 2.0.0
"""

import os
import json
import pickle
import logging
import warnings
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Union, Any, Iterator
from dataclasses import dataclass, asdict
from collections import defaultdict, deque
import gc
import psutil
import threading
import time

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader, TensorDataset
from torch.cuda.amp import GradScaler, autocast
from torch.nn.parallel import DataParallel, DistributedDataParallel
from torch.utils.data.distributed import DistributedSampler
import torch.distributed as dist

from sklearn.preprocessing import StandardScaler, MinMaxScaler, RobustScaler
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.utils import check_random_state
import joblib

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class OptimizedTrainingConfig:
    """Optimized configuration for ML training"""
    # Architecture settings
    model_type: str = "lstm"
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
    
    # Optimized training settings
    batch_size: int = 32
    learning_rate: float = 0.001
    num_epochs: int = 100
    patience: int = 10
    min_delta: float = 0.0001
    validation_split: float = 0.2
    
    # Memory optimization
    use_mixed_precision: bool = True
    gradient_accumulation_steps: int = 4
    max_memory_fraction: float = 0.8
    enable_memory_mapping: bool = True
    chunk_size: int = 10000
    
    # Performance optimization
    num_workers: int = 4
    pin_memory: bool = True
    persistent_workers: bool = True
    prefetch_factor: int = 2
    
    # GPU optimization
    use_cuda: bool = True
    gpu_memory_growth: bool = True
    gpu_memory_fraction: float = 0.8
    
    # Optimization
    weight_decay: float = 1e-5
    clip_grad_norm: float = 1.0
    optimizer_type: str = "adamw"  # adam, adamw, sgd, rmsprop
    scheduler_type: str = "cosine"  # cosine, linear, exponential, plateau
    
    # Adaptive settings
    dynamic_batch_sizing: bool = True
    memory_monitoring: bool = True
    auto_cleanup: bool = True


class MemoryMonitor:
    """Monitor and manage GPU/CPU memory usage"""
    
    def __init__(self, config: OptimizedTrainingConfig):
        self.config = config
        self.memory_history = deque(maxlen=100)
        self.cleanup_threshold = 0.9
        self.gpu_available = torch.cuda.is_available()
        
        if self.gpu_available and config.gpu_memory_growth:
            torch.cuda.empty_cache()
            torch.cuda.set_per_process_memory_fraction(config.gpu_memory_fraction)
    
    def get_memory_stats(self) -> Dict[str, float]:
        """Get current memory statistics"""
        stats = {}
        
        # CPU memory
        cpu_percent = psutil.virtual_memory().percent
        cpu_available = psutil.virtual_memory().available / 1024 / 1024 / 1024  # GB
        
        stats['cpu_percent'] = cpu_percent
        stats['cpu_available_gb'] = cpu_available
        
        # GPU memory
        if self.gpu_available:
            gpu_allocated = torch.cuda.memory_allocated() / 1024 / 1024 / 1024  # GB
            gpu_cached = torch.cuda.memory_reserved() / 1024 / 1024 / 1024  # GB
            gpu_total = torch.cuda.get_device_properties(0).total_memory / 1024 / 1024 / 1024  # GB
            
            stats['gpu_allocated_gb'] = gpu_allocated
            stats['gpu_cached_gb'] = gpu_cached
            stats['gpu_total_gb'] = gpu_total
            stats['gpu_usage_percent'] = (gpu_allocated / gpu_total) * 100
            
        return stats
    
    def should_cleanup(self) -> bool:
        """Check if memory cleanup is needed"""
        stats = self.get_memory_stats()
        
        if stats['cpu_percent'] > 85:
            return True
        
        if self.gpu_available and stats.get('gpu_usage_percent', 0) > 90:
            return True
        
        return False
    
    def cleanup_memory(self):
        """Cleanup memory"""
        # Clear Python garbage collection
        collected = gc.collect()
        
        # Clear GPU cache if available
        if self.gpu_available:
            torch.cuda.empty_cache()
        
        if collected > 0:
            logger.debug(f"Garbage collection freed {collected} objects")
    
    def monitor_training(self, epoch: int, batch_idx: int, loss: float):
        """Monitor memory during training"""
        stats = self.get_memory_stats()
        self.memory_history.append((epoch, batch_idx, stats, loss))
        
        if self.should_cleanup():
            logger.warning("High memory usage detected, performing cleanup")
            self.cleanup_memory()


class OptimizedDataProcessor:
    """Memory-efficient data processing"""
    
    def __init__(self, config: OptimizedTrainingConfig):
        self.config = config
        self.scaler = None
        self.feature_stats = {}
        
    def prepare_data_streaming(self, data: pd.DataFrame, 
                             target_column: str = 'close',
                             feature_columns: List[str] = None) -> Iterator[Tuple[np.ndarray, np.ndarray]]:
        """Process data in streaming fashion for memory efficiency"""
        
        if feature_columns is None:
            feature_columns = [col for col in data.columns if col != target_column]
        
        # Calculate scaler on full data first
        self.scaler = RobustScaler()  # More robust to outliers
        features = data[feature_columns].values
        targets = data[target_column].values
        
        # Fit scaler
        self.scaler.fit(features)
        
        # Process in chunks
        chunk_size = self.config.chunk_size
        sequence_length = self.config.sequence_length
        
        for start_idx in range(0, len(data) - sequence_length, chunk_size):
            end_idx = min(start_idx + chunk_size + sequence_length, len(data))
            
            chunk_features = features[start_idx:end_idx]
            chunk_targets = targets[start_idx:end_idx]
            
            # Normalize chunk
            chunk_features_scaled = self.scaler.transform(chunk_features)
            
            # Create sequences
            X_chunk, y_chunk = self._create_sequences(
                chunk_features_scaled, chunk_targets, sequence_length
            )
            
            # Yield chunks to save memory
            yield X_chunk, y_chunk
            
            # Cleanup chunk data
            del chunk_features, chunk_targets, chunk_features_scaled
    
    def _create_sequences(self, features: np.ndarray, 
                         targets: np.ndarray, 
                         sequence_length: int) -> Tuple[np.ndarray, np.ndarray]:
        """Create sequences for time series modeling"""
        X, y = [], []
        
        for i in range(sequence_length, len(features)):
            X.append(features[i-sequence_length:i])
            y.append(targets[i])
        
        return np.array(X), np.array(y)


class OptimizedDataset(Dataset):
    """Memory-efficient dataset for PyTorch"""
    
    def __init__(self, features: np.ndarray, targets: np.ndarray, 
                 use_memory_mapping: bool = True):
        self.features = features
        self.targets = targets
        self.use_memory_mapping = use_memory_mapping
        
        if use_memory_mapping:
            self._setup_memory_mapping()
    
    def _setup_memory_mapping(self):
        """Setup memory mapping for large datasets"""
        try:
            # Create memory-mapped arrays
            self.features_memmap = np.memmap(
                'features_mapped.dat', dtype='float32', mode='w+',
                shape=self.features.shape
            )
            self.features_memmap[:] = self.features[:]
            
            self.targets_memmap = np.memmap(
                'targets_mapped.dat', dtype='float32', mode='w+',
                shape=self.targets.shape
            )
            self.targets_memmap[:] = self.targets[:]
            
            # Delete original arrays to free memory
            del self.features, self.targets
            
        except Exception as e:
            logger.warning(f"Memory mapping failed: {e}, using regular arrays")
            self.use_memory_mapping = False
    
    def __len__(self):
        if self.use_memory_mapping:
            return len(self.features_memmap)
        else:
            return len(self.features)
    
    def __getitem__(self, idx):
        if self.use_memory_mapping:
            features = torch.from_numpy(self.features_memmap[idx]).float()
            target = torch.from_numpy(self.targets_memmap[idx]).float()
        else:
            features = torch.from_numpy(self.features[idx]).float()
            target = torch.from_numpy(self.targets[idx]).float()
        
        return features, target


class OptimizedLSTMModel(nn.Module):
    """Optimized LSTM model with memory efficiency"""
    
    def __init__(self, config: OptimizedTrainingConfig, input_size: int = None):
        super().__init__()
        
        if input_size is None:
            input_size = config.input_features
        
        self.config = config
        self.hidden_dim = config.hidden_dim
        self.num_layers = config.num_layers
        self.output_dim = config.output_dim
        
        # LSTM layers with dropout
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=self.hidden_dim,
            num_layers=self.num_layers,
            dropout=config.dropout if self.num_layers > 1 else 0,
            bidirectional=config.bidirectional,
            batch_first=True
        )
        
        # Calculate final hidden size
        lstm_output_size = self.hidden_dim * (2 if config.bidirectional else 1)
        
        # Attention mechanism (optional)
        if config.model_type == "attention":
            self.attention = nn.MultiheadAttention(
                embed_dim=lstm_output_size,
                num_heads=config.num_heads,
                dropout=config.dropout,
                batch_first=True
            )
        
        # Fully connected layers
        layers = [
            nn.Linear(lstm_output_size, self.hidden_dim),
            nn.ReLU(),
            nn.Dropout(config.dropout),
            nn.Linear(self.hidden_dim, self.hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(config.dropout),
            nn.Linear(self.hidden_dim // 2, self.output_dim)
        ]
        
        self.fc = nn.Sequential(*layers)
        
        # Initialize weights
        self._init_weights()
    
    def _init_weights(self):
        """Initialize model weights"""
        for name, param in self.lstm.named_parameters():
            if 'weight_ih' in name:
                nn.init.xavier_uniform_(param.data)
            elif 'weight_hh' in name:
                nn.init.orthogonal_(param.data)
            elif 'bias' in name:
                param.data.fill_(0)
    
    def forward(self, x):
        # LSTM forward pass
        lstm_out, (hidden, cell) = self.lstm(x)
        
        # Apply attention if configured
        if self.config.model_type == "attention":
            lstm_out, _ = self.attention(lstm_out, lstm_out, lstm_out)
        
        # Use last time step output
        output = lstm_out[:, -1, :]
        
        # Final prediction
        output = self.fc(output)
        
        return output


class OptimizedTrainer:
    """Optimized trainer with memory management and performance features"""
    
    def __init__(self, config: OptimizedTrainingConfig):
        self.config = config
        self.device = self._setup_device()
        self.memory_monitor = MemoryMonitor(config)
        self.data_processor = OptimizedDataProcessor(config)
        
        # Training state
        self.current_epoch = 0
        self.best_loss = float('inf')
        self.patience_counter = 0
        self.scaler = None
        
        if config.use_mixed_precision:
            self.scaler = GradScaler()
        
        # Performance metrics
        self.training_history = []
        self.memory_history = []
        
        logger.info(f"Optimized trainer initialized on device: {self.device}")
    
    def _setup_device(self) -> torch.device:
        """Setup training device with optimization"""
        if self.config.use_cuda and torch.cuda.is_available():
            device = torch.device('cuda')
            
            # Configure GPU for optimal performance
            torch.backends.cudnn.benchmark = True
            torch.backends.cudnn.deterministic = False
            
            logger.info(f"Using GPU: {torch.cuda.get_device_name()}")
            logger.info(f"GPU Memory: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB")
            
        else:
            device = torch.device('cpu')
            logger.info("Using CPU for training")
        
        return device
    
    def create_optimizer(self, model: nn.Module) -> torch.optim.Optimizer:
        """Create optimized optimizer"""
        if self.config.optimizer_type == "adamw":
            optimizer = optim.AdamW(
                model.parameters(),
                lr=self.config.learning_rate,
                weight_decay=self.config.weight_decay
            )
        elif self.config.optimizer_type == "adam":
            optimizer = optim.Adam(
                model.parameters(),
                lr=self.config.learning_rate,
                weight_decay=self.config.weight_decay
            )
        elif self.config.optimizer_type == "rmsprop":
            optimizer = optim.RMSprop(
                model.parameters(),
                lr=self.config.learning_rate,
                weight_decay=self.config.weight_decay
            )
        else:
            optimizer = optim.SGD(
                model.parameters(),
                lr=self.config.learning_rate,
                momentum=0.9,
                weight_decay=self.config.weight_decay
            )
        
        return optimizer
    
    def create_scheduler(self, optimizer: torch.optim.Optimizer, 
                        num_epochs: int) -> optim.lr_scheduler._LRScheduler:
        """Create learning rate scheduler"""
        if self.config.scheduler_type == "cosine":
            scheduler = optim.lr_scheduler.CosineAnnealingLR(
                optimizer, T_max=num_epochs
            )
        elif self.config.scheduler_type == "linear":
            scheduler = optim.lr_scheduler.LinearLR(
                optimizer, start_factor=1.0, end_factor=0.1, total_iters=num_epochs
            )
        elif self.config.scheduler_type == "exponential":
            scheduler = optim.lr_scheduler.ExponentialLR(
                optimizer, gamma=0.95
            )
        else:
            scheduler = optim.lr_scheduler.ReduceLROnPlateau(
                optimizer, mode='min', factor=0.5, patience=5, verbose=True
            )
        
        return scheduler
    
    def train_model_optimized(self, 
                            data: pd.DataFrame,
                            model_save_path: str,
                            target_column: str = 'close',
                            feature_columns: List[str] = None) -> Dict[str, Any]:
        """Train model with optimizations"""
        
        logger.info("Starting optimized model training...")
        start_time = time.time()
        
        # Dynamic batch sizing based on available memory
        if self.config.dynamic_batch_sizing:
            self.config.batch_size = self._determine_optimal_batch_size()
            logger.info(f"Using dynamic batch size: {self.config.batch_size}")
        
        # Process data in streaming fashion
        data_stream = list(self.data_processor.prepare_data_streaming(
            data, target_column, feature_columns
        ))
        
        if not data_stream:
            raise ValueError("No training data available")
        
        # Combine all chunks for training
        all_X = np.concatenate([chunk[0] for chunk in data_stream])
        all_y = np.concatenate([chunk[1] for chunk in data_stream])
        
        logger.info(f"Training data shape: X={all_X.shape}, y={all_y.shape}")
        
        # Create datasets
        train_size = int(len(all_X) * (1 - self.config.validation_split))
        
        X_train = all_X[:train_size]
        y_train = all_y[:train_size]
        X_val = all_X[train_size:]
        y_val = all_y[train_size:]
        
        # Create optimized datasets
        train_dataset = OptimizedDataset(
            X_train, y_train, self.config.enable_memory_mapping
        )
        val_dataset = OptimizedDataset(
            X_val, y_val, self.config.enable_memory_mapping
        )
        
        # Create data loaders
        train_loader = self._create_optimized_dataloader(train_dataset, shuffle=True)
        val_loader = self._create_optimized_dataloader(val_dataset, shuffle=False)
        
        # Create model
        model = OptimizedLSTMModel(self.config, X_train.shape[2])
        model = model.to(self.device)
        
        # Multi-GPU support
        if torch.cuda.device_count() > 1:
            logger.info(f"Using {torch.cuda.device_count()} GPUs")
            model = DataParallel(model)
        
        # Create optimizer and scheduler
        optimizer = self.create_optimizer(model)
        scheduler = self.create_scheduler(optimizer, self.config.num_epochs)
        
        # Training loop
        training_results = self._training_loop(
            model, train_loader, val_loader, optimizer, scheduler
        )
        
        # Save model
        self._save_model(model, model_save_path, training_results)
        
        # Cleanup
        self.memory_monitor.cleanup_memory()
        
        training_time = time.time() - start_time
        training_results['training_time'] = training_time
        training_results['final_memory_stats'] = self.memory_monitor.get_memory_stats()
        
        logger.info(f"Training completed in {training_time:.2f} seconds")
        
        return training_results
    
    def _determine_optimal_batch_size(self) -> int:
        """Determine optimal batch size based on available memory"""
        stats = self.memory_monitor.get_memory_stats()
        
        # Get system memory in GB
        if stats['cpu_available_gb'] > 8:
            base_batch_size = 64
        elif stats['cpu_available_gb'] > 4:
            base_batch_size = 32
        else:
            base_batch_size = 16
        
        # Adjust for GPU memory if available
        if self.device.type == 'cuda' and 'gpu_total_gb' in stats:
            if stats['gpu_total_gb'] > 8:
                gpu_multiplier = 2
            elif stats['gpu_total_gb'] > 4:
                gpu_multiplier = 1.5
            else:
                gpu_multiplier = 1
            
            return min(int(base_batch_size * gpu_multiplier), 128)
        
        return base_batch_size
    
    def _create_optimized_dataloader(self, dataset: OptimizedDataset, shuffle: bool) -> DataLoader:
        """Create optimized data loader"""
        return DataLoader(
            dataset,
            batch_size=self.config.batch_size,
            shuffle=shuffle,
            num_workers=self.config.num_workers,
            pin_memory=self.config.pin_memory and self.device.type == 'cuda',
            persistent_workers=self.config.persistent_workers,
            prefetch_factor=self.config.prefetch_factor,
            drop_last=shuffle
        )
    
    def _training_loop(self, model: nn.Module, 
                      train_loader: DataLoader, 
                      val_loader: DataLoader,
                      optimizer: torch.optim.Optimizer,
                      scheduler: optim.lr_scheduler._LRScheduler) -> Dict[str, Any]:
        """Optimized training loop"""
        
        criterion = nn.MSELoss()
        results = {
            'train_losses': [],
            'val_losses': [],
            'metrics': [],
            'best_epoch': 0
        }
        
        for epoch in range(self.config.num_epochs):
            # Training phase
            train_loss = self._train_epoch(model, train_loader, optimizer, criterion)
            results['train_losses'].append(train_loss)
            
            # Validation phase
            val_loss, val_metrics = self._validate_epoch(model, val_loader, criterion)
            results['val_losses'].append(val_loss)
            results['metrics'].append(val_metrics)
            
            # Learning rate scheduling
            if isinstance(scheduler, optim.lr_scheduler._LRScheduler):
                scheduler.step()
            else:  # ReduceLROnPlateau
                scheduler.step(val_loss)
            
            # Memory monitoring
            self.memory_monitor.monitor_training(epoch, 0, train_loss)
            
            # Early stopping check
            if val_loss < self.best_loss - self.config.min_delta:
                self.best_loss = val_loss
                self.patience_counter = 0
                results['best_epoch'] = epoch
            else:
                self.patience_counter += 1
            
            # Log progress
            if epoch % 10 == 0 or epoch == self.config.num_epochs - 1:
                logger.info(
                    f"Epoch {epoch}/{self.config.num_epochs} - "
                    f"Train: {train_loss:.6f}, Val: {val_loss:.6f}, "
                    f"LR: {optimizer.param_groups[0]['lr']:.8f}"
                )
            
            # Early stopping
            if self.patience_counter >= self.config.patience:
                logger.info(f"Early stopping at epoch {epoch}")
                break
            
            self.current_epoch = epoch
        
        return results
    
    def _train_epoch(self, model: nn.Module, 
                    train_loader: DataLoader, 
                    optimizer: torch.optim.Optimizer,
                    criterion: nn.Module) -> float:
        """Train one epoch with optimizations"""
        model.train()
        total_loss = 0.0
        num_batches = 0
        
        for batch_idx, (X_batch, y_batch) in enumerate(train_loader):
            X_batch = X_batch.to(self.device, non_blocking=True)
            y_batch = y_batch.to(self.device, non_blocking=True)
            
            # Mixed precision training
            if self.config.use_mixed_precision:
                with autocast():
                    outputs = model(X_batch)
                    loss = criterion(outputs.squeeze(), y_batch.squeeze())
                
                # Scale loss and backward pass
                loss = loss / self.config.gradient_accumulation_steps
                self.scaler.scale(loss).backward()
                
                # Gradient accumulation
                if (batch_idx + 1) % self.config.gradient_accumulation_steps == 0:
                    self.scaler.step(optimizer)
                    self.scaler.update()
                    optimizer.zero_grad()
            else:
                outputs = model(X_batch)
                loss = criterion(outputs.squeeze(), y_batch.squeeze())
                
                loss.backward()
                
                # Gradient clipping
                if self.config.clip_grad_norm > 0:
                    torch.nn.utils.clip_grad_norm_(
                        model.parameters(), self.config.clip_grad_norm
                    )
                
                optimizer.step()
                optimizer.zero_grad()
            
            total_loss += loss.item() * self.config.gradient_accumulation_steps
            num_batches += 1
            
            # Memory cleanup if auto-cleanup is enabled
            if self.config.auto_cleanup and batch_idx % 100 == 0:
                self.memory_monitor.cleanup_memory()
        
        return total_loss / num_batches if num_batches > 0 else 0.0
    
    def _validate_epoch(self, model: nn.Module, 
                       val_loader: DataLoader, 
                       criterion: nn.Module) -> Tuple[float, Dict[str, float]]:
        """Validate one epoch"""
        model.eval()
        total_loss = 0.0
        predictions = []
        targets = []
        
        with torch.no_grad():
            for X_batch, y_batch in val_loader:
                X_batch = X_batch.to(self.device, non_blocking=True)
                y_batch = y_batch.to(self.device, non_blocking=True)
                
                outputs = model(X_batch)
                loss = criterion(outputs.squeeze(), y_batch.squeeze())
                
                total_loss += loss.item()
                predictions.append(outputs.cpu().numpy())
                targets.append(y_batch.cpu().numpy())
        
        # Calculate metrics
        all_predictions = np.concatenate(predictions).flatten()
        all_targets = np.concatenate(targets).flatten()
        
        metrics = {
            'mse': mean_squared_error(all_targets, all_predictions),
            'mae': mean_absolute_error(all_targets, all_predictions),
            'r2': r2_score(all_targets, all_predictions)
        }
        
        avg_loss = total_loss / len(val_loader)
        return avg_loss, metrics
    
    def _save_model(self, model: nn.Module, save_path: str, training_results: Dict[str, Any]):
        """Save optimized model"""
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        
        # Save model with compression
        torch.save({
            'model_state_dict': model.state_dict(),
            'config': asdict(self.config),
            'training_results': training_results,
            'scaler': self.data_processor.scaler,
            'feature_stats': self.data_processor.feature_stats
        }, save_path, pickle_protocol=pickle.HIGHEST_PROTOCOL)
        
        logger.info(f"Model saved to {save_path}")


# Factory function for creating optimized trainer
def create_optimized_trainer(model_type: str = "lstm", 
                           use_cuda: bool = True,
                           use_mixed_precision: bool = True,
                           memory_efficient: bool = True) -> OptimizedTrainer:
    """Factory function to create optimized trainer"""
    
    config = OptimizedTrainingConfig(
        model_type=model_type,
        use_cuda=use_cuda,
        use_mixed_precision=use_mixed_precision and use_cuda,
        enable_memory_mapping=memory_efficient,
        num_workers=min(8, os.cpu_count() or 4),
        pin_memory=use_cuda,
        persistent_workers=memory_efficient
    )
    
    return OptimizedTrainer(config)


if __name__ == "__main__":
    # Example usage
    import asyncio
    
    async def main():
        # Create sample data
        np.random.seed(42)
        dates = pd.date_range('2020-01-01', '2024-01-01', freq='H')
        n_samples = len(dates)
        
        data = pd.DataFrame({
            'timestamp': dates,
            'close': np.cumsum(np.random.randn(n_samples)) + 100,
            'volume': np.random.randint(1000, 10000, n_samples),
            'open': np.random.randn(n_samples) + 100,
            'high': np.random.randn(n_samples) + 105,
            'low': np.random.randn(n_samples) + 95
        })
        data.set_index('timestamp', inplace=True)
        
        # Create trainer
        trainer = create_optimized_trainer(
            model_type="lstm",
            use_cuda=torch.cuda.is_available(),
            use_mixed_precision=True,
            memory_efficient=True
        )
        
        # Train model
        results = trainer.train_model_optimized(
            data=data,
            model_save_path="/workspace/test_model.pth",
            target_column='close'
        )
        
        print("Training results:")
        print(f"  Best epoch: {results['best_epoch']}")
        print(f"  Training time: {results['training_time']:.2f}s")
        print(f"  Final metrics: {results['metrics'][-1] if results['metrics'] else 'N/A'}")
    
    asyncio.run(main())