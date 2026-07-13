#!/usr/bin/env python3
"""
Documentation and Type Checking Validation Script
==================================================

This script performs comprehensive documentation and type checking validation
for the FinSight AI Trading System codebase.

Features:
- Type checking with mypy
- Docstring validation
- Documentation generation with Sphinx
- Code quality checks
- Comprehensive reporting

Author: FinSight AI Team
Date: 2025-11-06
"""

import os
import sys
import subprocess
import json
import argparse
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime
import time


@dataclass
class ValidationResult:
    """Results from validation checks."""
    tool: str
    success: bool
    output: str
    errors: int
    warnings: int
    execution_time: float
    timestamp: datetime


class DocumentationValidator:
    """Main validator for documentation and type checking."""
    
    def __init__(self, workspace_path: str = "/workspace"):
        """Initialize validator.
        
        Args:
            workspace_path: Root directory of the project
        """
        self.workspace_path = Path(workspace_path)
        self.results: List[ValidationResult] = []
        self.setup_logging()
    
    def setup_logging(self):
        """Setup logging configuration."""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)
    
    def run_mypy_check(self, paths: List[str] = None) -> ValidationResult:
        """Run mypy type checking.
        
        Args:
            paths: List of paths to check (defaults to all Python files)
            
        Returns:
            ValidationResult: Results from mypy execution
        """
        if paths is None:
            paths = self._get_python_files()
        
        cmd = [
            "mypy",
            "--config-file", str(self.workspace_path / "mypy.ini"),
            "--show-error-codes",
            "--pretty",
            "--show-column-numbers",
        ]
        cmd.extend(paths)
        
        start_time = time.time()
        try:
            result = subprocess.run(
                cmd, 
                capture_output=True, 
                text=True, 
                cwd=self.workspace_path
            )
            execution_time = time.time() - start_time
            
            # Count errors and warnings
            lines = result.stdout.split('\n') + result.stderr.split('\n')
            errors = sum(1 for line in lines if 'error:' in line.lower())
            warnings = sum(1 for line in lines if 'note:' in line.lower())
            
            return ValidationResult(
                tool="mypy",
                success=result.returncode == 0,
                output=result.stdout + result.stderr,
                errors=errors,
                warnings=warnings,
                execution_time=execution_time,
                timestamp=datetime.now()
            )
        except Exception as e:
            execution_time = time.time() - start_time
            return ValidationResult(
                tool="mypy",
                success=False,
                output=str(e),
                errors=1,
                warnings=0,
                execution_time=execution_time,
                timestamp=datetime.now()
            )
    
    def run_docstring_validation(self, paths: List[str] = None) -> ValidationResult:
        """Validate docstrings using various tools.
        
        Args:
            paths: List of Python files to check
            
        Returns:
            ValidationResult: Results from docstring validation
        """
        if paths is None:
            paths = self._get_python_files()
        
        # Use pylint for docstring checks
        cmd = [
            "pylint",
            "--disable=all",
            "--enable=missing-docstring,empty-docstring",
            "--docstring-style=google",
            "--docstring-convention=google"
        ]
        cmd.extend(paths)
        
        start_time = time.time()
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=self.workspace_path
            )
            execution_time = time.time() - start_time
            
            # Count issues
            lines = result.stdout.split('\n')
            issues = sum(1 for line in lines if 'missing-docstring' in line or 'empty-docstring' in line)
            
            return ValidationResult(
                tool="docstring_validation",
                success=result.returncode == 0,
                output=result.stdout,
                errors=issues,
                warnings=0,
                execution_time=execution_time,
                timestamp=datetime.now()
            )
        except Exception as e:
            execution_time = time.time() - start_time
            return ValidationResult(
                tool="docstring_validation",
                success=False,
                output=str(e),
                errors=1,
                warnings=0,
                execution_time=execution_time,
                timestamp=datetime.now()
            )
    
    def run_sphinx_build(self) -> ValidationResult:
        """Build documentation with Sphinx.
        
        Returns:
            ValidationResult: Results from Sphinx build
        """
        docs_path = self.workspace_path / "docs"
        
        cmd = [
            "sphinx-build",
            "-b", "html",  # HTML output
            "-W",          # Treat warnings as errors
            "--keep-going", # Continue on errors
            str(docs_path),
            str(docs_path / "_build" / "html")
        ]
        
        start_time = time.time()
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=self.workspace_path
            )
            execution_time = time.time() - start_time
            
            return ValidationResult(
                tool="sphinx",
                success=result.returncode == 0,
                output=result.stdout + result.stderr,
                errors=1 if result.returncode != 0 else 0,
                warnings=sum(1 for line in result.stderr.split('\n') if 'WARNING' in line),
                execution_time=execution_time,
                timestamp=datetime.now()
            )
        except Exception as e:
            execution_time = time.time() - start_time
            return ValidationResult(
                tool="sphinx",
                success=False,
                output=str(e),
                errors=1,
                warnings=0,
                execution_time=execution_time,
                timestamp=datetime.now()
            )
    
    def check_docstring_completeness(self) -> ValidationResult:
        """Check docstring completeness manually.
        
        Returns:
            ValidationResult: Results from manual check
        """
        python_files = self._get_python_files()
        total_functions = 0
        documented_functions = 0
        missing_docs = []
        
        start_time = time.time()
        try:
            for file_path in python_files:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    lines = content.split('\n')
                    
                    in_function = False
                    function_name = None
                    has_docstring = False
                    
                    for i, line in enumerate(lines):
                        # Detect function definitions
                        if line.strip().startswith('def ') and not line.strip().startswith('def _'):
                            if in_function and not has_docstring and function_name:
                                missing_docs.append(f"{file_path}:{function_name}")
                            
                            in_function = True
                            has_docstring = False
                            function_name = line.strip().split('(')[0].replace('def ', '')
                            total_functions += 1
                        
                        # Check for docstrings
                        elif '"""' in line or "'''" in line:
                            if in_function:
                                has_docstring = True
                        
                        # End of function
                        elif line.strip() and not line.strip().startswith(' ') and not line.strip().startswith('\t'):
                            if in_function and not has_docstring and function_name:
                                missing_docs.append(f"{file_path}:{function_name}")
                            in_function = False
                            function_name = None
                            has_docstring = False
                
                # Handle last function in file
                if in_function and not has_docstring and function_name:
                    missing_docs.append(f"{file_path}:{function_name}")
            
            # Count documented functions
            documented_functions = total_functions - len(missing_docs)
            
            execution_time = time.time() - start_time
            
            report = f"Total functions: {total_functions}\n"
            report += f"Documented functions: {documented_functions}\n"
            report += f"Undocumented functions: {len(missing_docs)}\n"
            if missing_docs:
                report += f"Missing docs:\n" + '\n'.join(missing_docs[:20])  # Show first 20
            
            return ValidationResult(
                tool="docstring_completeness",
                success=len(missing_docs) == 0,
                output=report,
                errors=len(missing_docs),
                warnings=0,
                execution_time=execution_time,
                timestamp=datetime.now()
            )
        
        except Exception as e:
            execution_time = time.time() - start_time
            return ValidationResult(
                tool="docstring_completeness",
                success=False,
                output=str(e),
                errors=1,
                warnings=0,
                execution_time=execution_time,
                timestamp=datetime.now()
            )
    
    def generate_type_check_config(self):
        """Generate mypy configuration file."""
        mypy_config = """
[mypy]
python_version = 3.8
warn_return_any = True
warn_unused_configs = True
warn_redundant_casts = True
warn_unused_ignores = True
warn_no_return = True
warn_unreachable = True
strict_optional = True
disallow_untyped_defs = True
disallow_incomplete_defs = True
check_untyped_defs = True
disallow_untyped_decorators = True
no_implicit_optional = True
show_error_context = True
show_column_numbers = True

# Ignore missing stubs for external libraries
[mypy-numpy.*]
ignore_missing_imports = True

[mypy-pandas.*]
ignore_missing_imports = True

[mypy-matplotlib.*]
ignore_missing_imports = True

[mypy-sklearn.*]
ignore_missing_imports = True

[mypy-torch.*]
ignore_missing_imports = True

[mypy-aiohttp.*]
ignore_missing_imports = True

[mypy-requests.*]
ignore_missing_imports = True

[mypy-plotly.*]
ignore_missing_imports = True

[mypy-bs4.*]
ignore_missing_imports = True

[mypy-vaderSentiment.*]
ignore_missing_imports = True

[mypy-psutil.*]
ignore_missing_imports = True

[mypy-websockets.*]
ignore_missing_imports = True
"""
        
        config_path = self.workspace_path / "mypy.ini"
        with open(config_path, 'w') as f:
            f.write(mypy_config)
        
        self.logger.info(f"Generated mypy configuration at {config_path}")
    
    def _get_python_files(self) -> List[str]:
        """Get list of all Python files in the project.
        
        Returns:
            List[str]: List of relative file paths
        """
        python_files = []
        for root, dirs, files in os.walk(self.workspace_path):
            # Skip hidden directories and common non-source directories
            dirs[:] = [d for d in dirs if not d.startswith('.') and d not in 
                      ['__pycache__', 'node_modules', 'build', 'dist', '.git']]
            
            for file in files:
                if file.endswith('.py') and not file.startswith('test_'):
                    rel_path = os.path.relpath(os.path.join(root, file), self.workspace_path)
                    python_files.append(rel_path)
        
        return python_files
    
    def run_all_checks(self) -> Dict[str, ValidationResult]:
        """Run all validation checks.
        
        Returns:
            Dict[str, ValidationResult]: Dictionary of results by tool name
        """
        self.logger.info("Starting comprehensive validation checks...")
        
        # Generate mypy config if it doesn't exist
        mypy_config_path = self.workspace_path / "mypy.ini"
        if not mypy_config_path.exists():
            self.generate_type_check_config()
        
        # Get Python files
        python_files = self._get_python_files()
        self.logger.info(f"Found {len(python_files)} Python files")
        
        # Run checks
        checks = [
            ("mypy", lambda: self.run_mypy_check(python_files)),
            ("docstring_completeness", self.check_docstring_completeness),
            ("sphinx", self.run_sphinx_build),
        ]
        
        results = {}
        for check_name, check_func in checks:
            self.logger.info(f"Running {check_name}...")
            try:
                result = check_func()
                results[check_name] = result
                self.results.append(result)
                
                status = "✓ PASSED" if result.success else "✗ FAILED"
                self.logger.info(f"{check_name}: {status} "
                               f"({result.errors} errors, {result.warnings} warnings, "
                               f"{result.execution_time:.2f}s)")
                
            except Exception as e:
                self.logger.error(f"Error running {check_name}: {e}")
                result = ValidationResult(
                    tool=check_name,
                    success=False,
                    output=str(e),
                    errors=1,
                    warnings=0,
                    execution_time=0.0,
                    timestamp=datetime.now()
                )
                results[check_name] = result
                self.results.append(result)
        
        return results
    
    def generate_report(self, output_file: str = "validation_report.json"):
        """Generate comprehensive validation report.
        
        Args:
            output_file: Output file path for the report
        """
        report = {
            "timestamp": datetime.now().isoformat(),
            "summary": {
                "total_checks": len(self.results),
                "passed": sum(1 for r in self.results if r.success),
                "failed": sum(1 for r in self.results if not r.success),
                "total_errors": sum(r.errors for r in self.results),
                "total_warnings": sum(r.warnings for r in self.results),
                "total_execution_time": sum(r.execution_time for r in self.results)
            },
            "results": [
                {
                    **asdict(result),
                    "timestamp": result.timestamp.isoformat()
                } for result in self.results
            ]
        }
        
        output_path = self.workspace_path / output_file
        with open(output_path, 'w') as f:
            json.dump(report, f, indent=2)
        
        self.logger.info(f"Validation report saved to {output_path}")
        
        # Print summary
        print("\n" + "="*60)
        print("DOCUMENTATION AND TYPE CHECKING VALIDATION REPORT")
        print("="*60)
        print(f"Timestamp: {report['timestamp']}")
        print(f"Total Checks: {report['summary']['total_checks']}")
        print(f"Passed: {report['summary']['passed']}")
        print(f"Failed: {report['summary']['failed']}")
        print(f"Total Errors: {report['summary']['total_errors']}")
        print(f"Total Warnings: {report['summary']['total_warnings']}")
        print(f"Total Execution Time: {report['summary']['total_execution_time']:.2f}s")
        
        print("\nDetailed Results:")
        for result in self.results:
            status = "✓" if result.success else "✗"
            print(f"  {status} {result.tool}: {result.errors} errors, "
                  f"{result.warnings} warnings ({result.execution_time:.2f}s)")
        
        return report


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Documentation and Type Checking Validator")
    parser.add_argument("--output", "-o", default="validation_report.json",
                       help="Output file for validation report")
    parser.add_argument("--workspace", "-w", default="/workspace",
                       help="Workspace directory path")
    parser.add_argument("--verbose", "-v", action="store_true",
                       help="Enable verbose logging")
    
    args = parser.parse_args()
    
    # Setup logging
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Create validator and run checks
    validator = DocumentationValidator(args.workspace)
    results = validator.run_all_checks()
    
    # Generate report
    report = validator.generate_report(args.output)
    
    # Exit with error code if any checks failed
    if report['summary']['failed'] > 0:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
