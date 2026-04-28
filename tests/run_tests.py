#!/usr/bin/env python3
"""
Unified test runner for browser_tabbed demos.

Run all tests for PyQt6 and PySide6 browser_tabbed implementations.
"""

import sys
import subprocess
import argparse
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent


def run_command(cmd, cwd=None):
    """Run a command and return success status."""
    print(f"\n{'='*60}")
    print(f"Running: {' '.join(cmd)}")
    print('='*60)
    
    result = subprocess.run(cmd, cwd=cwd or PROJECT_ROOT)
    return result.returncode == 0


def run_pytest_tests():
    """Run pytest tests (only PyQt6/PySide6)."""
    return run_command([sys.executable, "-m", "pytest", "tests/test_browser_tabbed.py", "-v", "-k", "pyqt6 or pyside6 or TestCodeConsistency or TestRuntimeBehavior"])


def run_syntax_check():
    """Run syntax check on target main.py files (PyQt6/PySide6 only)."""
    files_to_check = [
        PROJECT_ROOT / "pyqt6" / "demos" / "browser_tabbed" / "main.py",
        PROJECT_ROOT / "pyside6" / "demos" / "browser_tabbed" / "main.py",
    ]
    
    all_ok = True
    for file_path in files_to_check:
        print(f"\nChecking syntax: {file_path}")
        result = subprocess.run([sys.executable, "-m", "py_compile", str(file_path)])
        if result.returncode != 0:
            all_ok = False
    
    return all_ok


def run_ast_check():
    """Run AST static analysis as a quick sanity check."""
    import ast
    
    files_to_check = [
        PROJECT_ROOT / "pyqt6" / "demos" / "browser_tabbed" / "main.py",
        PROJECT_ROOT / "pyside6" / "demos" / "browser_tabbed" / "main.py",
    ]
    
    all_ok = True
    for file_path in files_to_check:
        print(f"\nParsing AST: {file_path}")
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                source = f.read()
            ast.parse(source)
            print(f"  OK: AST parsed successfully")
        except SyntaxError as e:
            print(f"  ERROR: {e}")
            all_ok = False
    
    return all_ok


def main():
    parser = argparse.ArgumentParser(description="Run tests for browser_tabbed demos")
    parser.add_argument("--syntax-only", action="store_true", help="Only run syntax checks")
    parser.add_argument("--quick", action="store_true", help="Run quick tests only")
    
    args = parser.parse_args()
    
    print("="*60)
    print("Browser Tabbed Demo Test Suite")
    print("="*60)
    
    all_passed = True
    
    print("\n[1/3] Syntax Check")
    if not run_syntax_check():
        all_passed = False
    
    print("\n[2/3] AST Parse Check")
    if not run_ast_check():
        all_passed = False
    
    if not args.syntax_only:
        print("\n[3/3] Pytest Tests")
        if not run_pytest_tests():
            all_passed = False
    
    print("\n" + "="*60)
    if all_passed:
        print("ALL TESTS PASSED!")
        return 0
    else:
        print("SOME TESTS FAILED!")
        return 1


if __name__ == "__main__":
    sys.exit(main())
