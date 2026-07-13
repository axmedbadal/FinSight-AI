# FinSight AI Testing Framework

## Overview

This comprehensive testing framework provides robust testing capabilities for all FinSight AI modules, including unit tests, integration tests, performance tests, and mock data generation.

## Directory Structure

```
tests/
├── conftest.py                 # Pytest configuration and fixtures
├── pytest.ini                # Pytest settings and configuration
├── requirements.txt           # Testing dependencies
├── run_tests.py              # Test runner script
├── __init__.py
├── mocks/
│   ├── __init__.py
│   └── mock_data_generator.py # Mock data generation utilities
├── unit/
│   ├── __init__.py
│   └── test_data_collector.py # Example unit tests
├── integration/
│   ├── __init__.py
│   └── test_integration_flow.py # Integration tests
├── performance/
│   ├── __init__.py
│   └── test_performance.py     # Performance benchmarks
└── test_results/
    ├── coverage/              # Coverage reports
    ├── reports/               # Test execution reports
    └── benchmarks/            # Performance benchmarks
```

## Key Features

### 1. Mock Data Generation
- **Realistic Market Data**: Generates OHLCV data with realistic price movements
- **Multiple Market Conditions**: Bull, bear, sideways, volatile, crash, rally markets
- **News Articles**: Generates sentiment-labeled news articles
- **Trading Signals**: Creates realistic trading signals with confidence scores
- **Portfolios**: Simulates realistic portfolio positions and performance metrics
- **Technical Indicators**: Generates comprehensive technical analysis indicators

### 2. Comprehensive Test Types
- **Unit Tests**: Test individual modules in isolation
- **Integration Tests**: Test module interactions and data flow
- **Performance Tests**: Benchmark system performance and memory usage
- **Async Tests**: Handle asynchronous operations and concurrent processing
- **API Tests**: Mock external API dependencies for reliable testing

### 3. Testing Markers
```python
@pytest.mark.unit          # Unit tests for individual modules
@pytest.mark.integration   # Integration tests
@pytest.mark.performance   # Performance and load tests
@pytest.mark.async         # Asynchronous tests
@pytest.mark.api           # API and external service tests
@pytest.mark.slow          # Slow running tests
@pytest.mark.ml            # Machine learning model tests
@pytest.mark.trading       # Trading functionality tests
@pytest.mark.risk          # Risk management tests
```

## Installation and Setup

### 1. Install Dependencies
```bash
cd tests/
pip install -r requirements.txt
```

### 2. Run Tests
```bash
# Run all tests
python run_tests.py --type all

# Run only unit tests
python run_tests.py --type unit

# Run tests for specific module
python run_tests.py --module data_collector

# Run tests in parallel
python run_tests.py --type unit --parallel

# Run with benchmarking
python run_tests.py --type all --benchmark
```

### 3. Using pytest Directly
```bash
# Run specific test file
pytest tests/unit/test_data_collector.py -v

# Run tests with specific marker
pytest -m unit -v

# Run with coverage
pytest --cov=. --cov-report=html

# Run in parallel
pytest -n auto

# Generate HTML report
pytest --html=test_results/reports/report.html --self-contained-html
```

## Mock Data Generator Usage

### Basic Usage
```python
from tests.mocks.mock_data_generator import get_test_data_generator

# Get a generator with deterministic seed
generator = get_test_data_generator(seed=42)

# Generate price data
price_data = generator.generate_price_data(
    symbol="BTCUSDT",
    days=100,
    market_condition=MarketCondition.SIDEWAYS
)

# Generate news articles
news = generator.generate_news_articles(count=25)

# Generate portfolio
portfolio = generator.generate_portfolio(total_value=100000)

# Generate trading signals
signals = generator.generate_trading_signals(count=10)
```

### Advanced Usage
```python
# Generate different market conditions
bull_data = generator.generate_price_data(
    symbol="AAPL",
    days=200,
    market_condition=MarketCondition.BULL
)

# Generate technical indicators
indicators = generator.generate_technical_indicators(price_data)

# Generate trading history
history = generator.generate_trading_history(trades=100)
```

## Test Fixtures

The framework provides comprehensive fixtures for common testing scenarios:

### Data Fixtures
```python
@pytest.fixture
def sample_price_data(mock_data_generator):
    return mock_data_generator.generate_price_data(days=100)

@pytest.fixture
def sample_portfolio(mock_data_generator):
    return mock_data_generator.generate_portfolio()

@pytest.fixture
def async_data_collector():
    return MockAsyncDataCollector()
```

### Mock Fixtures
```python
@pytest.fixture
def mock_binance_client():
    return Mock()

@pytest.fixture
def mock_newsapi():
    return Mock()

@pytest.fixture
def performance_monitor():
    return PerformanceMonitor()
```

## Test Execution Modes

### 1. Quick Test Run
```bash
python run_tests.py --type unit --no-coverage
```

### 2. Comprehensive Test Suite
```bash
python run_tests.py --type all --parallel --benchmark
```

### 3. Specific Module Testing
```bash
python run_tests.py --module data_collector
```

### 4. Performance Testing
```bash
python run_tests.py --type performance
```

## Reports and Analytics

### Coverage Reports
- **HTML Report**: `test_results/coverage/html/index.html`
- **XML Report**: `test_results/coverage/coverage.xml`

### Test Execution Reports
- **HTML Report**: `test_results/reports/pytest_report.html`
- **JUnit XML**: `test_results/reports/junit.xml`

### Performance Reports
- **JSON Results**: `test_results/benchmarks/benchmark_results.json`
- **HTML Report**: `test_results/benchmarks/benchmark_report.html`

## Configuration

### Test Settings (pytest.ini)
- Minimum coverage threshold: 80%
- Parallel execution enabled
- Comprehensive marker system
- Automatic report generation

### Environment Variables
```bash
export FINIGHT_TEST_MODE=true
export FINIGHT_LOG_LEVEL=DEBUG
export FINIGHT_DATA_PATH=/tmp/finsight_test_data
```

## Best Practices

### 1. Test Structure
- Use descriptive test names
- Group related tests in classes
- Use appropriate markers for test categorization
- Keep tests independent and isolated

### 2. Mock Data
- Use consistent seeds for reproducible tests
- Generate realistic data that matches production patterns
- Test edge cases and error conditions
- Use fixtures for common test data

### 3. Performance Testing
- Set timeouts for long-running tests
- Monitor memory usage
- Test concurrent operations
- Benchmark critical functions

### 4. Error Handling
- Test all error conditions
- Verify recovery mechanisms
- Test graceful degradation
- Validate exception handling

## Continuous Integration

### GitHub Actions Example
```yaml
name: Test Suite
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v2
    - name: Set up Python
      uses: actions/setup-python@v2
      with:
        python-version: 3.9
    - name: Install dependencies
      run: |
        pip install -r tests/requirements.txt
    - name: Run tests
      run: python tests/run_tests.py --type all --parallel
    - name: Upload coverage
      uses: codecov/codecov-action@v1
```

## Customization

### Adding New Test Types
1. Create test markers in `pytest.ini`
2. Add corresponding fixtures in `conftest.py`
3. Create test files in appropriate directories
4. Update test runner if needed

### Custom Mock Data
Extend `mock_data_generator.py` to add:
- New data types
- Additional market conditions
- Custom financial instruments
- Realistic correlation patterns

### Performance Benchmarks
Add performance tests in `tests/performance/`:
- Function execution time
- Memory usage patterns
- Concurrent operation performance
- API rate limiting validation

## Troubleshooting

### Common Issues
1. **Import Errors**: Ensure Python path includes project root
2. **Missing Dependencies**: Install all requirements in `tests/requirements.txt`
3. **Coverage Failures**: Add more tests or adjust thresholds in `pytest.ini`
4. **Async Test Failures**: Ensure pytest-asyncio is properly configured

### Debug Mode
```bash
pytest --pdb --tb=long tests/unit/test_data_collector.py
```

### Verbose Logging
```bash
python run_tests.py --type unit --verbose
```

## Contributing

When adding new tests:
1. Follow the established naming conventions
2. Use appropriate markers and fixtures
3. Include both positive and negative test cases
4. Document any special requirements or dependencies
5. Ensure tests are deterministic and reproducible

## License

This testing framework is part of the FinSight AI project and follows the same licensing terms.