#!/bin/bash
# FinSight AI Documentation Setup and Validation Script
# =====================================================
#
# This script sets up the documentation environment, validates code quality,
# and generates comprehensive documentation for the FinSight AI Trading System.
#
# Usage: ./setup_docs.sh [--validate-only] [--build-docs-only]
#
# Author: FinSight AI Team
# Date: 2025-11-06

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
WORKSPACE_DIR="/workspace"
VALIDATION_REPORT="$WORKSPACE_DIR/validation_report.json"
DOCS_BUILD_DIR="$WORKSPACE_DIR/docs/_build/html"

# Print functions
print_header() {
    echo -e "${BLUE}================================${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}================================${NC}"
}

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

# Check if Python is available
check_python() {
    print_header "Checking Python Environment"
    
    if ! command -v python3 &> /dev/null; then
        print_error "Python 3 is not installed"
        exit 1
    fi
    
    PYTHON_VERSION=$(python3 --version | cut -d' ' -f2)
    print_success "Python $PYTHON_VERSION found"
    
    # Check if we're in a virtual environment
    if [[ "$VIRTUAL_ENV" != "" ]]; then
        print_success "Virtual environment detected: $VIRTUAL_ENV"
    else
        print_warning "No virtual environment detected. Consider using venv or conda"
    fi
}

# Install required packages
install_dependencies() {
    print_header "Installing Documentation Dependencies"
    
    # Install type checking and documentation tools
    print_info "Installing mypy, sphinx, and related packages..."
    pip install mypy sphinx sphinx-rtd-theme pylint pydocstyle
    
    # Install additional documentation dependencies
    pip install myst-parser sphinx-autodoc-typehints
    
    print_success "Documentation dependencies installed"
}

# Create necessary directories
create_directories() {
    print_header "Creating Documentation Structure"
    
    mkdir -p "$WORKSPACE_DIR/docs/_static/css"
    mkdir -p "$WORKSPACE_DIR/docs/_static/js"
    mkdir -p "$WORKSPACE_DIR/docs/_build"
    
    print_success "Documentation directories created"
}

# Create additional documentation files
create_doc_files() {
    print_header "Creating Documentation Files"
    
    # Create custom CSS
    cat > "$WORKSPACE_DIR/docs/_static/css/custom.css" << 'EOF'
/* Custom CSS for FinSight AI Documentation */

/* Header styling */
.rst-header-version {
    background-color: #2d3748;
    color: white;
    padding: 0.5rem 1rem;
}

/* Code block styling */
.highlight {
    background-color: #f7fafc;
    border-left: 4px solid #3182ce;
}

/* Admonition styling */
.admonition {
    border-radius: 0.5rem;
    padding: 1rem;
    margin: 1rem 0;
}

.admonition.note {
    background-color: #ebf8ff;
    border-left: 4px solid #3182ce;
}

.admonition.warning {
    background-color: #fffaf0;
    border-left: 4px solid #ed8936;
}

.admonition.tip {
    background-color: #f0fff4;
    border-left: 4px solid #38a169;
}

/* Table styling */
table.docutils {
    border-collapse: collapse;
    width: 100%;
}

table.docutils th,
table.docutils td {
    border: 1px solid #e2e8f0;
    padding: 0.75rem;
    text-align: left;
}

table.docutils th {
    background-color: #f7fafc;
    font-weight: 600;
}

/* API reference styling */
.class, .method, .function {
    margin: 1rem 0;
}

.sig-paren {
    color: #4a5568;
}

/* Performance improvements */
.rst-content .line-block {
    margin: 0.5rem 0;
}

.rst-content pre.literal-block {
    white-space: pre-wrap;
    word-wrap: break-word;
}
EOF
    
    # Create a comprehensive module index
    cat > "$WORKSPACE_DIR/docs/api/modules.rst" << 'EOF'
API Module Reference
====================

This section provides detailed API documentation for all modules in the FinSight AI Trading System.

Core Modules
------------

.. toctree::
   :maxdepth: 2

   data_collector
   feature_engineer
   ml_trainer
   signal_generator
   backtester
   news_analyzer
   main

Error Handling
--------------

.. toctree::
   :maxdepth: 2

   error_handling

Monitoring System
-----------------

.. toctree::
   :maxdepth: 2

   monitoring_system

FinSight AI
-----------

.. toctree::
   :maxdepth: 2

   finsight_ai

External APIs
-------------

.. toctree::
   :maxdepth: 2

   external_api

Configuration
-------------

.. toctree::
   :maxdepth: 2

   config
EOF
    
    # Create individual module documentation files
    create_module_doc "data_collector" "Data Collection Module" "Real-time and historical market data collection from multiple sources."
    create_module_doc "feature_engineer" "Feature Engineering Module" "Technical indicator calculation and feature preparation."
    create_module_doc "ml_trainer" "Machine Learning Module" "Deep learning model training and prediction."
    create_module_doc "signal_generator" "Signal Generation Module" "Trading signal generation and validation."
    create_module_doc "backtester" "Backtesting Module" "Historical strategy testing and optimization."
    create_module_doc "news_analyzer" "News Analysis Module" "News sentiment analysis and market intelligence."
    create_module_doc "main" "Main Application" "Primary application entry point and orchestration."
    
    print_success "Documentation files created"
}

# Create individual module documentation
create_module_doc() {
    local module_name="$1"
    local title="$2"
    local description="$3"
    
    cat > "$WORKSPACE_DIR/docs/api/${module_name}.rst" << EOF
${title}
$(printf '=%.0s' {1..${#title}})

${description}

.. automodule:: ${module_name}
   :members:
   :undoc-members:
   :show-inheritance:

EOF
}

# Run validation checks
run_validation() {
    print_header "Running Validation Checks"
    
    if [ ! -f "$WORKSPACE_DIR/validate_docs.py" ]; then
        print_error "Validation script not found"
        return 1
    fi
    
    # Make script executable
    chmod +x "$WORKSPACE_DIR/validate_docs.py"
    
    # Run validation
    print_info "Running comprehensive validation..."
    python3 "$WORKSPACE_DIR/validate_docs.py" --output "$VALIDATION_REPORT"
    
    if [ -f "$VALIDATION_REPORT" ]; then
        # Parse and display results
        if command -v jq &> /dev/null; then
            local passed=$(jq -r '.summary.passed' "$VALIDATION_REPORT")
            local failed=$(jq -r '.summary.failed' "$VALIDATION_REPORT")
            local total_errors=$(jq -r '.summary.total_errors' "$VALIDATION_REPORT")
            local total_warnings=$(jq -r '.summary.total_warnings' "$VALIDATION_REPORT")
            
            echo ""
            print_header "Validation Results"
            echo "Passed: $passed"
            echo "Failed: $failed"
            echo "Total Errors: $total_errors"
            echo "Total Warnings: $total_warnings"
            
            if [ "$failed" -eq "0" ]; then
                print_success "All validation checks passed!"
            else
                print_error "Some validation checks failed. Check $VALIDATION_REPORT for details."
            fi
        else
            print_warning "jq not available for parsing results"
        fi
    fi
}

# Build documentation
build_documentation() {
    print_header "Building Documentation"
    
    if [ ! -d "$WORKSPACE_DIR/docs" ]; then
        print_error "Documentation directory not found"
        return 1
    fi
    
    # Clean previous builds
    rm -rf "$DOCS_BUILD_DIR"
    
    # Build documentation
    print_info "Building HTML documentation..."
    sphinx-build -b html -W "$WORKSPACE_DIR/docs" "$DOCS_BUILD_DIR"
    
    if [ -d "$DOCS_BUILD_DIR" ]; then
        print_success "Documentation built successfully"
        print_info "Documentation available at: file://$DOCS_BUILD_DIR/index.html"
        
        # Generate API documentation automatically
        generate_api_docs
    else
        print_error "Documentation build failed"
        return 1
    fi
}

# Generate API documentation
generate_api_docs() {
    print_header "Generating API Documentation"
    
    # Create autodoc configuration
    cat > "$WORKSPACE_DIR/docs/generate_api.py" << 'EOF'
#!/usr/bin/env python3
"""
Auto-generate API documentation from docstrings
"""
import os
import sys
import importlib.util
from pathlib import Path

def generate_module_docs():
    """Generate documentation for all Python modules."""
    workspace = Path("/workspace")
    api_dir = workspace / "docs" / "api"
    
    # Module list with descriptions
    modules = {
        "data_collector": "Data Collection Module",
        "feature_engineer": "Feature Engineering Module", 
        "ml_trainer": "Machine Learning Module",
        "signal_generator": "Signal Generation Module",
        "backtester": "Backtesting Module",
        "news_analyzer": "News Analysis Module",
        "main": "Main Application Module",
        "logging_config": "Logging Configuration",
    }
    
    for module_name, description in modules.items():
        file_path = workspace / f"{module_name}.py"
        if not file_path.exists():
            # Check in subdirectories
            for subdir in ["finsight_ai", "error_handling", "monitoring_system", "external_api"]:
                sub_path = workspace / subdir / f"{module_name}.py"
                if sub_path.exists():
                    file_path = sub_path
                    break
        
        if file_path.exists():
            rst_content = f"""
{module_name}
{'-' * len(module_name)}

{description}

.. automodule:: {module_name}
   :members:
   :undoc-members:
   :show-inheritance:

"""
            
            rst_file = api_dir / f"{module_name}.rst"
            with open(rst_file, 'w') as f:
                f.write(rst_content)
            
            print(f"Generated docs for {module_name}")

if __name__ == "__main__":
    generate_module_docs()
EOF
    
    python3 "$WORKSPACE_DIR/docs/generate_api.py"
    print_success "API documentation generated"
}

# Create development guidelines
create_dev_guidelines() {
    print_header "Creating Development Guidelines"
    
    cat > "$WORKSPACE_DIR/docs/development/style_guide.rst" << 'EOF'
Code Style and Documentation Guidelines
========================================

This document outlines the coding standards and documentation requirements
for the FinSight AI Trading System.

Python Code Style
-----------------

We follow PEP 8 with some modifications:

* Line length: 88 characters (Black formatter)
* Imports: Use absolute imports with explicit local imports
* Naming conventions:
  * Classes: PascalCase (e.g., `DataCollector`)
  * Functions/methods: snake_case (e.g., `collect_data`)
  * Variables: snake_case (e.g., `market_data`)
  * Constants: UPPER_CASE (e.g., `MAX_RETRY_ATTEMPTS`)

Docstring Style
---------------

We use Google-style docstrings with NumPy extensions:

Example function:

```python
def calculate_rsi(prices: pd.Series, window: int = 14) -> pd.Series:
    """Calculate Relative Strength Index (RSI) for price data.
    
    The RSI is a momentum oscillator that measures the speed and change of 
    price movements. It typically ranges from 0 to 100 and is used to 
    identify overbought or oversold conditions.
    
    Args:
        prices (pd.Series): Series of closing prices
        window (int): Period for RSI calculation (default: 14)
        
    Returns:
        pd.Series: RSI values ranging from 0 to 100
        
    Raises:
        ValueError: If prices is empty or window < 2
        
    Example:
        >>> prices = pd.Series([100, 102, 101, 105, 103, 107])
        >>> rsi = calculate_rsi(prices)
        >>> print(rsi.iloc[-1])
        65.23
        
    Note:
        RSI above 70 typically indicates overbought conditions,
        while RSI below 30 suggests oversold conditions.
    """
```

Type Hints
----------

All functions must include type hints:

```python
from typing import Dict, List, Optional, Union, Any

def process_market_data(
    data: Dict[str, Any], 
    symbols: List[str],
    start_date: Optional[datetime] = None
) -> Dict[str, Union[float, pd.DataFrame]]:
    """Process market data for specified symbols."""
    pass
```

Error Handling
--------------

Use specific exceptions and provide clear error messages:

```python
try:
    result = risky_operation()
except SpecificError as e:
    logger.error(f"Operation failed: {e}")
    raise DataProcessingError(f"Failed to process data: {e}") from e
```

Logging
-------

Use the structured logging system:

```python
from logging_config import setup_logger

logger = setup_logger('module_name', log_file)

# Use structured logging with context
logger.info(
    "Data collection started",
    extra={
        'component': 'data_collector',
        'symbols': symbols,
        'data_source': 'yahoo'
    }
)
```

Testing
-------

* All public functions must have tests
* Use descriptive test names
* Include edge cases and error conditions
* Mock external dependencies

Module Documentation
--------------------

Every module must include:

1. Comprehensive module docstring
2. Description of purpose and features
3. Usage examples
4. Dependencies and requirements
5. Related modules and functions

Example module docstring:

```python
"""
Module Name
===========

Brief description of what this module does.

Detailed description of the module's functionality, key features,
and how it fits into the overall system.

Features:
    - Feature 1
    - Feature 2
    - Feature 3

Dependencies:
    - numpy
    - pandas
    - scikit-learn

Example:
    >>> from module import main_function
    >>> result = main_function(data)
    >>> print(result)
    
Related:
    - :func:`related_function`
    - :class:`RelatedClass`
"""
```
EOF
    
    print_success "Development guidelines created"
}

# Generate requirements file for documentation
create_doc_requirements() {
    print_header "Creating Documentation Requirements"
    
    cat > "$WORKSPACE_DIR/docs/requirements.txt" << 'EOF'
# Documentation dependencies
mypy>=1.0.0
sphinx>=4.0.0
sphinx-rtd-theme>=1.0.0
pylint>=2.15.0
pydocstyle>=6.0.0
myst-parser>=0.18.0
sphinx-autodoc-typehints>=1.20.0

# Optional for enhanced documentation
sphinx-copybutton>=0.5.0
sphinx-design>=0.3.0
sphinx-gallery>=0.10.0
EOF
    
    print_success "Documentation requirements created"
}

# Main execution
main() {
    local validate_only=false
    local build_docs_only=false
    
    # Parse arguments
    while [[ $# -gt 0 ]]; do
        case $1 in
            --validate-only)
                validate_only=true
                shift
                ;;
            --build-docs-only)
                build_docs_only=true
                shift
                ;;
            --help|-h)
                echo "Usage: $0 [--validate-only] [--build-docs-only]"
                echo ""
                echo "Options:"
                echo "  --validate-only      Run validation checks only"
                echo "  --build-docs-only    Build documentation only"
                echo "  --help, -h           Show this help message"
                exit 0
                ;;
            *)
                print_error "Unknown option: $1"
                exit 1
                ;;
        esac
    done
    
    print_header "FinSight AI Documentation Setup"
    
    # Check Python environment
    check_python
    
    # Install dependencies (skip if only building docs)
    if [ "$build_docs_only" = false ]; then
        install_dependencies
        create_directories
        create_doc_files
        create_dev_guidelines
        create_doc_requirements
        
        # Run validation
        run_validation
        
        if [ "$validate_only" = true ]; then
            print_header "Validation Complete"
            print_info "Validation report: $VALIDATION_REPORT"
            exit 0
        fi
    fi
    
    # Build documentation (skip if only validating)
    if [ "$validate_only" = false ]; then
        build_documentation
        
        print_header "Setup Complete!"
        print_success "Documentation setup completed successfully"
        print_info "View documentation at: file://$DOCS_BUILD_DIR/index.html"
    fi
}

# Run main function
main "$@"
