# Developer Guide

Comprehensive guide for developers working on the FinSight AI Trading System.

## 📋 Table of Contents

- [Development Setup](#-development-setup)
- [Project Structure](#-project-structure)
- [Development Workflow](#-development-workflow)
- [Code Style Guidelines](#-code-style-guidelines)
- [Testing](#-testing)
- [Debugging](#-debugging)
- [Performance Optimization](#-performance-optimization)
- [API Development](#-api-development)
- [Database Development](#-database-development)
- [ML Model Development](#-ml-model-development)
- [Frontend Development](#-frontend-development)
- [Extension Development](#-extension-development)
- [Documentation](#-documentation)
- [Deployment](#-deployment)
- [Troubleshooting](#-troubleshooting)

## 🚀 Development Setup

### Prerequisites

- Python 3.10+
- Node.js 14+ (for frontend development)
- Git
- Docker & Docker Compose (optional)
- PostgreSQL (optional, SQLite for development)
- Redis (optional, for caching)

### Local Development Environment

#### 1. Clone Repository
```bash
git clone https://github.com/finsight-ai/trading-system.git
cd trading-system
```

#### 2. Python Environment Setup
```bash
# Create virtual environment
python -m venv dev_env

# Activate virtual environment
# Linux/macOS:
source dev_env/bin/activate

# Windows:
dev_env\Scripts\activate

# Install development dependencies
pip install -e .[dev]
```

#### 3. Install Pre-commit Hooks
```bash
# Install pre-commit
pip install pre-commit

# Install hooks
pre-commit install

# Run hooks on all files (optional)
pre-commit run --all-files
```

#### 4. Environment Configuration
```bash
# Create .env file
cp .env.example .env

# Edit with your configuration
vim .env
```

#### 5. Database Setup
```bash
# Initialize database
python scripts/init_database.py

# Run migrations
python scripts/migrate.py
```

#### 6. Start Development Servers
```bash
# Start all services
docker-compose -f docker-compose.dev.yml up -d

# Or start manually
python main.py --mode monitor --dev
python monitoring_system/start_monitoring.py
```

### IDE Configuration

#### VS Code Setup
Install recommended extensions:
```json
{
    "recommendations": [
        "ms-python.python",
        "ms-python.flake8",
        "ms-python.black-formatter",
        "ms-python.isort",
        "bradlc.vscode-tailwindcss",
        "esbenp.prettier-vscode",
        "ms-vscode.vscode-json"
    ]
}
```

Workspace settings (`.vscode/settings.json`):
```json
{
    "python.defaultInterpreterPath": "./dev_env/bin/python",
    "python.linting.enabled": true,
    "python.linting.flake8Enabled": true,
    "python.linting.pylintEnabled": false,
    "python.formatting.provider": "black",
    "python.formatting.blackArgs": ["--line-length=88"],
    "python.sortImports.args": ["--profile", "black"],
    "editor.formatOnSave": true,
    "editor.codeActionsOnSave": {
        "source.organizeImports": true
    },
    "files.exclude": {
        "**/__pycache__": true,
        "**/*.pyc": true,
        ".pytest_cache": true,
        ".mypy_cache": true
    }
}
```

#### PyCharm Configuration
1. Set Python interpreter to `./dev_env/bin/python`
2. Enable code inspections
3. Configure code style to match project standards
4. Set up test runner

## 📁 Project Structure

### Root Directory Structure
```
trading-system/
├── docs/                    # Documentation
├── src/                     # Source code (future structure)
├── tests/                   # Test files
├── scripts/                 # Utility scripts
├── docker/                  # Docker configurations
├── monitoring_system/       # Monitoring components
├── browser/                 # Browser extension
├── config/                  # Configuration files
├── data/                    # Data storage
├── logs/                    # Log files
├── models/                  # ML models
├── output/                  # Generated outputs
├── requirements.txt         # Production dependencies
├── requirements-dev.txt     # Development dependencies
├── setup.py                 # Package setup
├── pyproject.toml           # Python project config
├── docker-compose.yml       # Production Docker setup
├── docker-compose.dev.yml   # Development Docker setup
├── Dockerfile               # Production Docker image
├── Dockerfile.dev           # Development Docker image
└── .github/                 # GitHub workflows
```

### Source Code Organization

#### Core Modules
```
main.py                      # Main application entry
├── data_collector.py        # Data collection service
├── feature_engineer.py      # Feature engineering
├── ml_trainer.py           # ML model training
├── signal_generator.py     # Signal generation
├── risk_manager.py         # Risk management
├── backtester.py          # Backtesting engine
├── news_analyzer.py       # News sentiment analysis
├── adaptive_retraining.py  # Model retraining
└── logging_config.py      # Logging configuration
```

#### Monitoring System
```
monitoring_system/
├── monitoring_manager.py   # Main monitoring logic
├── monitoring_api.py      # REST API
├── dashboard.html         # Web dashboard
├── mobile_app/            # React Native app
├── requirements.txt       # Dependencies
└── start_monitoring.py    # Startup script
```

#### Browser Extension
```
browser/
├── global_browser.py      # Browser automation
└── browser_extension/     # Chrome extension
    ├── manifest.json
    ├── background.js
    ├── content.js
    └── injector.js
```

### Test Organization
```
tests/
├── unit/                   # Unit tests
│   ├── test_data_collector.py
│   ├── test_feature_engineer.py
│   └── test_ml_trainer.py
├── integration/            # Integration tests
│   ├── test_end_to_end.py
│   └── test_api_integration.py
├── performance/           # Performance tests
│   ├── test_model_inference.py
│   └── test_data_processing.py
├── fixtures/              # Test data
│   ├── sample_data.csv
│   └── mock_responses.json
└── conftest.py           # Test configuration
```

## 🔄 Development Workflow

### Git Workflow

#### Branch Strategy
- `main`: Production-ready code
- `develop`: Integration branch for features
- `feature/*`: New features
- `bugfix/*`: Bug fixes
- `hotfix/*`: Urgent production fixes
- `release/*`: Release preparation

#### Feature Development Workflow
```bash
# 1. Create feature branch
git checkout develop
git pull origin develop
git checkout -b feature/new-signal-algorithm

# 2. Develop feature
# ... make changes ...

# 3. Commit changes
git add .
git commit -m "feat: add new signal generation algorithm

- Implement momentum-based signal detection
- Add support for multi-timeframe analysis
- Include confidence scoring
- Add comprehensive tests"

# 4. Push and create PR
git push origin feature/new-signal-algorithm
# Create pull request on GitHub

# 5. Code review and merge
# After review, squash and merge to develop
```

### Development Process

#### 1. Planning
- Create issue/feature request
- Define requirements and acceptance criteria
- Estimate effort and complexity
- Assign to developer

#### 2. Implementation
- Follow coding standards
- Write tests first (TDD approach)
- Document code and APIs
- Handle edge cases and errors

#### 3. Testing
- Run unit tests
- Run integration tests
- Perform manual testing
- Check performance impact

#### 4. Code Review
- Submit pull request
- Address review comments
- Update tests if needed
- Merge after approval

#### 5. Deployment
- Update documentation
- Deploy to staging
- Run end-to-end tests
- Deploy to production

### Commit Message Guidelines

Use conventional commits format:

```
type(scope): description

[optional body]

[optional footer]
```

**Types:**
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `style`: Code style changes
- `refactor`: Code refactoring
- `test`: Test additions/modifications
- `chore`: Maintenance tasks

**Examples:**
```bash
feat(signal): add momentum-based signal detection

Implement new momentum indicator for signal generation with
multi-timeframe support and confidence scoring.

Closes #123
```

```bash
fix(data): resolve API rate limit handling

Improved rate limiting logic to prevent 429 errors and
added exponential backoff for failed requests.

Resolves #456
```

## 📝 Code Style Guidelines

### Python Code Style

#### PEP 8 Compliance
- Line length: 88 characters (Black default)
- Use 4 spaces for indentation
- Use meaningful variable names
- Follow naming conventions

#### Code Organization
```python
# Standard library imports
import os
import sys
from datetime import datetime
from typing import Dict, List, Optional

# Third-party imports
import pandas as pd
import numpy as np
import tensorflow as tf
from fastapi import FastAPI

# Local imports
from .base import BaseModel
from ..utils import helpers
from .config import Settings

# Constants (UPPER_CASE)
DEFAULT_TIMEOUT = 30
MAX_RETRIES = 3

class ExampleClass:
    """Class docstring following Google style.
    
    This is a comprehensive description of what the class does,
    including any important usage notes or limitations.
    
    Attributes:
        name: The name of the instance.
        config: Configuration dictionary.
        
    Example:
        >>> obj = ExampleClass("test", {"key": "value"})
        >>> obj.method()
        "expected_result"
    """
    
    def __init__(self, name: str, config: Dict[str, str]) -> None:
        """Initialize example class.
        
        Args:
            name: Name of the instance.
            config: Configuration dictionary.
            
        Raises:
            ValueError: If name is empty.
        """
        if not name:
            raise ValueError("Name cannot be empty")
            
        self.name = name
        self.config = config
        self._internal_state = {}
    
    def method(self) -> str:
        """Example method with proper documentation.
        
        Returns:
            Formatted string with instance name.
            
        Example:
            >>> obj = ExampleClass("test", {})
            >>> obj.method()
            'Hello, test!'
        """
        return f"Hello, {self.name}!"
    
    @property
    def is_valid(self) -> bool:
        """Check if instance is in valid state.
        
        Returns:
            True if instance is valid, False otherwise.
        """
        return bool(self.name and self.config)
    
    @staticmethod
    def utility_function(data: List[str]) -> Dict[str, int]:
        """Utility function for counting items.
        
        Args:
            data: List of strings to count.
            
        Returns:
            Dictionary with item counts.
        """
        return {item: data.count(item) for item in set(data)}
```

#### Import Organization
```python
# 1. Standard library
import os
import sys
from datetime import datetime
from typing import Dict, List, Optional, Union

# 2. Third-party packages
import pandas as pd
import numpy as np
import tensorflow as tf
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, validator

# 3. Local imports (relative)
from .base import BaseComponent
from ..utils.logger import get_logger
from ..config.settings import Settings

# 4. Local imports (absolute)
from finsight_ai.core.exceptions import ValidationError
from finsight_ai.utils.helpers import format_currency
```

#### Error Handling
```python
import logging
from typing import Optional

logger = logging.getLogger(__name__)

def process_data(data: Dict[str, str]) -> Optional[pd.DataFrame]:
    """Process input data into DataFrame.
    
    Args:
        data: Input data dictionary.
        
    Returns:
        Processed DataFrame or None if processing fails.
        
    Raises:
        ValueError: If data is invalid.
        ProcessingError: If processing fails unexpectedly.
    """
    if not data:
        logger.warning("Empty data provided")
        return None
    
    try:
        # Validate input data
        if "required_field" not in data:
            raise ValueError("Missing required field: 'required_field'")
        
        # Process data
        df = pd.DataFrame([data])
        
        # Log successful processing
        logger.info(f"Successfully processed {len(df)} records")
        
        return df
        
    except ValueError as e:
        logger.error(f"Validation error: {e}")
        raise
        
    except Exception as e:
        logger.error(f"Unexpected error during processing: {e}")
        raise ProcessingError(f"Failed to process data: {e}") from e
```

### JavaScript/TypeScript Code Style

#### ESLint Configuration
```json
{
    "extends": [
        "@typescript-eslint/recommended",
        "prettier"
    ],
    "rules": {
        "prefer-const": "error",
        "no-unused-vars": "error",
        "@typescript-eslint/explicit-function-return-type": "warn"
    }
}
```

#### React Component Style
```typescript
import React, { useState, useEffect, useCallback } from 'react';
import { Card, Button, Input } from '@/components/ui';
import { useMarketData } from '@/hooks/useMarketData';

interface Props {
  symbol: string;
  onSignalGenerated?: (signal: Signal) => void;
}

interface Signal {
  type: 'buy' | 'sell' | 'hold';
  strength: number;
  confidence: number;
  timestamp: Date;
}

export const SignalCard: React.FC<Props> = ({
  symbol,
  onSignalGenerated
}) => {
  const [loading, setLoading] = useState(false);
  const [signal, setSignal] = useState<Signal | null>(null);
  
  const { data: marketData } = useMarketData(symbol);
  
  const generateSignal = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetch(`/api/signals/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ symbol })
      });
      
      const result = await response.json();
      
      if (result.success) {
        setSignal(result.data);
        onSignalGenerated?.(result.data);
      }
    } catch (error) {
      console.error('Failed to generate signal:', error);
    } finally {
      setLoading(false);
    }
  }, [symbol, onSignalGenerated]);
  
  useEffect(() => {
    // Auto-generate signal when market data updates
    if (marketData) {
      generateSignal();
    }
  }, [marketData, generateSignal]);
  
  if (!signal && !loading) {
    return (
      <Card>
        <p>No signal available</p>
        <Button onClick={generateSignal} disabled={loading}>
          Generate Signal
        </Button>
      </Card>
    );
  }
  
  return (
    <Card className={`signal-card ${signal?.type || 'loading'}`}>
      <div className="signal-header">
        <h3>{symbol}</h3>
        <span className={`signal-type ${signal?.type}`}>
          {signal?.type?.toUpperCase()}
        </span>
      </div>
      
      <div className="signal-metrics">
        <div className="metric">
          <label>Strength</label>
          <span>{signal?.strength?.toFixed(2) || '...'}</span>
        </div>
        <div className="metric">
          <label>Confidence</label>
          <span>{signal?.confidence?.toFixed(2) || '...'}</span>
        </div>
      </div>
      
      <Button 
        onClick={generateSignal} 
        disabled={loading}
        className="refresh-button"
      >
        {loading ? 'Generating...' : 'Refresh Signal'}
      </Button>
    </Card>
  );
};

export default SignalCard;
```

## 🧪 Testing

### Test Structure

#### Unit Tests
```python
import pytest
import pandas as pd
from unittest.mock import Mock, patch
from src.data_collector import DataCollector

class TestDataCollector:
    """Test cases for DataCollector class."""
    
    @pytest.fixture
    def collector(self):
        """Create a DataCollector instance for testing."""
        return DataCollector(
            data_dir="./test_data",
            max_workers=2
        )
    
    @pytest.fixture
    def sample_market_data(self):
        """Create sample market data for testing."""
        return pd.DataFrame({
            'timestamp': pd.date_range('2024-01-01', periods=10, freq='H'),
            'symbol': ['AAPL'] * 10,
            'open': [150.0] * 10,
            'high': [155.0] * 10,
            'low': [149.0] * 10,
            'close': [152.0] * 10,
            'volume': [1000000] * 10
        })
    
    def test_initialization(self, collector):
        """Test proper initialization of DataCollector."""
        assert collector.data_dir == "./test_data"
        assert collector.max_workers == 2
        assert collector.logger is not None
    
    @patch('src.data_collector.requests.get')
    def test_fetch_market_data_success(self, mock_get, collector, sample_market_data):
        """Test successful market data fetching."""
        # Mock successful API response
        mock_response = Mock()
        mock_response.json.return_value = sample_market_data.to_dict('records')
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response
        
        # Test data fetching
        result = collector._fetch_market_data('AAPL', '1h')
        
        assert len(result) == 10
        assert all(result['symbol'] == 'AAPL')
        mock_get.assert_called_once()
    
    @patch('src.data_collector.requests.get')
    def test_fetch_market_data_api_error(self, mock_get, collector):
        """Test handling of API errors."""
        # Mock API error
        mock_response = Mock()
        mock_response.raise_for_status.side_effect = Exception("API Error")
        mock_get.return_value = mock_response
        
        # Test error handling
        with pytest.raises(Exception, match="API Error"):
            collector._fetch_market_data('INVALID', '1h')
    
    @pytest.mark.asyncio
    async def test_collect_symbol_data(self, collector, sample_market_data):
        """Test complete data collection process."""
        # Mock the internal fetch method
        with patch.object(collector, '_fetch_market_data', return_value=sample_market_data):
            # Test collection
            result = await collector.collect_symbol_data(
                symbol='AAPL',
                timeframes=['1h'],
                days=1
            )
            
            assert result is not None
            assert len(result) == 10
    
    def test_data_validation(self, collector, sample_market_data):
        """Test data validation logic."""
        # Valid data should pass
        assert collector._validate_data(sample_market_data) is True
        
        # Invalid data should fail
        invalid_data = sample_market_data.drop(columns=['close'])
        assert collector._validate_data(invalid_data) is False
    
    @pytest.mark.parametrize("symbol,timeframe,expected", [
        ("AAPL", "1h", True),
        ("GOOGL", "4h", True),
        ("INVALID", "1h", False),
        ("AAPL", "invalid", False),
    ])
    def test_symbol_validation(self, collector, symbol, timeframe, expected):
        """Test symbol and timeframe validation with parametrized inputs."""
        result = collector._validate_symbol_timeframe(symbol, timeframe)
        assert result == expected
```

#### Integration Tests
```python
import pytest
import asyncio
from fastapi.testclient import TestClient
from main import app
from tests.fixtures.sample_data import create_sample_portfolio

class TestAPIs:
    """Integration tests for API endpoints."""
    
    @pytest.fixture
    def client(self):
        """Create test client for FastAPI app."""
        return TestClient(app)
    
    @pytest.fixture
    def auth_headers(self):
        """Create authentication headers for testing."""
        return {"Authorization": "Bearer test-token"}
    
    def test_portfolio_creation(self, client, auth_headers):
        """Test portfolio creation endpoint."""
        portfolio_data = {
            "name": "Test Portfolio",
            "description": "Test description",
            "initial_capital": 100000
        }
        
        response = client.post(
            "/v1/portfolios",
            json=portfolio_data,
            headers=auth_headers
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert data["data"]["name"] == "Test Portfolio"
        assert data["data"]["initial_capital"] == 100000
    
    def test_get_portfolios(self, client, auth_headers):
        """Test get portfolios endpoint."""
        # Create a test portfolio first
        client.post("/v1/portfolios", json={
            "name": "Test Portfolio",
            "initial_capital": 50000
        }, headers=auth_headers)
        
        # Test retrieval
        response = client.get("/v1/portfolios", headers=auth_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert len(data["data"]["portfolios"]) > 0
    
    def test_signal_generation(self, client, auth_headers):
        """Test signal generation endpoint."""
        signal_request = {
            "symbol": "AAPL",
            "timeframe": "1h",
            "model_type": "lstm"
        }
        
        response = client.post(
            "/v1/signals/generate",
            json=signal_request,
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "signal" in data["data"]
        assert data["data"]["signal"]["symbol"] == "AAPL"
    
    @pytest.mark.asyncio
    async def test_websocket_connection(self):
        """Test WebSocket functionality."""
        from websockets import connect
        import json
        
        uri = "ws://localhost:8080/ws/v1"
        
        async with connect(uri) as websocket:
            # Subscribe to market data
            subscribe_message = {
                "action": "subscribe",
                "channel": "market_data",
                "symbol": "AAPL"
            }
            await websocket.send(json.dumps(subscribe_message))
            
            # Receive confirmation
            response = await websocket.recv()
            data = json.loads(response)
            assert data["type"] == "subscription_confirmed"
```

#### Performance Tests
```python
import pytest
import time
import asyncio
from concurrent.futures import ThreadPoolExecutor
from src.data_collector import DataCollector

class TestPerformance:
    """Performance and load tests."""
    
    @pytest.mark.performance
    def test_data_collection_performance(self):
        """Test data collection performance requirements."""
        collector = DataCollector(max_workers=4)
        
        symbols = ["AAPL", "GOOGL", "MSFT", "TSLA", "NVDA"]
        
        start_time = time.time()
        
        # Simulate data collection
        for symbol in symbols:
            # Mock data collection (would normally fetch from APIs)
            time.sleep(0.1)  # Simulate network delay
        
        end_time = time.time()
        
        # Assert performance requirements
        total_time = end_time - start_time
        assert total_time < 1.0  # Should complete in under 1 second
        
        # Test parallel processing
        start_time = time.time()
        
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [
                executor.submit(lambda s: time.sleep(0.1), symbol)
                for symbol in symbols
            ]
            for future in futures:
                future.result()
        
        parallel_time = time.time() - start_time
        assert parallel_time < 0.3  # Parallel should be much faster
    
    @pytest.mark.performance
    def test_model_inference_performance(self):
        """Test ML model inference performance."""
        from src.ml_trainer import MLTrainer
        
        trainer = MLTrainer()
        
        # Load or create a test model
        model = trainer.load_test_model()
        
        # Prepare test data
        test_data = trainer.generate_test_data(batch_size=32)
        
        # Measure inference time
        start_time = time.time()
        
        predictions = model.predict(test_data)
        
        end_time = time.time()
        inference_time = end_time - start_time
        
        # Assert performance requirements
        assert inference_time < 0.1  # Should predict in under 100ms
        assert predictions is not None
        assert len(predictions) == 32
    
    @pytest.mark.performance
    async def test_concurrent_connections(self):
        """Test handling of concurrent connections."""
        from src.monitoring_api import create_app
        import asyncio
        from aiohttp import ClientSession
        
        app = create_app()
        
        # Simulate multiple concurrent requests
        async def make_request(session, i):
            async with session.post(
                'http://localhost:8080/v1/signals/generate',
                json={'symbol': f'TEST{i}', 'timeframe': '1h'}
            ) as response:
                return await response.json()
        
        async with ClientSession() as session:
            start_time = time.time()
            
            # Make 100 concurrent requests
            tasks = [make_request(session, i) for i in range(100)]
            results = await asyncio.gather(*tasks)
            
            end_time = time.time()
            total_time = end_time - start_time
            
            # Assert performance
            assert total_time < 5.0  # Should handle 100 requests in under 5 seconds
            assert all(result.get('success') for result in results)
```

### Test Configuration

#### pytest.ini
```ini
[tool:pytest]
testpaths = tests
python_files = test_*.py *_test.py
python_classes = Test*
python_functions = test_*
addopts = 
    --verbose
    --tb=short
    --strict-markers
    --disable-warnings
    --cov=src
    --cov-report=term-missing
    --cov-report=html
    --cov-fail-under=80
markers =
    unit: Unit tests
    integration: Integration tests
    performance: Performance tests
    slow: Slow running tests
    api: API tests
    ml: Machine learning tests
filterwarnings =
    ignore::UserWarning
    ignore::DeprecationWarning
```

#### conftest.py
```python
import pytest
import asyncio
import tempfile
import shutil
from pathlib import Path
from unittest.mock import Mock

# Configure pytest-asyncio
pytest_plugins = ('pytest_asyncio',)

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    temp_path = Path(tempfile.mkdtemp())
    yield temp_path
    shutil.rmtree(temp_path)

@pytest.fixture
def sample_config():
    """Provide a sample configuration for testing."""
    return {
        "operation_mode": "monitor",
        "symbols": ["AAPL", "GOOGL", "BTCUSDT"],
        "initial_capital": 100000,
        "model": {
            "type": "lstm",
            "sequence_length": 60
        },
        "monitoring": {
            "dashboard_port": 5000
        }
    }

@pytest.fixture
def mock_data_collector():
    """Create a mock data collector."""
    collector = Mock()
    collector.collect_symbol_data = Mock(return_value=Mock())
    collector._fetch_market_data = Mock(return_value=Mock())
    return collector

@pytest.fixture
def mock_ml_trainer():
    """Create a mock ML trainer."""
    trainer = Mock()
    trainer.train_model = Mock(return_value={"accuracy": 0.85})
    trainer.predict = Mock(return_value=[0.75, 0.82, 0.91])
    return trainer

# Make fixtures available globally
pytest_plugins = ["tests.fixtures"]

def pytest_configure(config):
    """Configure pytest with custom markers."""
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )
    config.addinivalue_line(
        "markers", "performance: mark test as performance test"
    )
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )
```

## 🐛 Debugging

### Python Debugging

#### Using pdb
```python
import pdb

def problematic_function(data):
    pdb.set_trace()  # Set breakpoint
    
    # Code will pause here and open debugger
    result = process_data(data)
    return result

# Debugger commands:
# n (next) - execute next line
# s (step) - step into function
# c (continue) - continue execution
# p variable_name - print variable
# pp variable_name - pretty print variable
# l - show current code location
# q - quit debugger
```

#### Using ipdb (Enhanced Debugger)
```python
import ipdb

def complex_function(data):
    ipdb.set_trace()  # Enhanced debugger with autocomplete
    
    result = process_data(data)
    return result
```

#### Using pytest Debugging
```bash
# Drop into debugger on test failure
pytest --pdb tests/test_data_collector.py

# Debug specific test
pytest -s tests/test_data_collector.py::TestDataCollector::test_specific_function

# Debug with traceback
pytest --tb=long tests/

# Start debugger on first failure
pytest --pdbcls=IPython.terminal.debugger:Pdb
```

#### Logging for Debugging
```python
import logging

# Configure debug logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('debug.log'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)

def debug_function(data):
    logger.debug(f"Input data: {data}")
    logger.debug(f"Data type: {type(data)}")
    logger.debug(f"Data shape: {getattr(data, 'shape', 'N/A')}")
    
    try:
        result = process_data(data)
        logger.debug(f"Processing result: {result}")
        return result
    except Exception as e:
        logger.error(f"Error processing data: {e}")
        logger.error(f"Data causing error: {data}")
        raise
```

### Frontend Debugging

#### React Developer Tools
```javascript
// Install React Developer Tools browser extension
// Use in component
import React from 'react';

function DebugComponent({ data }) {
  if (process.env.NODE_ENV === 'development') {
    console.log('Debug: Component props:', data);
    console.log('Debug: Component state:', useState());
  }
  
  // Use React DevTools Profiler in development
  React.useEffect(() => {
    if (process.env.NODE_ENV === 'development') {
      performance.mark('component-start');
      return () => {
        performance.mark('component-end');
        performance.measure('component-render', 'component-start', 'component-end');
      };
    }
  });
  
  return <div>{/* Component JSX */}</div>;
}
```

#### Network Debugging
```javascript
// API call debugging
const debugApiCall = async (url, options) => {
  console.log('API Request:', {
    url,
    method: options?.method || 'GET',
    headers: options?.headers,
    body: options?.body
  });
  
  try {
    const response = await fetch(url, options);
    const data = await response.json();
    
    console.log('API Response:', {
      status: response.status,
      statusText: response.statusText,
      data,
      headers: Object.fromEntries(response.headers.entries())
    });
    
    return data;
  } catch (error) {
    console.error('API Error:', error);
    throw error;
  }
};

// Usage
const signalData = await debugApiCall('/api/signals/generate', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ symbol: 'AAPL' })
});
```

### Database Debugging

#### SQL Debugging
```python
import logging
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# Enable SQL query logging
logging.basicConfig()
logging.getLogger('sqlalchemy.engine').setLevel(logging.INFO)

engine = create_engine('sqlite:///./test.db', echo=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def debug_database_query():
    session = SessionLocal()
    try:
        # Log query parameters
        symbol = "AAPL"
        logger.info(f"Executing query for symbol: {symbol}")
        
        query = text("""
            SELECT * FROM positions 
            WHERE symbol = :symbol 
            AND status = 'open'
            ORDER BY entry_time DESC
        """)
        
        result = session.execute(query, {"symbol": symbol})
        positions = result.fetchall()
        
        logger.info(f"Query returned {len(positions)} positions")
        return positions
        
    except Exception as e:
        logger.error(f"Database query failed: {e}")
        raise
    finally:
        session.close()
```

#### MongoDB Debugging (if using)
```python
from pymongo import MongoClient

def debug_mongodb_operations():
    client = MongoClient('mongodb://localhost:27017/')
    db = client['finsight_ai']
    collection = db['market_data']
    
    # Log collection stats
    stats = db.command("collStats", "market_data")
    print(f"Collection stats: {stats}")
    
    # Log query plan
    explain_result = collection.find({"symbol": "AAPL"}).explain()
    print(f"Query plan: {explain_result}")
```

### ML Model Debugging

#### TensorFlow/Keras Debugging
```python
import tensorflow as tf
import numpy as np

def debug_model_training():
    # Enable TensorFlow debugging
    tf.debugging.set_log_device_placement(True)
    
    # Create a simple model for testing
    model = tf.keras.Sequential([
        tf.keras.layers.Dense(10, activation='relu'),
        tf.keras.layers.Dense(1, activation='sigmoid')
    ])
    
    model.compile(optimizer='adam', loss='binary_crossentropy')
    
    # Generate test data
    X = np.random.random((100, 5))
    y = np.random.randint(0, 2, (100, 1))
    
    # Add callbacks for debugging
    callbacks = [
        tf.keras.callbacks.TensorBoard(log_dir='./logs'),
        tf.keras.callbacks.ModelCheckpoint('./models/checkpoint'),
        tf.keras.callbacks.EarlyStopping(patience=10)
    ]
    
    # Train with debugging
    history = model.fit(
        X, y,
        epochs=10,
        batch_size=32,
        callbacks=callbacks,
        validation_split=0.2,
        verbose=1
    )
    
    # Debug model predictions
    test_sample = X[:5]
    predictions = model.predict(test_sample)
    
    print("Debug: Model predictions:", predictions)
    print("Debug: Model summary:", model.summary())
    
    return model, history

def debug_model_inference(model, data):
    """Debug model inference process."""
    print("Debug: Input data shape:", data.shape)
    print("Debug: Input data type:", data.dtype)
    
    # Check for NaN or infinite values
    if np.any(np.isnan(data)):
        print("Warning: NaN values detected in input data")
    if np.any(np.isinf(data)):
        print("Warning: Infinite values detected in input data")
    
    # Predict with debugging
    predictions = model.predict(data, verbose=1)
    
    print("Debug: Predictions shape:", predictions.shape)
    print("Debug: Predictions:", predictions)
    
    # Validate predictions
    if np.any(np.isnan(predictions)):
        print("Error: NaN values in predictions")
    if np.any(predictions < 0) or np.any(predictions > 1):
        print("Warning: Predictions outside [0,1] range")
    
    return predictions
```

### Performance Debugging

#### Memory Profiling
```python
import memory_profiler
import pandas as pd

@memory_profiler.profile
def memory_intensive_function():
    data = pd.DataFrame(np.random.randn(10000, 100))
    result = data.rolling(window=50).mean()
    return result

# Line-by-line memory profiling
@memory_profiler.line_profiler
def complex_data_processing():
    df1 = pd.DataFrame(np.random.randn(1000, 50))
    df2 = pd.DataFrame(np.random.randn(1000, 50))
    
    merged = pd.concat([df1, df2], axis=1)
    result = merged.rolling(window=20).sum()
    
    return result
```

#### CPU Profiling
```python
import cProfile
import pstats
from io import StringIO

def profile_function():
    """Profile CPU usage of a function."""
    pr = cProfile.Profile()
    pr.enable()
    
    # Function to profile
    result = complex_calculation()
    
    pr.disable()
    
    # Analyze results
    s = StringIO()
    ps = pstats.Stats(pr, stream=s).sort_stats('cumulative')
    ps.print_stats(20)  # Top 20 functions
    
    print(s.getvalue())
    
    return result

def complex_calculation():
    """Example function to profile."""
    total = 0
    for i in range(1000000):
        total += i ** 0.5
    return total
```

## ⚡ Performance Optimization

### Python Performance

#### Code Optimization Tips
```python
# 1. Use list comprehensions instead of loops
# Slow
result = []
for item in data:
    result.append(process_item(item))

# Fast
result = [process_item(item) for item in data]

# 2. Use generators for large datasets
def large_data_generator():
    for i in range(1000000):
        yield process_data(i)

# 3. Use vectorized operations with NumPy
import numpy as np

# Slow
result = []
for i in range(len(array1)):
    result.append(array1[i] * array2[i])

# Fast
result = np.multiply(array1, array2)

# 4. Use pandas efficiently
import pandas as pd

# Use vectorized operations
df['new_column'] = df['col1'] * df['col2']

# Use appropriate data types
df['int_col'] = df['int_col'].astype('int32')  # Reduce memory usage

# 5. Avoid unnecessary copying
# Instead of:
df_copy = df.copy()
df_copy['new_col'] = df_copy['col1'] + df_copy['col2']

# Do:
df['new_col'] = df['col1'] + df['col2']  # In-place operation
```

#### Async/Await Optimization
```python
import asyncio
import aiohttp

async def fetch_data_async(urls):
    """Fetch multiple URLs concurrently."""
    async with aiohttp.ClientSession() as session:
        tasks = [fetch_single_url(session, url) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return results

async def fetch_single_url(session, url):
    """Fetch a single URL."""
    try:
        async with session.get(url) as response:
            return await response.json()
    except Exception as e:
        return {"error": str(e)}

# Batch processing optimization
async def process_batch(data_batch, batch_size=100):
    """Process data in batches to avoid memory issues."""
    for i in range(0, len(data_batch), batch_size):
        batch = data_batch[i:i + batch_size]
        await process_batch_items(batch)
        # Allow other tasks to run
        await asyncio.sleep(0)
```

#### Caching Strategies
```python
import functools
import time
from typing import Any, Dict

# LRU Cache for expensive operations
@functools.lru_cache(maxsize=128)
def expensive_calculation(param1: int, param2: str) -> Dict[str, Any]:
    """Cache expensive calculations."""
    time.sleep(1)  # Simulate expensive operation
    return {"result": param1 * len(param2), "timestamp": time.time()}

# Custom cache with TTL
class TTLCache:
    def __init__(self, ttl_seconds: int = 300):
        self.cache = {}
        self.ttl = ttl_seconds
    
    def get(self, key: str) -> Any:
        if key in self.cache:
            value, timestamp = self.cache[key]
            if time.time() - timestamp < self.ttl:
                return value
            else:
                del self.cache[key]
        return None
    
    def set(self, key: str, value: Any) -> None:
        self.cache[key] = (value, time.time())

# Redis cache for distributed systems
import redis
import json

class RedisCache:
    def __init__(self, redis_url: str = "redis://localhost:6379/0"):
        self.redis_client = redis.from_url(redis_url)
    
    def get(self, key: str) -> Any:
        data = self.redis_client.get(key)
        return json.loads(data) if data else None
    
    def set(self, key: str, value: Any, ttl: int = 3600) -> None:
        self.redis_client.setex(key, ttl, json.dumps(value))
```

### Database Optimization

#### Query Optimization
```python
from sqlalchemy import text

def optimized_queries():
    """Examples of optimized database queries."""
    
    # 1. Use specific columns instead of SELECT *
    query = text("""
        SELECT symbol, price, volume, timestamp
        FROM market_data
        WHERE symbol = :symbol
        AND timestamp >= :start_date
        ORDER BY timestamp DESC
        LIMIT 100
    """)
    
    # 2. Use parameterized queries to prevent SQL injection
    params = {"symbol": "AAPL", "start_date": "2024-01-01"}
    result = session.execute(query, params)
    
    # 3. Use indexes (create them in migration)
    # CREATE INDEX idx_market_data_symbol_timestamp ON market_data(symbol, timestamp);
    
    # 4. Batch operations
    def batch_insert_positions(positions_data):
        """Insert multiple positions in a single transaction."""
        session.begin()
        try:
            for position_data in positions_data:
                session.add(Position(**position_data))
            session.commit()
        except Exception:
            session.rollback()
            raise
    
    # 5. Use connection pooling
    from sqlalchemy import create_engine
    engine = create_engine(
        database_url,
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True,
        pool_recycle=3600
    )
```

#### Index Strategy
```sql
-- Create composite indexes for common query patterns
CREATE INDEX idx_portfolio_positions 
ON positions(portfolio_id, status, entry_time);

CREATE INDEX idx_market_data_symbol_timeframe_timestamp
ON market_data(symbol, timeframe, timestamp DESC);

CREATE INDEX idx_trades_symbol_timestamp
ON trades(symbol, timestamp DESC);

-- Partial indexes for specific conditions
CREATE INDEX idx_active_positions
ON positions(portfolio_id) 
WHERE status = 'open';

-- Expression indexes for computed columns
CREATE INDEX idx_trade_returns
ON trades((exit_price - entry_price) / entry_price);
```

### ML Model Optimization

#### Model Architecture Optimization
```python
import tensorflow as tf
from tensorflow.keras import layers, models

def create_optimized_model(input_shape, num_features):
    """Create an optimized model architecture."""
    
    model = models.Sequential([
        # Use Conv1D for time series patterns
        layers.Conv1D(64, 3, activation='relu', input_shape=input_shape),
        layers.MaxPooling1D(2),
        layers.Dropout(0.2),
        
        # Use fewer parameters with GRU instead of LSTM
        layers.GRU(32, return_sequences=True),
        layers.Dropout(0.2),
        layers.GRU(16),
        layers.Dropout(0.2),
        
        # Use fewer dense layers
        layers.Dense(16, activation='relu'),
        layers.Dropout(0.1),
        layers.Dense(1, activation='sigmoid')
    ])
    
    # Use optimized optimizer
    optimizer = tf.keras.optimizers.Adam(
        learning_rate=0.001,
        beta_1=0.9,
        beta_2=0.999,
        epsilon=1e-07,
        amsgrad=True
    )
    
    model.compile(
        optimizer=optimizer,
        loss='binary_crossentropy',
        metrics=['accuracy', 'precision', 'recall']
    )
    
    return model

def optimize_training():
    """Optimize model training process."""
    
    # Use mixed precision for faster training
    tf.keras.mixed_precision.set_global_policy('mixed_float16')
    
    # Use data augmentation
    def augment_data(data, labels):
        # Add noise, scaling, etc.
        noise = tf.random.normal(tf.shape(data), 0.1, 0.1)
        augmented_data = data + noise
        return augmented_data, labels
    
    # Use callbacks for optimization
    callbacks = [
        tf.keras.callbacks.ReduceLROnPlateau(
            monitor='val_loss',
            factor=0.5,
            patience=5,
            min_lr=0.00001
        ),
        tf.keras.callbacks.EarlyStopping(
            monitor='val_loss',
            patience=10,
            restore_best_weights=True
        ),
        tf.keras.callbacks.ModelCheckpoint(
            filepath='best_model.h5',
            monitor='val_accuracy',
            save_best_only=True,
            save_weights_only=False
        )
    ]
    
    return callbacks
```

#### Inference Optimization
```python
# Model quantization for faster inference
def quantize_model(model):
    """Convert model to quantized version for faster inference."""
    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    
    # Dynamic range quantization
    quantized_model = converter.convert()
    return quantized_model

# Model pruning for size reduction
import tensorflow_model_optimization as tfmot

def prune_model(model, pruning_percentage=0.2):
    """Prune model to reduce size and improve inference speed."""
    
    def apply_pruning_to_dense(layer):
        if isinstance(layer, layers.Dense):
            return tfmot.sparsity.keras.prune_low_magnitude(layer)
        return layer
    
    model_for_pruning = tf.keras.models.clone_model(
        model,
        clone_function=apply_pruning_to_dense,
        input_tensors=None,
    )
    
    # Define pruning schedule
    pruning_params = {
        'pruning_schedule': tfmot.sparsity.keras.PolynomialDecay(
            initial_sparsity=0.0,
            final_sparsity=pruning_percentage,
            begin_step=0,
            end_step=len(train_data) // batch_size * 10
        )
    }
    
    # Apply pruning
    model_for_pruning = tfmot.sparsity.keras.prune_low_magnitude(
        model_for_pruning, **pruning_params
    )
    
    return model_for_pruning

# Batch inference optimization
def batch_inference(model, data_batches, batch_size=32):
    """Optimize inference with batch processing."""
    
    results = []
    for i in range(0, len(data_batches), batch_size):
        batch = data_batches[i:i + batch_size]
        batch_results = model.predict(batch, verbose=0)
        results.extend(batch_results)
    
    return results
```

---

This developer guide provides comprehensive coverage of development practices for the FinSight AI Trading System. For specific implementation details, refer to the individual component documentation or explore the source code directly.