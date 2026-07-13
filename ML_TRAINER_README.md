# ML Trainer for Deep Learning Price Prediction

A comprehensive deep learning framework for financial price prediction using LSTM/GRU networks with attention mechanisms, ensemble methods, and adaptive retraining capabilities.

## 🚀 Features

### Core Architecture
- **LSTM/GRU Neural Networks**: Advanced recurrent architectures for time series prediction
- **Bidirectional LSTM**: For trend analysis in both directions
- **Attention Mechanisms**: Multi-head attention for important feature weighting
- **Multi-horizon Forecasting**: Predict prices at 1h, 4h, 24h intervals
- **Uncertainty Estimation**: Confidence intervals for all predictions

### Training & Configuration
- **Configurable Architecture**: Customize layers, neurons, dropout rates
- **Early Stopping**: Prevent overfitting with patience-based stopping
- **Learning Rate Scheduling**: Adaptive learning rate optimization
- **Gradient Clipping**: Prevent exploding gradients
- **Batch Processing**: Efficient mini-batch training

### Model Management
- **Ensemble Methods**: Multiple models for robust prediction
- **Model Versioning**: Track different model versions
- **Experiment Tracking**: Log training metrics and performance
- **Model Checkpointing**: Save best models during training
- **Cross-validation**: Time series cross-validation for robust evaluation

### Prediction Capabilities
- **Multi-horizon Predictions**: 1h, 4h, 24h price forecasts
- **Confidence Intervals**: Statistical confidence bounds
- **Feature Importance**: Identify most influential features
- **Real-time Pipeline**: Stream prediction capabilities

### Adaptive Learning
- **Automatic Retraining**: Performance-triggered model updates
- **Data Drift Detection**: Monitor data distribution changes
- **Performance Degradation Alerts**: Automatic monitoring
- **Incremental Learning**: Continuous model improvement

## 📦 Installation

```bash
# Install required dependencies
pip install torch scikit-learn pandas numpy joblib

# For full functionality (optional)
pip install -r requirements.txt
```

## 🔧 Quick Start

### Basic Usage

```python
from ml_trainer import ModelConfig, ModelTrainer
from feature_engineer import FeatureEngineer

# 1. Configure model
config = ModelConfig(
    model_type="lstm",
    input_features=50,
    sequence_length=60,
    hidden_dim=128,
    prediction_horizons=[1, 4, 24],
    ensemble_size=3
)

# 2. Initialize trainer
trainer = ModelTrainer(config, model_dir="models")

# 3. Train ensemble
ensemble_info = trainer.train_ensemble(
    data=your_feature_data,
    target_col='close',
    feature_cols=['rsi', 'macd', 'volume']
)

# 4. Make predictions
predictions = trainer.predict(
    data=new_data,
    target_col='close',
    feature_cols=['rsi', 'macd', 'volume']
)
```

### Advanced Configuration

```python
# Custom model architecture
config = ModelConfig(
    model_type="attention",  # lstm, gru, bilstm, attention
    input_features=100,
    sequence_length=120,
    hidden_dim=256,
    num_layers=3,
    dropout=0.3,
    bidirectional=True,
    attention_dim=128,
    num_heads=16,
    prediction_horizons=[1, 6, 12, 24],
    ensemble_size=5,
    confidence_interval=0.95,
    
    # Training settings
    num_epochs=200,
    batch_size=64,
    learning_rate=0.0005,
    patience=15,
    min_delta=0.0001,
    
    # Adaptive retraining
    retrain_trigger_threshold=0.05,
    retrain_min_interval_hours=24,
    data_drift_threshold=0.1
)
```

## 📊 Model Architecture

### Core Components

1. **PricePredictionModel**: Main neural network class
   - LSTM/GRU layers with configurable architecture
   - Multi-head attention mechanism
   - Multi-horizon prediction heads
   - Uncertainty estimation modules

2. **DataPreprocessor**: Data preparation pipeline
   - Feature scaling and normalization
   - Sequence creation for time series
   - Multi-horizon target preparation

3. **EnsemblePredictor**: Robust prediction aggregation
   - Multiple model ensemble
   - Uncertainty quantification
   - Confidence interval calculation

4. **ModelTrainer**: Training orchestration
   - Model training and validation
   - Early stopping and checkpointing
   - Performance tracking
   - Adaptive retraining logic

### Prediction Horizons
- **1-hour**: Short-term price movements
- **4-hour**: Medium-term trends  
- **24-hour**: Long-term predictions
- **Custom**: Easily configurable horizons

## 🔄 Training Pipeline

### 1. Data Preparation
```python
# Feature engineering with technical indicators
from feature_engineer import FeatureEngineer

fe = FeatureEngineer()
features_df = fe.process_dataset(raw_data, symbol="BTC")
```

### 2. Model Training
```python
# Train ensemble of models
ensemble_info = trainer.train_ensemble(
    data=features_df,
    target_col='close'
)
```

### 3. Cross-Validation
```python
# Time series cross-validation
cv_results = trainer.cross_validate(
    data=features_df,
    n_splits=5
)
```

### 4. Prediction
```python
# Make predictions with confidence intervals
predictions = trainer.predict(data)

# Access results
for horizon in config.prediction_horizons:
    predictions_horizon = predictions['predictions'][str(horizon)]
    uncertainty = predictions['uncertainties'][str(horizon)]
    confidence_bounds = uncertainty['confidence_interval']
```

## 📈 Performance Metrics

The trainer tracks comprehensive metrics:

- **Regression Metrics**: MAE, RMSE, R², MAPE
- **Training Metrics**: Loss curves, learning rates
- **Validation Metrics**: Per-horizon performance
- **Ensemble Metrics**: Model diversity and consensus

## 🎯 Key Features

### Multi-horizon Forecasting
```python
# Predict multiple time horizons simultaneously
config.prediction_horizons = [1, 4, 24]  # 1h, 4h, 24h

# Predictions structure
predictions = {
    'predictions': {
        '1': np.array([...]),    # 1-hour predictions
        '4': np.array([...]),    # 4-hour predictions  
        '24': np.array([...])    # 24-hour predictions
    },
    'uncertainties': {
        '1': {'confidence_interval': (lower, upper), 'total_std': ...},
        '4': {'confidence_interval': (lower, upper), 'total_std': ...},
        '24': {'confidence_interval': (lower, upper), 'total_std': ...}
    }
}
```

### Attention Mechanisms
```python
# Model with attention for feature importance
config.model_type = "attention"

# Access attention weights (requires return_attention=True)
output = model(input_tensor, return_attention=True)
attention_weights = output['attention_weights']
feature_importance = output['feature_importance']
```

### Ensemble Methods
```python
# Ensemble prediction with uncertainty
ensemble_predictor = EnsemblePredictor(models, config)
ensemble_result = ensemble_predictor.predict(input_tensor)

# Uncertainty breakdown
uncertainty = ensemble_result['uncertainties']['1']
epistemic_std = uncertainty['epistemic_std']    # Model uncertainty
aleatoric_std = uncertainty['aleatoric_std']    # Data uncertainty
total_std = uncertainty['total_std']            # Combined uncertainty
```

### Adaptive Retraining
```python
# Check if retraining is needed
should_retrain, reason = trainer.should_retrain(recent_performance)

# Force retraining
ensemble_info = trainer.retrain_model(
    data=new_data,
    force_retrain=True
)
```

## 📁 File Structure

```
models/
├── version_1/
│   ├── models/
│   │   ├── model_0.pth
│   │   ├── model_1.pth
│   │   └── model_2.pth
│   ├── scalers/
│   │   └── preprocessor.pkl
│   ├── metadata.json
│   └── training_history.pkl
├── version_2/
│   └── ...
├── checkpoints/
│   └── best_model_epoch_*.pth
├── model_registry.json
└── history/
```

## 🔧 Configuration Options

### Model Architecture
| Parameter | Description | Default |
|-----------|-------------|---------|
| `model_type` | Neural network type | "lstm" |
| `input_features` | Number of input features | 50 |
| `sequence_length` | Time series sequence length | 60 |
| `hidden_dim` | Hidden layer dimensions | 128 |
| `num_layers` | Number of RNN layers | 2 |
| `dropout` | Dropout rate | 0.2 |
| `bidirectional` | Use bidirectional RNN | False |
| `attention_dim` | Attention layer dimension | 64 |
| `num_heads` | Number of attention heads | 8 |

### Training Parameters
| Parameter | Description | Default |
|-----------|-------------|---------|
| `num_epochs` | Maximum training epochs | 100 |
| `batch_size` | Training batch size | 32 |
| `learning_rate` | Initial learning rate | 0.001 |
| `patience` | Early stopping patience | 10 |
| `validation_split` | Validation data fraction | 0.2 |
| `weight_decay` | L2 regularization | 1e-5 |

### Prediction Settings
| Parameter | Description | Default |
|-----------|-------------|---------|
| `prediction_horizons` | Forecast horizons (hours) | [1, 4, 24] |
| `confidence_interval` | Confidence interval level | 0.95 |
| `ensemble_size` | Number of ensemble models | 5 |

### Adaptive Learning
| Parameter | Description | Default |
|-----------|-------------|---------|
| `retrain_trigger_threshold` | Performance degradation trigger | 0.05 |
| `retrain_min_interval_hours` | Minimum hours between retrains | 24 |
| `data_drift_threshold` | Data drift detection threshold | 0.1 |

## 🧪 Testing

Run comprehensive tests:

```bash
# Run all tests
python test_ml_trainer.py

# Run specific test categories
python -m unittest test_ml_trainer.TestModelConfig
python -m unittest test_ml_trainer.TestPricePredictionModel
python -m unittest test_ml_trainer.TestIntegration
```

## 📊 Example Output

```
INFO:__main__:Training ensemble of 3 models...
INFO:__main__:Data prepared: 23 training batches, 6 validation batches
INFO:__main__:Training model 1/3
INFO:__main__:Starting model training...
INFO:__main__:Epoch 0/50
INFO:__main__:  Train Loss: 0.001995
INFO:__main__:  Val Loss: 0.004996
INFO:__main__:  Best Val Loss: 0.004996 (epoch 0)
INFO:__main__:  Horizon 1h - MAE: 0.430443, R²: 0.7967
INFO:__main__:  Horizon 4h - MAE: 0.962646, R²: 0.1921
INFO:__main__:  Horizon 24h - MAE: 1.173311, R²: -0.7723
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## ⚡ Performance Tips

1. **GPU Acceleration**: Use CUDA for faster training
2. **Batch Size**: Adjust based on available memory
3. **Sequence Length**: Balance between context and memory usage
4. **Ensemble Size**: More models = better performance, slower inference
5. **Early Stopping**: Prevents overfitting and saves time

## 🐛 Troubleshooting

### Common Issues

**CUDA Out of Memory**
```python
# Reduce batch size or sequence length
config.batch_size = 16
config.sequence_length = 30
```

**Training Not Converging**
```python
# Adjust learning rate and architecture
config.learning_rate = 0.0001
config.hidden_dim = 64
```

**Poor Predictions**
```python
# Check feature quality and data preprocessing
# Increase ensemble size for robustness
config.ensemble_size = 7
```

## 📞 Support

For questions and support:
- Create an issue on GitHub
- Check the documentation
- Review the test examples

---

**Built with ❤️ for financial time series prediction**