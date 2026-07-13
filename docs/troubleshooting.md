# Troubleshooting Guide

Comprehensive troubleshooting guide for the FinSight AI Trading System.

## 📋 Table of Contents

- [Common Issues](#-common-issues)
- [Installation Problems](#-installation-problems)
- [Runtime Errors](#-runtime-errors)
- [API Issues](#-api-issues)
- [Database Problems](#-database-problems)
- [Model Training Issues](#-model-training-issues)
- [Performance Problems](#-performance-problems)
- [Network and Connectivity](#-network-and-connectivity)
- [Monitoring and Logging](#-monitoring-and-logging)
- [Data Quality Issues](#-data-quality-issues)
- [Configuration Problems](#-configuration-problems)
- [Security Issues](#-security-issues)
- [Mobile App Issues](#-mobile-app-issues)
- [Browser Extension Issues](#-browser-extension-issues)
- [Debugging Tools](#-debugging-tools)
- [Performance Diagnostics](#-performance-diagnostics)

## 🔧 Common Issues

### Quick Diagnostics

#### System Health Check
```bash
# Run comprehensive system check
python main.py --health-check --verbose

# Check component status
curl http://localhost:5000/api/monitoring/system/health

# View recent logs
tail -f logs/system.log | grep ERROR

# Check disk space
df -h

# Check memory usage
free -h

# Check running processes
ps aux | grep python
```

#### Basic Troubleshooting Commands
```bash
# Test basic functionality
python main.py --test

# Check Python environment
python --version
pip list | grep -E "(tensorflow|pandas|numpy)"

# Validate configuration
python -c "import json; json.load(open('config.json'))"

# Test database connectivity
python -c "import sqlite3; sqlite3.connect('data/monitoring.db').execute('SELECT 1').fetchone()"

# Check port availability
netstat -tulpn | grep -E "(5000|8080)"

# Test API endpoints
curl -f http://localhost:5000/health || echo "API server not responding"
```

## 🚀 Installation Problems

### Python Environment Issues

#### Problem: "Python version not supported"
```bash
# Check current Python version
python --version
# Should be 3.10 or higher

# Install Python 3.10 if needed
# Ubuntu/Debian:
sudo apt update
sudo apt install python3.10 python3.10-venv python3.10-dev

# macOS:
brew install python@3.10

# Windows: Download from python.org
```

**Solution:**
```bash
# Create new virtual environment with correct Python
python3.10 -m venv finsight_ai_env
source finsight_ai_env/bin/activate

# Verify Python version
python --version
```

#### Problem: "Permission denied" during installation
```bash
# Error: Could not install packages due to an OSError: [Errno 13] Permission denied
```

**Solutions:**
1. **Use user installation:**
   ```bash
   pip install --user -r requirements.txt
   ```

2. **Fix virtual environment permissions:**
   ```bash
   # Linux/macOS
   chmod -R 755 finsight_ai_env/
   
   # Recreate environment if needed
   rm -rf finsight_ai_env
   python3.10 -m venv finsight_ai_env
   source finsight_ai_env/bin/activate
   ```

3. **Use sudo (not recommended):**
   ```bash
   sudo pip install -r requirements.txt
   ```

#### Problem: "Virtual environment activation fails"
```bash
# Error: bash: finsight_ai_env/bin/activate: No such file or directory
```

**Solutions:**
1. **Check virtual environment creation:**
   ```bash
   ls -la finsight_ai_env/
   # Should see bin/activate
   
   # If missing, recreate
   rm -rf finsight_ai_env
   python3.10 -m venv finsight_ai_env
   ```

2. **Use absolute paths:**
   ```bash
   # Instead of relative path
   source $(pwd)/finsight_ai_env/bin/activate
   
   # Or navigate to directory first
   cd /path/to/project
   source finsight_ai_env/bin/activate
   ```

3. **Windows PowerShell:**
   ```powershell
   # Use proper command
   .\finsight_ai_env\Scripts\Activate.ps1
   
   # If execution policy error:
   Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
   ```

### Dependency Issues

#### Problem: "Package installation conflicts"
```bash
# Error: Could not find a version that satisfies the requirement
```

**Solutions:**
1. **Update pip and setuptools:**
   ```bash
   pip install --upgrade pip setuptools wheel
   ```

2. **Use specific versions:**
   ```bash
   # Install compatible versions
   pip install tensorflow==2.13.0
   pip install numpy==1.24.3
   pip install pandas==2.0.3
   ```

3. **Clear pip cache:**
   ```bash
   pip cache purge
   
   # Or use --no-cache-dir
   pip install --no-cache-dir -r requirements.txt
   ```

4. **Use conda for problematic packages:**
   ```bash
   # Install via conda when pip fails
   conda install numpy pandas matplotlib
   pip install tensorflow scikit-learn
   ```

#### Problem: "TensorFlow installation fails"
```bash
# Error: No matching distribution found for tensorflow
```

**Solutions:**
1. **Check Python version compatibility:**
   ```bash
   python --version
   # TensorFlow 2.13 requires Python 3.10-3.11
   ```

2. **Install CPU-only version:**
   ```bash
   pip install tensorflow-cpu
   ```

3. **Use specific platform wheels:**
   ```bash
   pip install https://storage.googleapis.com/tensorflow/mac/cpu/tensorflow-2.13.0-py3-none-any.whl
   ```

4. **Install from conda-forge:**
   ```bash
   conda install -c conda-forge tensorflow
   ```

#### Problem: "Plotly/Visualization issues"
```bash
# Error: ImportError: No module named '_tkinter'
```

**Solutions:**
1. **Install system dependencies:**
   ```bash
   # Ubuntu/Debian
   sudo apt-get install python3-tk
   
   # Or use conda
   conda install -c conda-forge plotly
   ```

2. **Use non-interactive backend:**
   ```python
   import matplotlib
   matplotlib.use('Agg')  # Use non-interactive backend
   import matplotlib.pyplot as plt
   ```

### Docker Installation Issues

#### Problem: "Docker build fails"
```bash
# Error: Could not find a version that satisfies the requirement
```

**Solutions:**
1. **Check Docker version:**
   ```bash
   docker --version
   # Should be 20.10 or higher
   ```

2. **Increase Docker resources:**
   ```json
   {
     "cpus": 4,
     "memory": 8192,
     "swap": 2048
   }
   ```

3. **Build with verbose output:**
   ```bash
   docker build --progress=plain --no-cache -t finsight-ai .
   ```

4. **Use multi-stage build:**
   ```dockerfile
   # Use specific Python version
   FROM python:3.10-slim as builder
   
   # Install build dependencies
   RUN apt-get update && apt-get install -y \
       gcc \
       g++ \
       && rm -rf /var/lib/apt/lists/*
   ```

#### Problem: "Container won't start"
```bash
# Error: Container exits immediately
```

**Solutions:**
1. **Check container logs:**
   ```bash
   docker logs finsight-ai-container
   
   # Run interactively to see errors
   docker run -it finsight-ai bash
   ```

2. **Fix file permissions:**
   ```bash
   # Ensure proper ownership
   sudo chown -R $USER:$USER .
   
   # Fix permissions
   chmod -R 755 .
   ```

3. **Check port conflicts:**
   ```bash
   # Ensure ports are available
   netstat -tulpn | grep -E "(5000|8080)"
   
   # Use different ports
   docker run -p 8080:5000 -p 8081:8080 finsight-ai
   ```

## ⚡ Runtime Errors

### Startup Issues

#### Problem: "Main module not found"
```bash
# Error: ModuleNotFoundError: No module named 'src'
```

**Solutions:**
1. **Check Python path:**
   ```bash
   export PYTHONPATH="${PYTHONPATH}:$(pwd)"
   python main.py
   ```

2. **Install package in development mode:**
   ```bash
   pip install -e .
   ```

3. **Fix import statements:**
   ```python
   # Use relative imports
   from .data_collector import DataCollector
   # Instead of absolute imports that might fail
   ```

#### Problem: "Configuration file not found"
```bash
# Error: FileNotFoundError: config.json
```

**Solutions:**
1. **Create configuration file:**
   ```bash
   cp config.json.example config.json
   ```

2. **Use default configuration:**
   ```bash
   python main.py --config default
   ```

3. **Check file permissions:**
   ```bash
   ls -la config.json
   chmod 644 config.json
   ```

#### Problem: "Database initialization fails"
```bash
# Error: sqlite3.OperationalError: no such table
```

**Solutions:**
1. **Initialize database:**
   ```bash
   python scripts/init_database.py
   ```

2. **Run migrations:**
   ```bash
   python scripts/migrate.py
   ```

3. **Fix permissions:**
   ```bash
   chmod 755 data/
   touch data/monitoring.db
   chmod 664 data/monitoring.db
   ```

### Component Initialization Issues

#### Problem: "Data collector fails to start"
```bash
# Error: ConnectionError: Failed to establish a new connection
```

**Solutions:**
1. **Check API keys:**
   ```bash
   # Verify API keys in config.json
   grep -n "api_key" config.json
   
   # Test API connectivity
   python -c "import requests; requests.get('https://api.binance.com/api/v3/ping').raise_for_status()"
   ```

2. **Check network connectivity:**
   ```bash
   # Test internet connection
   ping google.com
   
   # Test specific endpoints
   curl -I https://api.binance.com/api/v3/ping
   ```

3. **Adjust rate limits:**
   ```json
   {
     "data_collection": {
       "sources": {
         "binance": {
           "rate_limit": 600, // Reduce from 1200
           "timeout": 30
         }
       }
     }
   }
   ```

#### Problem: "ML trainer fails to load models"
```bash
# Error: OSError: SavedModel file does not exist
```

**Solutions:**
1. **Check model directory:**
   ```bash
   ls -la models/
   # Should contain model files
   ```

2. **Download pre-trained models:**
   ```bash
   python scripts/download_models.py
   ```

3. **Train new models:**
   ```bash
   python main.py --mode train --symbols AAPL
   ```

4. **Fix model path:**
   ```python
   # In ml_trainer.py
   model_path = "/workspace/models/lstm_model.h5"
   if os.path.exists(model_path):
       model = tf.keras.models.load_model(model_path)
   ```

#### Problem: "WebSocket connection fails"
```bash
# Error: WebSocket connection to 'ws://localhost:5000/ws' failed
```

**Solutions:**
1. **Start monitoring system:**
   ```bash
   python monitoring_system/start_monitoring.py
   ```

2. **Check port availability:**
   ```bash
   netstat -tulpn | grep 5000
   # Should show monitoring system listening
   ```

3. **Fix CORS settings:**
   ```python
   # In monitoring_api.py
   from fastapi.middleware.cors import CORSMiddleware
   
   app.add_middleware(
       CORSMiddleware,
       allow_origins=["*"],  # Or specific origins
       allow_credentials=True,
       allow_methods=["*"],
       allow_headers=["*"],
   )
   ```

## 🌐 API Issues

### Authentication Problems

#### Problem: "401 Unauthorized"
```json
{
  "success": false,
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Invalid or missing authentication token"
  }
}
```

**Solutions:**
1. **Check API key format:**
   ```bash
   # Ensure no extra spaces or characters
   export FINSIKHT_AI_API_KEY="your_api_key_here"
   
   # Test API key
   curl -H "Authorization: Bearer $FINSIKHT_AI_API_KEY" \
        https://api.finsight-ai.com/v1/portfolios
   ```

2. **Verify JWT token expiration:**
   ```python
   import jwt
   from datetime import datetime, timedelta
   
   # Decode token to check expiration
   try:
       decoded = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
       print("Token valid until:", datetime.fromtimestamp(decoded['exp']))
   except jwt.ExpiredSignatureError:
       print("Token has expired")
   ```

3. **Regenerate API key:**
   - Log into your account
   - Navigate to API Keys section
   - Generate new key
   - Update configuration

#### Problem: "403 Forbidden"
```json
{
  "success": false,
  "error": {
    "code": "FORBIDDEN",
    "message": "Insufficient permissions"
  }
}
```

**Solutions:**
1. **Check user permissions:**
   ```python
   # Get user permissions
   user = get_current_user()
   print("User permissions:", user.permissions)
   
   # Check required permission
   if not user.has_permission("trading"):
       raise HTTPException(status_code=403, detail="Trading permission required")
   ```

2. **Update user role:**
   - Contact administrator to update user permissions
   - Upgrade account tier if needed
   - Verify subscription status

### Request/Response Issues

#### Problem: "400 Bad Request"
```json
{
  "success": false,
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed",
    "details": {
      "field": "initial_capital",
      "constraint": "Must be positive"
    }
  }
}
```

**Solutions:**
1. **Validate request data:**
   ```python
   from pydantic import BaseModel, validator
   
   class CreatePortfolioRequest(BaseModel):
       name: str
       initial_capital: float
       
       @validator('initial_capital')
       def validate_capital(cls, v):
           if v <= 0:
               raise ValueError('Initial capital must be positive')
           return v
   
   # Use validation
   try:
       request = CreatePortfolioRequest(**request_data)
   except ValidationError as e:
       return {"error": "Invalid request data", "details": e.errors()}
   ```

2. **Check required fields:**
   ```bash
   # Missing required field example
   curl -X POST http://localhost:8080/v1/portfolios \
        -H "Content-Type: application/json" \
        -d '{"name": "Test"}'  # Missing initial_capital
   
   # Correct request
   curl -X POST http://localhost:8080/v1/portfolios \
        -H "Content-Type: application/json" \
        -d '{"name": "Test", "initial_capital": 10000}'
   ```

#### Problem: "429 Too Many Requests"
```json
{
  "success": false,
  "error": {
    "code": "RATE_LIMIT_EXCEEDED",
    "message": "API rate limit exceeded",
    "details": {
      "limit": 1000,
      "window": "1h",
      "retry_after": 3600
    }
  }
}
```

**Solutions:**
1. **Implement exponential backoff:**
   ```python
   import time
   import requests
   
   def api_request_with_backoff(url, max_retries=3):
       for attempt in range(max_retries):
           try:
               response = requests.get(url)
               if response.status_code == 429:
                   retry_after = int(response.headers.get('Retry-After', 60))
                   print(f"Rate limited. Retrying in {retry_after} seconds...")
                   time.sleep(retry_after * (2 ** attempt))  # Exponential backoff
                   continue
               return response
           except requests.RequestException as e:
               if attempt == max_retries - 1:
                   raise
               time.sleep(1 * (2 ** attempt))
   ```

2. **Check rate limit headers:**
   ```python
   response = requests.get("https://api.finsight-ai.com/v1/portfolios")
   limit = response.headers.get('X-RateLimit-Limit')
   remaining = response.headers.get('X-RateLimit-Remaining')
   reset = response.headers.get('X-RateLimit-Reset')
   
   print(f"Rate limit: {limit}, remaining: {remaining}, reset: {reset}")
   ```

### WebSocket Issues

#### Problem: "WebSocket connection failed"
```javascript
// Error: WebSocket connection to 'ws://localhost:8080/ws/v1' failed
```

**Solutions:**
1. **Check WebSocket endpoint:**
   ```javascript
   // Verify correct endpoint
   const ws = new WebSocket('ws://localhost:8080/ws/v1?token=YOUR_TOKEN');
   
   ws.onopen = () => {
     console.log('WebSocket connected');
   };
   
   ws.onerror = (error) => {
     console.error('WebSocket error:', error);
   };
   ```

2. **Handle connection failures:**
   ```javascript
   class WebSocketManager {
     constructor(url, token) {
       this.url = url;
       this.token = token;
       this.reconnectAttempts = 0;
       this.maxReconnectAttempts = 5;
     }
     
     connect() {
       const ws = new WebSocket(`${this.url}?token=${this.token}`);
       
       ws.onopen = () => {
         console.log('WebSocket connected');
         this.reconnectAttempts = 0;
       };
       
       ws.onclose = () => {
         console.log('WebSocket disconnected');
         this.attemptReconnect();
       };
       
       ws.onerror = (error) => {
         console.error('WebSocket error:', error);
       };
       
       this.ws = ws;
     }
     
     attemptReconnect() {
       if (this.reconnectAttempts < this.maxReconnectAttempts) {
         this.reconnectAttempts++;
         const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempts), 30000);
         console.log(`Reconnecting in ${delay}ms...`);
         setTimeout(() => this.connect(), delay);
       }
     }
   }
   ```

## 💾 Database Problems

### Connection Issues

#### Problem: "Database is locked"
```sql
-- Error: database is locked
```

**Solutions:**
1. **Check for active connections:**
   ```bash
   # List processes using the database
   lsof data/monitoring.db
   
   # Kill hanging connections if needed
   kill -9 <PID>
   ```

2. **Enable WAL mode for better concurrency:**
   ```python
   # In database initialization
   import sqlite3
   
   conn = sqlite3.connect('data/monitoring.db')
   conn.execute('PRAGMA journal_mode=WAL')
   conn.close()
   ```

3. **Add connection timeout:**
   ```python
   conn = sqlite3.connect('data/monitoring.db', timeout=30.0)
   ```

#### Problem: "Database schema errors"
```sql
-- Error: no such table: positions
```

**Solutions:**
1. **Run database migrations:**
   ```bash
   python scripts/migrate.py
   
   # Or initialize database
   python scripts/init_database.py
   ```

2. **Check migration status:**
   ```python
   # Check if migration table exists
   import sqlite3
   
   conn = sqlite3.connect('data/monitoring.db')
   cursor = conn.cursor()
   cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
   tables = cursor.fetchall()
   print("Available tables:", tables)
   ```

3. **Fix schema manually:**
   ```sql
   -- Create missing tables
   CREATE TABLE IF NOT EXISTS positions (
       id INTEGER PRIMARY KEY AUTOINCREMENT,
       portfolio_id INTEGER NOT NULL,
       symbol TEXT NOT NULL,
       quantity REAL NOT NULL,
       entry_price REAL NOT NULL,
       created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
   );
   ```

### Data Corruption Issues

#### Problem: "Database corruption detected"
```python
# Error: database disk image is malformed
```

**Solutions:**
1. **Check database integrity:**
   ```bash
   python -c "
   import sqlite3
   conn = sqlite3.connect('data/monitoring.db')
   cursor = conn.cursor()
   cursor.execute('PRAGMA integrity_check')
   result = cursor.fetchall()
   print('Integrity check:', result)
   conn.close()
   "
   ```

2. **Attempt repair:**
   ```bash
   # Backup corrupted database
   cp data/monitoring.db data/monitoring.db.backup
   
   # Attempt repair
   sqlite3 data/monitoring.db ".dump" | sqlite3 data/monitoring_repaired.db
   
   # Replace if successful
   mv data/monitoring_repaired.db data/monitoring.db
   ```

3. **Recreate database:**
   ```bash
   rm data/monitoring.db
   python scripts/init_database.py
   ```

### Performance Issues

#### Problem: "Slow database queries"
```sql
-- Query taking > 5 seconds
SELECT * FROM market_data WHERE symbol = 'AAPL' ORDER BY timestamp DESC LIMIT 1000;
```

**Solutions:**
1. **Add missing indexes:**
   ```sql
   -- Add index for common queries
   CREATE INDEX idx_market_data_symbol_timestamp 
   ON market_data(symbol, timestamp DESC);
   
   CREATE INDEX idx_positions_portfolio_status 
   ON positions(portfolio_id, status);
   
   CREATE INDEX idx_trades_timestamp 
   ON trades(timestamp DESC);
   ```

2. **Optimize queries:**
   ```sql
   -- Instead of SELECT *, specify needed columns
   SELECT symbol, timestamp, close, volume 
   FROM market_data 
   WHERE symbol = 'AAPL' 
   AND timestamp >= datetime('now', '-30 days')
   ORDER BY timestamp DESC 
   LIMIT 100;
   ```

3. **Use pagination:**
   ```python
   # Implement pagination for large datasets
   def get_paginated_data(page=1, page_size=50):
       offset = (page - 1) * page_size
       query = """
       SELECT * FROM market_data 
       WHERE symbol = ? 
       ORDER BY timestamp DESC 
       LIMIT ? OFFSET ?
       """
       return cursor.execute(query, [symbol, page_size, offset])
   ```

## 🤖 Model Training Issues

### Data Issues

#### Problem: "Insufficient training data"
```python
# Error: ValueError: Not enough data to train the model
```

**Solutions:**
1. **Check data availability:**
   ```python
   import pandas as pd
   
   # Check data length
   data = pd.read_csv('data/processed/AAPL_features.csv')
   print(f"Data length: {len(data)}")
   print(f"Date range: {data['timestamp'].min()} to {data['timestamp'].max()}")
   
   # Minimum data requirements
   min_samples = sequence_length * 10  # e.g., 60 * 10 = 600 samples
   if len(data) < min_samples:
       print(f"Need at least {min_samples} samples, have {len(data)}")
   ```

2. **Adjust model parameters:**
   ```python
   # Reduce sequence length for limited data
   config.sequence_length = min(30, len(data) // 10)
   config.prediction_horizon = min(12, len(data) // 50)
   ```

3. **Use data augmentation:**
   ```python
   def augment_data(data, target_length):
       """Augment data to meet minimum requirements."""
       current_length = len(data)
       
       if current_length < target_length:
           # Repeat data to reach target length
           repeat_factor = (target_length // current_length) + 1
           augmented_data = pd.concat([data] * repeat_factor)
           return augmented_data.head(target_length)
       
       return data
   ```

#### Problem: "Missing values in training data"
```python
# Error: ValueError: Input contains NaN, infinity or a value too large
```

**Solutions:**
1. **Handle missing values:**
   ```python
   import pandas as pd
   import numpy as np
   
   def clean_training_data(data):
       # Check for missing values
       print("Missing values per column:")
       print(data.isnull().sum())
       
       # Forward fill missing values
       data_filled = data.fillna(method='ffill')
       
       # Backward fill if still missing at start
       data_filled = data_filled.fillna(method='bfill')
       
       # Drop remaining rows with missing values
       data_clean = data_filled.dropna()
       
       # Check for infinite values
       inf_cols = np.isinf(data_clean.select_dtypes(include=[np.number])).any()
       if inf_cols.any():
           print("Infinite values found in columns:", inf_cols[inf_cols].index)
           # Replace infinite values
           data_clean = data_clean.replace([np.inf, -np.inf], np.nan)
           data_clean = data_clean.fillna(method='ffill')
       
       return data_clean
   ```

2. **Validate data before training:**
   ```python
   def validate_data_for_training(data):
       """Validate data quality for model training."""
       issues = []
       
       # Check for missing values
       if data.isnull().any().any():
           issues.append("Data contains missing values")
       
       # Check for infinite values
       if np.isinf(data.select_dtypes(include=[np.number])).any().any():
           issues.append("Data contains infinite values")
       
       # Check for zero variance
       numeric_cols = data.select_dtypes(include=[np.number])
       zero_var_cols = numeric_cols.columns[numeric_cols.var() == 0].tolist()
       if zero_var_cols:
           issues.append(f"Columns with zero variance: {zero_var_cols}")
       
       # Check data distribution
       for col in numeric_cols.columns:
           if data[col].nunique() < 10:  # Less than 10 unique values
               issues.append(f"Column {col} has low cardinality ({data[col].nunique()} unique values)")
       
       if issues:
           raise ValueError("Data validation failed:\n" + "\n".join(issues))
       
       return True
   ```

### Model Training Failures

#### Problem: "Out of memory during training"
```python
# Error: RuntimeError: CUDA out of memory
```

**Solutions:**
1. **Reduce batch size:**
   ```python
   # Reduce batch size
   config.batch_size = 16  # Instead of 32
   
   # Or use gradient accumulation
   batch_size = 16
   gradient_accumulation_steps = 2
   
   # Simulate larger batch size
   effective_batch_size = batch_size * gradient_accumulation_steps
   ```

2. **Use mixed precision training:**
   ```python
   from tensorflow.keras import mixed_precision
   
   # Enable mixed precision
   mixed_precision.set_global_policy('mixed_float16')
   
   model = create_model()
   model.compile(optimizer='adam', loss='sparse_categorical_crossentropy')
   ```

3. **Implement gradient checkpointing:**
   ```python
   # Save memory by not storing intermediate activations
   tf.config.optimizer.set_experimental_options({"memory_efficient_gradient": True})
   ```

4. **Reduce model complexity:**
   ```python
   # Use smaller model
   model = tf.keras.Sequential([
       tf.keras.layers.Dense(32, activation='relu'),  # Reduced from 64
       tf.keras.layers.Dropout(0.2),
       tf.keras.layers.Dense(16, activation='relu'),
       tf.keras.layers.Dense(1, activation='sigmoid')
   ])
   ```

#### Problem: "Training diverges"
```python
# Error: Loss becomes NaN or infinity
```

**Solutions:**
1. **Adjust learning rate:**
   ```python
   # Reduce learning rate
   optimizer = tf.keras.optimizers.Adam(learning_rate=0.0001)
   
   # Or use learning rate scheduler
   initial_lr = 0.001
   lr_schedule = tf.keras.optimizers.schedules.ExponentialDecay(
       initial_lr, decay_steps=10000, decay_rate=0.96, staircase=True
   )
   optimizer = tf.keras.optimizers.Adam(learning_rate=lr_schedule)
   ```

2. **Add gradient clipping:**
   ```python
   # Clip gradients to prevent explosion
   optimizer = tf.keras.optimizers.Adam(
       learning_rate=0.001,
       clipnorm=1.0  # Clip gradients
   )
   ```

3. **Normalize input data:**
   ```python
   from sklearn.preprocessing import StandardScaler
   
   scaler = StandardScaler()
   normalized_data = scaler.fit_transform(data)
   
   # For time series, fit scaler on training data only
   scaler = StandardScaler()
   train_scaled = scaler.fit_transform(train_data)
   test_scaled = scaler.transform(test_data)
   ```

4. **Add regularization:**
   ```python
   from tensorflow.keras import regularizers
   
   model = tf.keras.Sequential([
       tf.keras.layers.Dense(
           64, 
           activation='relu',
           kernel_regularizer=regularizers.l2(0.001)  # L2 regularization
       ),
       tf.keras.layers.Dropout(0.3),
       tf.keras.layers.Dense(32, activation='relu'),
       tf.keras.layers.Dropout(0.3),
       tf.keras.layers.Dense(1, activation='sigmoid')
   ])
   ```

### Model Evaluation Issues

#### Problem: "Poor model performance"
```python
# Training accuracy: 0.95, Validation accuracy: 0.55
```

**Solutions:**
1. **Detect overfitting:**
   ```python
   # Plot training history
   import matplotlib.pyplot as plt
   
   def plot_training_history(history):
       fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4))
       
       # Plot accuracy
       ax1.plot(history.history['accuracy'], label='Training Accuracy')
       ax1.plot(history.history['val_accuracy'], label='Validation Accuracy')
       ax1.set_title('Model Accuracy')
       ax1.set_xlabel('Epoch')
       ax1.set_ylabel('Accuracy')
       ax1.legend()
       
       # Plot loss
       ax2.plot(history.history['loss'], label='Training Loss')
       ax2.plot(history.history['val_loss'], label='Validation Loss')
       ax2.set_title('Model Loss')
       ax2.set_xlabel('Epoch')
       ax2.set_ylabel('Loss')
       ax2.legend()
       
       plt.tight_layout()
       plt.show()
   ```

2. **Implement early stopping:**
   ```python
   from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
   
   callbacks = [
       EarlyStopping(
           monitor='val_accuracy',
           patience=10,
           restore_best_weights=True
       ),
       ReduceLROnPlateau(
           monitor='val_loss',
           factor=0.5,
           patience=5,
           min_lr=0.00001
       )
   ]
   
   history = model.fit(
       X_train, y_train,
       validation_data=(X_val, y_val),
       epochs=100,
       batch_size=32,
       callbacks=callbacks
   )
   ```

3. **Feature engineering:**
   ```python
   # Add more meaningful features
   def add_technical_indicators(data):
       # Add moving averages
       data['sma_20'] = data['close'].rolling(window=20).mean()
       data['sma_50'] = data['close'].rolling(window=50).mean()
       
       # Add momentum indicators
       data['rsi'] = calculate_rsi(data['close'])
       data['macd'], data['macd_signal'] = calculate_macd(data['close'])
       
       # Add volatility
       data['volatility'] = data['close'].rolling(window=20).std()
       
       return data
   ```

4. **Cross-validation:**
   ```python
   from sklearn.model_selection import TimeSeriesSplit
   
   # Use time series cross-validation
   tscv = TimeSeriesSplit(n_splits=5)
   
   for train_index, val_index in tscv.split(X):
       X_train, X_val = X[train_index], X[val_index]
       y_train, y_val = y[train_index], y[val_index]
       
       # Train and evaluate model
       model = create_model()
       model.fit(X_train, y_train)
       val_score = model.evaluate(X_val, y_val)
   ```

## ⚡ Performance Problems

### Memory Issues

#### Problem: "High memory usage"
```bash
# System monitoring shows >80% memory usage
```

**Solutions:**
1. **Profile memory usage:**
   ```python
   import tracemalloc
   import psutil
   
   # Start memory tracing
   tracemalloc.start()
   
   # Run your code
   run_training_pipeline()
   
   # Get memory snapshot
   current, peak = tracemalloc.get_traced_memory()
   print(f"Current memory usage: {current / 1024 / 1024:.1f} MB")
   print(f"Peak memory usage: {peak / 1024 / 1024:.1f} MB")
   
   # Show top memory consuming lines
   snapshot = tracemalloc.take_snapshot()
   top_stats = snapshot.statistics('lineno')
   
   for stat in top_stats[:10]:
       print(stat)
   ```

2. **Implement data streaming:**
   ```python
   def stream_data_in_batches(file_path, batch_size=1000):
       """Process large files in batches to save memory."""
       chunk_iter = pd.read_csv(file_path, chunksize=batch_size)
       
       for chunk in chunk_iter:
           # Process chunk
           yield process_chunk(chunk)
           
           # Force garbage collection
           import gc
           gc.collect()
   ```

3. **Use memory-mapped arrays:**
   ```python
   import numpy as np
   
   # Use memory mapping for large arrays
   data = np.memmap('large_data.dat', dtype='float32', mode='r', shape=(1000000, 100))
   
   # Or create temporary memory-mapped file
   temp_file = np.lib.format.open_memmap(
       'temp_data.npy', 
       mode='w+', 
       dtype='float32', 
       shape=(1000000, 100)
   )
   ```

### CPU Performance Issues

#### Problem: "Slow processing"
```python
# Data processing taking >10 seconds for 10k records
```

**Solutions:**
1. **Use vectorized operations:**
   ```python
   import pandas as pd
   import numpy as np
   
   # Slow: row-by-row processing
   def slow_processing(df):
       result = []
       for idx, row in df.iterrows():
           if row['close'] > row['sma_20']:
               result.append('buy')
           else:
               result.append('sell')
       return result
   
   # Fast: vectorized operations
   def fast_processing(df):
       return np.where(df['close'] > df['sma_20'], 'buy', 'sell')
   ```

2. **Parallel processing:**
   ```python
   from concurrent.futures import ThreadPoolExecutor
   
   def parallel_processing(data_list, num_workers=4):
       """Process data in parallel."""
       with ThreadPoolExecutor(max_workers=num_workers) as executor:
           results = list(executor.map(process_single_item, data_list))
       return results
   ```

3. **Use optimized libraries:**
   ```python
   # Use Numba for numerical computations
   from numba import jit
   
   @jit(nopython=True)
   def fast_calculation(data):
       result = np.zeros(len(data))
       for i in range(len(data)):
           result[i] = data[i] * 2.0 + np.sqrt(data[i])
       return result
   ```

### I/O Performance Issues

#### Problem: "Slow file I/O"
```python
# Reading CSV files takes >30 seconds
```

**Solutions:**
1. **Use optimized file formats:**
   ```python
   # Use Parquet instead of CSV
   df.to_parquet('data.parquet', compression='snappy')
   df = pd.read_parquet('data.parquet')
   
   # Or use HDF5 for large datasets
   df.to_hdf('data.h5', key='data', mode='w')
   df = pd.read_hdf('data.h5', key='data')
   ```

2. **Implement chunked reading:**
   ```python
   # Read large CSV files in chunks
   chunk_size = 10000
   chunks = []
   
   for chunk in pd.read_csv('large_file.csv', chunksize=chunk_size):
       # Process chunk
       processed_chunk = process_chunk(chunk)
       chunks.append(processed_chunk)
   
   result = pd.concat(chunks, ignore_index=True)
   ```

3. **Use binary formats:**
   ```python
   # Serialize NumPy arrays to binary
   np.save('data.npy', array)
   loaded_array = np.load('data.npy')
   
   # Or use joblib for pandas DataFrames
   from joblib import dump, load
   
   dump(df, 'data.joblib')
   loaded_df = load('data.joblib')
   ```

## 🌐 Network and Connectivity

### API Connectivity Issues

#### Problem: "Connection timeout"
```python
# Error: requests.exceptions.ConnectTimeout
```

**Solutions:**
1. **Increase timeout:**
   ```python
   import requests
   
   # Set appropriate timeout
   response = requests.get(
       'https://api.binance.com/api/v3/ticker/price',
       timeout=(10, 30)  # (connect timeout, read timeout)
   )
   ```

2. **Implement retry logic:**
   ```python
   import time
   from requests.adapters import HTTPAdapter
   from requests.packages.urllib3.util.retry import Retry
   
   def create_session_with_retries():
       session = requests.Session()
       
       retry_strategy = Retry(
           total=3,
           status_forcelist=[429, 500, 502, 503, 504],
           backoff_factor=1,
           allowed_methods=["HEAD", "GET", "OPTIONS"]
       )
       
       adapter = HTTPAdapter(max_retries=retry_strategy)
       session.mount("http://", adapter)
       session.mount("https://", adapter)
       
       return session
   ```

3. **Check firewall settings:**
   ```bash
   # Test connectivity to specific hosts
   ping api.binance.com
   telnet api.binance.com 443
   
   # Check firewall rules
   sudo iptables -L
   
   # Test proxy settings
   curl -x proxy_server:port https://api.binance.com/api/v3/ping
   ```

#### Problem: "SSL certificate errors"
```python
# Error: SSL: CERTIFICATE_VERIFY_FAILED
```

**Solutions:**
1. **Update certificates:**
   ```bash
   # Update system certificates
   # Ubuntu/Debian
   sudo apt update && sudo apt install ca-certificates
   
   # macOS
   /Applications/Python\ 3.10/Install\ Certificates.command
   
   # Or use conda
   conda update certifi
   ```

2. **Handle SSL verification:**
   ```python
   import requests
   import urllib3
   
   # Disable SSL warnings if needed (not recommended for production)
   urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
   
   # Make request with SSL verification
   response = requests.get('https://api.binance.com/api/v3/ping', verify=True)
   ```

3. **Use custom CA bundle:**
   ```python
   # Specify custom CA bundle
   response = requests.get(
       'https://api.binance.com/api/v3/ping',
       verify='/path/to/custom-ca-bundle.crt'
   )
   ```

### WebSocket Connection Issues

#### Problem: "WebSocket handshake failed"
```javascript
// Error: WebSocket connection to 'wss://api.example.com/ws' failed
```

**Solutions:**
1. **Check WebSocket endpoint:**
   ```javascript
   // Verify correct WebSocket URL
   const ws = new WebSocket('wss://api.finsight-ai.com/ws/v1');
   
   // Check connection events
   ws.onopen = () => console.log('WebSocket opened');
   ws.onclose = (event) => console.log('WebSocket closed:', event.code, event.reason);
   ws.onerror = (error) => console.error('WebSocket error:', error);
   ```

2. **Handle proxy settings:**
   ```javascript
   // Configure WebSocket for proxy environments
   const ws = new WebSocket('wss://api.finsight-ai.com/ws/v1', {
     headers: {
       'User-Agent': 'Custom User Agent',
       'X-Forwarded-For': 'client-ip'
     }
   });
   ```

3. **Implement fallback:**
   ```javascript
   class RobustWebSocket {
     constructor(url, protocols) {
       this.url = url;
       this.protocols = protocols;
       this.ws = null;
       this.reconnectAttempts = 0;
       this.maxReconnectAttempts = 5;
     }
     
     connect() {
       try {
         this.ws = new WebSocket(this.url, this.protocols);
         this.setupEventHandlers();
       } catch (error) {
         console.error('WebSocket creation failed:', error);
         this.scheduleReconnect();
       }
     }
     
     setupEventHandlers() {
       this.ws.onopen = () => {
         console.log('WebSocket connected');
         this.reconnectAttempts = 0;
       };
       
       this.ws.onclose = (event) => {
         console.log('WebSocket disconnected:', event.code, event.reason);
         if (event.code !== 1000) { // Not a normal closure
           this.scheduleReconnect();
         }
       };
       
       this.ws.onerror = (error) => {
         console.error('WebSocket error:', error);
       };
     }
     
     scheduleReconnect() {
       if (this.reconnectAttempts < this.maxReconnectAttempts) {
         this.reconnectAttempts++;
         const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempts), 30000);
         console.log(`Reconnecting in ${delay}ms (attempt ${this.reconnectAttempts})`);
         setTimeout(() => this.connect(), delay);
       }
     }
   }
   ```

## 📊 Monitoring and Logging

### Log Analysis

#### Problem: "Too many log files"
```bash
# Directory listing shows 100+ log files
ls -la logs/
```

**Solutions:**
1. **Implement log rotation:**
   ```python
   import logging
   from logging.handlers import RotatingFileHandler
   
   # Configure log rotation
   handler = RotatingFileHandler(
       'logs/system.log',
       maxBytes=10*1024*1024,  # 10MB
       backupCount=5
   )
   
   logging.basicConfig(
       handlers=[handler],
       level=logging.INFO,
       format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
   )
   ```

2. **Set up log cleanup:**
   ```bash
   # Add to crontab
   # Remove log files older than 30 days
   0 2 * * * find /workspace/logs -name "*.log" -mtime +30 -delete
   ```

3. **Use structured logging:**
   ```python
   import json
   import logging
   
   class JSONFormatter(logging.Formatter):
       def format(self, record):
           log_entry = {
               'timestamp': self.formatTime(record, self.datefmt),
               'level': record.levelname,
               'logger': record.name,
               'message': record.getMessage(),
               'module': record.module,
               'function': record.funcName,
               'line': record.lineno
           }
           
           if record.exc_info:
               log_entry['exception'] = self.formatException(record.exc_info)
           
           return json.dumps(log_entry)
   
   # Configure JSON logging
   handler = logging.StreamHandler()
   handler.setFormatter(JSONFormatter())
   
   logger = logging.getLogger('finsight_ai')
   logger.addHandler(handler)
   ```

### Performance Monitoring

#### Problem: "Cannot identify performance bottlenecks"
```python
# Application running slowly but don't know why
```

**Solutions:**
1. **Use profiling tools:**
   ```python
   import cProfile
   import pstats
   from io import StringIO
   
   # Profile specific functions
   def profile_function():
       profiler = cProfile.Profile()
       profiler.enable()
       
       # Function to profile
       result = expensive_operation()
       
       profiler.disable()
       
       # Analyze results
       s = StringIO()
       ps = pstats.Stats(profiler, stream=s).sort_stats('cumulative')
       ps.print_stats(20)
       
       print(s.getvalue())
       return result
   ```

2. **Monitor system resources:**
   ```python
   import psutil
   import time
   
   def monitor_resources(duration=60, interval=5):
       """Monitor system resources for specified duration."""
       start_time = time.time()
       
       while time.time() - start_time < duration:
           cpu_percent = psutil.cpu_percent(interval=1)
           memory = psutil.virtual_memory()
           disk = psutil.disk_usage('/')
           
           print(f"CPU: {cpu_percent}%, Memory: {memory.percent}%, Disk: {disk.percent}%")
           
           if cpu_percent > 80 or memory.percent > 80:
               print("WARNING: High resource usage detected!")
           
           time.sleep(interval)
   ```

3. **Add custom metrics:**
   ```python
   import time
   from functools import wraps
   
   def timing_decorator(func):
       @wraps(func)
       def wrapper(*args, **kwargs):
           start_time = time.time()
           result = func(*args, **kwargs)
           end_time = time.time()
           
           execution_time = end_time - start_time
           print(f"{func.__name__} took {execution_time:.2f} seconds")
           
           # Log to monitoring system
           log_metric('function_execution_time', execution_time, {'function': func.__name__})
           
           return result
       return wrapper
   
   @timing_decorator
   def expensive_operation():
       # Your expensive code here
       time.sleep(2)
       return "completed"
   ```

## 📱 Mobile App Issues

### Build Issues

#### Problem: "React Native build fails"
```bash
# Error: Could not resolve project :app from :app
```

**Solutions:**
1. **Check React Native setup:**
   ```bash
   # Verify React Native CLI
   npx react-native --version
   
   # Check Node.js version
   node --version
   # Should be 14 or higher
   ```

2. **Clean build:**
   ```bash
   # iOS
   cd ios
   pod deintegrate
   rm -rf ~/Library/Caches/CocoaPods
   cd ..
   npx react-native run-ios
   
   # Android
   cd android
   ./gradlew clean
   cd ..
   npx react-native run-android
   ```

3. **Fix Android build issues:**
   ```bash
   # Update Android SDK
   export ANDROID_HOME=$HOME/Android/Sdk
   export PATH=$PATH:$ANDROID_HOME/emulator
   export PATH=$PATH:$ANDROID_HOME/tools
   export PATH=$PATH:$ANDROID_HOME/tools/bin
   export PATH=$PATH:$ANDROID_HOME/platform-tools
   
   # Clean Gradle
   cd android
   ./gradlew clean
   cd ..
   ```

### Runtime Issues

#### Problem: "App crashes on startup"
```javascript
// Red screen with error message
```

**Solutions:**
1. **Enable debugging:**
   ```javascript
   // Add error boundary
   class ErrorBoundary extends React.Component {
     constructor(props) {
       super(props);
       this.state = { hasError: false, error: null };
     }
     
     static getDerivedStateFromError(error) {
       return { hasError: true, error };
     }
     
     componentDidCatch(error, errorInfo) {
       console.error('App error:', error, errorInfo);
       // Send to crash reporting service
     }
     
     render() {
       if (this.state.hasError) {
         return (
           <View style={styles.errorContainer}>
             <Text>Something went wrong.</Text>
             <Text>Error: {this.state.error?.message}</Text>
             <Button title="Reload" onPress={() => this.setState({ hasError: false })} />
           </View>
         );
       }
       
       return this.props.children;
     }
   }
   ```

2. **Check API connectivity:**
   ```javascript
   // Test API connectivity
   const testApiConnection = async () => {
     try {
       const response = await fetch('https://api.finsight-ai.com/v1/health');
       const data = await response.json();
       console.log('API connection successful:', data);
     } catch (error) {
       console.error('API connection failed:', error);
     }
   };
   
   // Use in app initialization
   useEffect(() => {
     testApiConnection();
   }, []);
   ```

3. **Handle network errors:**
   ```javascript
   // Network status hook
   import { useNetInfo } from '@react-native-community/netinfo';
   
   const useNetworkStatus = () => {
     const netInfo = useNetInfo();
     
     useEffect(() => {
       if (netInfo.type === 'none') {
         Alert.alert(
           'No Internet Connection',
           'Please check your network connection and try again.'
         );
       }
     }, [netInfo.isConnected]);
     
     return netInfo;
   };
   ```

### Performance Issues

#### Problem: "App runs slowly"
```javascript
// Slow navigation, laggy animations
```

**Solutions:**
1. **Optimize rendering:**
   ```javascript
   // Use React.memo for expensive components
   const ExpensiveComponent = React.memo(({ data }) => {
     const processedData = useMemo(() => {
       return data.map(item => expensiveCalculation(item));
     }, [data]);
     
     return <FlatList data={processedData} renderItem={renderItem} />;
   });
   
   // Use useCallback for event handlers
   const handlePress = useCallback((item) => {
     navigation.navigate('Details', { item });
   }, [navigation]);
   ```

2. **Implement lazy loading:**
   ```javascript
   // Lazy load screens
   const DetailsScreen = lazy(() => import('./screens/DetailsScreen'));
   
   // Wrap in Suspense
   <Suspense fallback={<LoadingIndicator />}>
     <DetailsScreen />
   </Suspense>
   ```

3. **Optimize images:**
   ```javascript
   // Use optimized image loading
   <Image
     source={{ uri: imageUri }}
     style={styles.image}
     resizeMode="cover"
     // Add progressive loading
     onLoadStart={() => setLoading(true)}
     onLoad={() => setLoading(false)}
   />
   ```

## 🔌 Browser Extension Issues

### Installation Problems

#### Problem: "Extension won't load"
```javascript
// Error: Could not load extension from manifest
```

**Solutions:**
1. **Check manifest.json:**
   ```json
   {
     "manifest_version": 3,
     "name": "FinSight AI Browser Extension",
     "version": "1.0.0",
     "description": "Browser extension for FinSight AI",
     "permissions": [
       "activeTab",
       "storage",
       "tabs"
     ],
     "background": {
       "service_worker": "background.js"
     },
     "content_scripts": [
       {
         "matches": ["<all_urls>"],
         "js": ["content.js"]
       }
     ],
     "action": {
       "default_popup": "popup.html"
     }
   }
   ```

2. **Load unpacked extension:**
   ```bash
   # Chrome: chrome://extensions/ > Developer mode > Load unpacked
   # Firefox: about:debugging > This Firefox > Load Temporary Add-on
   ```

3. **Check for errors:**
   ```bash
   # Open Chrome DevTools > Extensions panel
   # Check background scripts console for errors
   ```

### Runtime Issues

#### Problem: "Content script not working"
```javascript
// Content script doesn't execute on page
```

**Solutions:**
1. **Check content script matches:**
   ```javascript
   // In content.js
   console.log('Content script loaded');
   
   // Check if script is running
   if (typeof chrome !== 'undefined' && chrome.runtime) {
     console.log('Extension context is valid');
   } else {
     console.log('Extension context is invalid - page refreshed');
   }
   ```

2. **Handle page navigation:**
   ```javascript
   // Listen for navigation in SPAs
   if (window.location.pathname.includes('dashboard')) {
     initializeDashboardFeatures();
   }
   
   // Observer for dynamic content
   const observer = new MutationObserver((mutations) => {
     mutations.forEach((mutation) => {
       if (mutation.type === 'childList') {
         // Check for specific elements
         const element = document.querySelector('.trading-widget');
         if (element) {
           initializeTradingWidget(element);
         }
       }
     });
   });
   
   observer.observe(document.body, {
     childList: true,
     subtree: true
   });
   ```

3. **Message passing:**
   ```javascript
   // Content script to background script
   chrome.runtime.sendMessage({
     type: 'TRADE_EXECUTED',
     data: { symbol: 'AAPL', price: 150.25 }
   });
   
   // Background script listener
   chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
     if (message.type === 'TRADE_EXECUTED') {
       console.log('Trade executed:', message.data);
       // Process trade data
     }
   });
   ```

## 🔍 Debugging Tools

### Python Debugging Tools

#### Interactive Debugging
```python
# Use ipdb for enhanced debugging
import ipdb

def debug_function(data):
    ipdb.set_trace()  # Set breakpoint
    
    # Debug code
    result = process_data(data)
    
    # Continue execution
    return result

# Post-mortem debugging
try:
    problematic_function()
except Exception as e:
    import ipdb
    ipdb.post_mortem()
```

#### Advanced Debugging
```python
# Use line_profiler for performance debugging
@profile
def performance_critical_function():
    # Function to profile
    pass

# Run with: kernprof -l -v script.py

# Use memory_profiler
from memory_profiler import profile, LineProfiler

@profile
def memory_intensive_function():
    large_list = [i for i in range(1000000)]
    return large_list

# Or use line-by-line profiling
lp = LineProfiler()
lp.add_function(memory_intensive_function)
lp.enable_by_count()

result = memory_intensive_function()
lp.print_stats()
```

### JavaScript Debugging

#### Browser DevTools
```javascript
// Use debugger statements
function debugFunction(data) {
    debugger; // Browser will pause here
  
    // Process data
    const result = data.map(item => item * 2);
    return result;
}

// Use console methods for debugging
console.log('Debug info:', data);
console.table(arrayData);
console.group('Processing steps');
console.log('Step 1: Validate data');
console.log('Step 2: Process data');
console.groupEnd();

// Use performance API
console.time('dataProcessing');
// ... processing code ...
console.timeEnd('dataProcessing');
```

#### React DevTools
```javascript
// Use React DevTools Profiler
// Install React Developer Tools browser extension

// Debug component rendering
const DebugComponent = ({ data }) => {
    // Use useEffect for debugging
    React.useEffect(() => {
        console.log('Component mounted/updated with:', data);
    }, [data]);
    
    // Use useRef for debugging
    const renderCount = React.useRef(0);
    renderCount.current++;
    
    console.log('Component render count:', renderCount.current);
    
    return <div>Component content</div>;
};

// Wrap components with error boundary
class ErrorBoundary extends React.Component {
    constructor(props) {
        super(props);
        this.state = { hasError: false, error: null };
    }
    
    static getDerivedStateFromError(error) {
        return { hasError: true, error };
    }
    
    componentDidCatch(error, errorInfo) {
        console.error('React error:', error, errorInfo);
        // Send to error tracking service
    }
    
    render() {
        if (this.state.hasError) {
            return (
                <div>
                    <h2>Something went wrong.</h2>
                    <details>{this.state.error?.toString()}</details>
                </div>
            );
        }
        
        return this.props.children;
    }
}
```

## 📈 Performance Diagnostics

### System Performance Analysis

#### CPU Performance
```bash
# Check CPU usage by process
top -p $(pgrep -f "python main.py")

# Detailed CPU analysis
perf top -p $(pgrep -f "python main.py")

# Check CPU temperature (Linux)
sensors

# CPU frequency scaling
cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
```

#### Memory Analysis
```bash
# Detailed memory usage
pmap -x $(pgrep -f "python main.py")

# Memory map
cat /proc/$(pgrep -f "python main.py")/smaps

# Check for memory leaks
valgrind --tool=memcheck python main.py
```

#### Disk I/O Analysis
```bash
# Monitor disk I/O
iotop -p $(pgrep -f "python main.py")

# Check disk usage
du -sh /workspace/data/*

# File system check
df -h
```

### Application Performance Monitoring

#### Custom Performance Metrics
```python
import time
import psutil
from functools import wraps

def performance_monitor(component_name):
    """Decorator to monitor component performance."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start_time = time.time()
            start_cpu = psutil.cpu_percent()
            
            try:
                result = func(*args, **kwargs)
                status = "success"
            except Exception as e:
                status = f"error: {str(e)}"
                raise
            finally:
                end_time = time.time()
                end_cpu = psutil.cpu_percent()
                
                execution_time = end_time - start_time
                cpu_usage = end_cpu - start_cpu
                
                # Log performance metrics
                logger.info(f"Performance: {component_name}.{func.__name__} - "
                          f"time={execution_time:.3f}s, "
                          f"cpu_delta={cpu_usage:.2f}%, "
                          f"status={status}")
                
                # Alert on slow operations
                if execution_time > 5.0:
                    logger.warning(f"Slow operation detected: {component_name}.{func.__name__} "
                                 f"took {execution_time:.3f}s")
            
            return result
        return wrapper
    return decorator

@performance_monitor("data_collector")
def collect_market_data(symbols):
    """Collect market data with performance monitoring."""
    # Implementation here
    pass
```

#### Database Performance Monitoring
```python
import time
from functools import wraps

def monitor_db_performance(func):
    """Monitor database operation performance."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        start_connections = get_active_connections()
        
        try:
            result = func(*args, **kwargs)
            status = "success"
        except Exception as e:
            status = f"error: {str(e)}"
            raise
        finally:
            end_time = time.time()
            end_connections = get_active_connections()
            
            execution_time = end_time - start_time
            connection_delta = end_connections - start_connections
            
            logger.info(f"DB Performance: {func.__name__} - "
                      f"time={execution_time:.3f}s, "
                      f"connections={connection_delta:+d}, "
                      f"status={status}")
            
            if execution_time > 2.0:
                logger.warning(f"Slow DB operation: {func.__name__} "
                             f"took {execution_time:.3f}s")
        
        return result
    return wrapper

@monitor_db_performance
def execute_query(query, params=None):
    """Execute database query with monitoring."""
    # Database operation here
    pass
```

#### API Performance Monitoring
```python
import time
import asyncio
from functools import wraps

def monitor_api_performance(func):
    """Monitor API endpoint performance."""
    @wraps(func)
    async def async_wrapper(*args, **kwargs):
        start_time = time.time()
        
        try:
            result = await func(*args, **kwargs)
            status = "success"
            status_code = getattr(result, 'status_code', 200)
        except Exception as e:
            status = f"error: {str(e)}"
            status_code = 500
            raise
        finally:
            end_time = time.time()
            execution_time = end_time - start_time
            
            logger.info(f"API Performance: {func.__name__} - "
                      f"time={execution_time:.3f}s, "
                      f"status_code={status_code}, "
                      f"status={status}")
            
            # Log slow API calls
            if execution_time > 1.0:
                logger.warning(f"Slow API response: {func.__name__} "
                             f"took {execution_time:.3f}s")
            
            # Log error rate
            if status_code >= 400:
                logger.error(f"API error: {func.__name__} "
                           f"returned {status_code}")
        
        return result
    
    return async_wrapper

@monitor_api_performance
async def get_portfolio_data(portfolio_id):
    """Get portfolio data with performance monitoring."""
    # API implementation here
    pass
```

This comprehensive troubleshooting guide covers the most common issues you might encounter while working with the FinSight AI Trading System. For issues not covered here, please check the logs, use the debugging tools mentioned, and refer to the specific component documentation.