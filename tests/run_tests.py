#!/usr/bin/env python3
"""
Test Runner Script for FinSight AI Testing Framework

This script provides a comprehensive test runner with different execution modes
and generates detailed reports and analytics.
"""

import os
import sys
import subprocess
import argparse
import json
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional

class TestRunner:
    """Main test runner class for FinSight AI"""
    
    def __init__(self):
        self.project_root = Path(__file__).parent.parent
        self.tests_dir = Path(__file__).parent
        self.results_dir = self.tests_dir / "test_results"
        self.coverage_dir = self.results_dir / "coverage"
        self.reports_dir = self.results_dir / "reports"
        self.benchmarks_dir = self.results_dir / "benchmarks"
        
        # Ensure results directories exist
        for directory in [self.results_dir, self.coverage_dir, self.reports_dir, self.benchmarks_dir]:
            directory.mkdir(parents=True, exist_ok=True)
    
    def run_command(self, command: List[str], capture_output: bool = True) -> subprocess.CompletedProcess:
        """Execute a shell command"""
        print(f"Executing: {' '.join(command)}")
        return subprocess.run(
            command,
            capture_output=capture_output,
            text=True,
            cwd=self.project_root
        )
    
    def run_unit_tests(self, marker: Optional[str] = None, parallel: bool = False) -> Dict:
        """Run unit tests"""
        cmd = ["pytest"]
        
        if parallel:
            cmd.extend(["-n", "auto"])
        
        cmd.extend([
            "tests/unit",
            "--cov=.",
            "--cov-report=term-missing",
            "--cov-report=html",
            "--cov-report=xml",
            "--junit-xml=tests/test_results/reports/junit.xml",
            "--html=tests/test_results/reports/pytest_report.html",
            "--self-contained-html"
        ])
        
        if marker:
            cmd.extend(["-m", marker])
        
        cmd.extend(["-v", "--tb=short"])
        
        start_time = time.time()
        result = self.run_command(cmd)
        execution_time = time.time() - start_time
        
        return {
            "test_type": "unit",
            "command": " ".join(cmd),
            "execution_time": execution_time,
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "success": result.returncode == 0
        }
    
    def run_integration_tests(self, parallel: bool = False) -> Dict:
        """Run integration tests"""
        cmd = ["pytest"]
        
        if parallel:
            cmd.extend(["-n", "auto"])
        
        cmd.extend([
            "tests/integration",
            "--cov=.",
            "--cov-report=term-missing",
            "--cov-report=html",
            "--cov-report=xml",
            "--junit-xml=tests/test_results/reports/integration_junit.xml",
            "--html=tests/test_results/reports/integration_report.html",
            "--self-contained-html",
            "-m", "integration"
        ])
        
        start_time = time.time()
        result = self.run_command(cmd)
        execution_time = time.time() - start_time
        
        return {
            "test_type": "integration",
            "command": " ".join(cmd),
            "execution_time": execution_time,
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "success": result.returncode == 0
        }
    
    def run_performance_tests(self) -> Dict:
        """Run performance tests"""
        cmd = [
            "pytest",
            "tests/performance",
            "--benchmark-json=tests/test_results/benchmarks/benchmark_results.json",
            "--benchmark-html=tests/test_results/benchmarks/benchmark_report.html",
            "--benchmark-histogram=tests/test_results/benchmarks/histogram.png",
            "-m", "performance"
        ]
        
        start_time = time.time()
        result = self.run_command(cmd)
        execution_time = time.time() - start_time
        
        return {
            "test_type": "performance",
            "command": " ".join(cmd),
            "execution_time": execution_time,
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "success": result.returncode == 0
        }
    
    def run_all_tests(self, parallel: bool = False) -> Dict:
        """Run all tests"""
        cmd = ["pytest"]
        
        if parallel:
            cmd.extend(["-n", "auto"])
        
        cmd.extend([
            "tests",
            "--cov=.",
            "--cov-report=term-missing",
            "--cov-report=html",
            "--cov-report=xml",
            "--junit-xml=tests/test_results/reports/all_tests_junit.xml",
            "--html=tests/test_results/reports/all_tests_report.html",
            "--self-contained-html",
            "--cov-fail-under=75"
        ])
        
        start_time = time.time()
        result = self.run_command(cmd)
        execution_time = time.time() - start_time
        
        return {
            "test_type": "all",
            "command": " ".join(cmd),
            "execution_time": execution_time,
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "success": result.returncode == 0
        }
    
    def run_specific_module(self, module: str) -> Dict:
        """Run tests for a specific module"""
        cmd = [
            "pytest",
            f"tests/unit/test_{module}*.py",
            "--cov=.",
            "--cov-report=term-missing",
            "--junit-xml=tests/test_results/reports/module_{module}_junit.xml"
        ]
        
        start_time = time.time()
        result = self.run_command(cmd)
        execution_time = time.time() - start_time
        
        return {
            "test_type": f"module_{module}",
            "command": " ".join(cmd),
            "execution_time": execution_time,
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "success": result.returncode == 0
        }
    
    def generate_test_summary(self, results: List[Dict]) -> Dict:
        """Generate comprehensive test summary"""
        total_time = sum(r["execution_time"] for r in results)
        successful_tests = [r for r in results if r["success"]]
        failed_tests = [r for r in results if not r["success"]]
        
        summary = {
            "timestamp": datetime.now().isoformat(),
            "summary": {
                "total_tests_run": len(results),
                "successful_tests": len(successful_tests),
                "failed_tests": len(failed_tests),
                "total_execution_time": total_time,
                "overall_success": len(failed_tests) == 0
            },
            "test_results": results,
            "coverage_reports": {
                "html_report": f"file://{self.coverage_dir}/html/index.html",
                "xml_report": str(self.coverage_dir / "coverage.xml")
            },
            "test_reports": {
                "junit_report": str(self.reports_dir / "junit.xml"),
                "html_report": str(self.reports_dir / "pytest_report.html")
            },
            "benchmark_reports": {
                "json_report": str(self.benchmarks_dir / "benchmark_results.json"),
                "html_report": str(self.benchmarks_dir / "benchmark_report.html")
            }
        }
        
        # Save summary to JSON
        summary_file = self.results_dir / f"test_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(summary_file, "w") as f:
            json.dump(summary, f, indent=2)
        
        return summary
    
    def print_summary(self, summary: Dict):
        """Print test summary to console"""
        print("\n" + "="*80)
        print("FINIGHTS AI TEST EXECUTION SUMMARY")
        print("="*80)
        
        summary_info = summary["summary"]
        print(f"Timestamp: {summary_info['timestamp']}")
        print(f"Total Tests Run: {summary_info['total_tests_run']}")
        print(f"Successful Tests: {summary_info['successful_tests']}")
        print(f"Failed Tests: {summary_info['failed_tests']}")
        print(f"Total Execution Time: {summary_info['total_execution_time']:.2f} seconds")
        print(f"Overall Success: {'✅ YES' if summary_info['overall_success'] else '❌ NO'}")
        
        print(f"\nGenerated Reports:")
        print(f"Coverage HTML: {summary['coverage_reports']['html_report']}")
        print(f"Coverage XML: {summary['coverage_reports']['xml_report']}")
        print(f"Test Report HTML: {summary['test_reports']['html_report']}")
        
        if "benchmark_reports" in summary and summary["benchmark_reports"]["json_report"]:
            print(f"Benchmark JSON: {summary['benchmark_reports']['json_report']}")
            print(f"Benchmark HTML: {summary['benchmark_reports']['html_report']}")
        
        print(f"Summary JSON: {summary.get('summary_file', 'Not saved')}")
        print("\n" + "="*80)

def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description="FinSight AI Test Runner")
    parser.add_argument("--type", choices=["unit", "integration", "performance", "all"], 
                       default="all", help="Type of tests to run")
    parser.add_argument("--module", help="Run tests for specific module")
    parser.add_argument("--parallel", action="store_true", help="Run tests in parallel")
    parser.add_argument("--marker", help="Run tests with specific marker")
    parser.add_argument("--verbose", action="store_true", help="Verbose output")
    parser.add_argument("--no-coverage", action="store_true", help="Skip coverage reporting")
    parser.add_argument("--benchmark", action="store_true", help="Run with benchmarking")
    
    args = parser.parse_args()
    
    # Create test runner
    runner = TestRunner()
    results = []
    
    try:
        if args.module:
            print(f"Running tests for module: {args.module}")
            result = runner.run_specific_module(args.module)
            results.append(result)
        
        elif args.type == "unit":
            print("Running unit tests...")
            result = runner.run_unit_tests(marker=args.marker, parallel=args.parallel)
            results.append(result)
        
        elif args.type == "integration":
            print("Running integration tests...")
            result = runner.run_integration_tests(parallel=args.parallel)
            results.append(result)
        
        elif args.type == "performance":
            print("Running performance tests...")
            result = runner.run_performance_tests()
            results.append(result)
        
        else:  # all
            print("Running all tests...")
            result = runner.run_all_tests(parallel=args.parallel)
            results.append(result)
            
            # Also run performance tests if requested
            if args.benchmark:
                print("Running performance tests...")
                perf_result = runner.run_performance_tests()
                results.append(perf_result)
        
        # Generate and print summary
        summary = runner.generate_test_summary(results)
        runner.print_summary(summary)
        
        # Exit with appropriate code
        exit_code = 0 if summary["summary"]["overall_success"] else 1
        sys.exit(exit_code)
        
    except Exception as e:
        print(f"Error running tests: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()