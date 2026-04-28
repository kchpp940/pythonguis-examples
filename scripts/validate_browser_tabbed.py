#!/usr/bin/env python3
"""
Quality validation script for browser_tabbed demos.
Checks that PyQt6 and PySide6 implementations are consistent
and free from known anti-patterns.
"""

import ast
import os
import re
import sys
from collections import defaultdict
from typing import Any, Dict, List, Set, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PYQT6_PATH = os.path.join(PROJECT_ROOT, "pyqt6", "demos", "browser_tabbed", "main.py")
PYSIDE6_PATH = os.path.join(PROJECT_ROOT, "pyside6", "demos", "browser_tabbed", "main.py")


class ValidationError(Exception):
    """Raised when validation fails."""

    pass


class BrowserTabbedValidator:
    """Validator for browser_tabbed demo implementations."""

    QT_BINDING_PATTERNS = [
        re.compile(r"^from PyQt6\."),
        re.compile(r"^from PySide6\."),
        re.compile(r"^import PyQt6"),
        re.compile(r"^import PySide6"),
    ]

    CRITICAL_METHODS = {
        "MainWindow": [
            "__init__",
            "add_new_tab",
            "tab_open_doubleclick",
            "current_tab_changed",
            "close_current_tab",
            "update_title",
            "navigate_mozarella",
            "about",
            "open_file",
            "save_file",
            "print_page",
            "navigate_home",
            "navigate_to_url",
            "update_urlbar",
        ],
        "AboutDialog": ["__init__"],
    }

    REQUIRED_STRINGS = [
        'addMenu("&File")',
        'addMenu("&Help")',
        "QToolBar",
        "QShortcut",
        "QKeySequence",
        "tabBarDoubleClicked",
        "currentChanged",
        "tabCloseRequested",
    ]

    def __init__(self, pyqt6_path: str, pyside6_path: str):
        self.pyqt6_path = pyqt6_path
        self.pyside6_path = pyside6_path
        self.pyqt6_content = ""
        self.pyside6_content = ""
        self.pyqt6_ast: Any = None
        self.pyside6_ast: Any = None
        self.errors: List[str] = []
        self.warnings: List[str] = []

    def validate(self) -> bool:
        """Run all validation checks."""
        self._load_files()
        self._parse_ast()
        self._check_structure_consistency()
        self._check_methods_exist()
        self._check_required_strings()
        self._check_signal_connections_consistency()
        self._check_known_anti_patterns()

        if self.warnings:
            print("\n=== WARNINGS ===")
            for warning in self.warnings:
                print(f"⚠ {warning}")

        if self.errors:
            print("\n=== VALIDATION FAILED ===")
            for error in self.errors:
                print(f"✗ {error}")
            return False

        print("\n=== VALIDATION PASSED ===")
        return True

    def _load_files(self) -> None:
        """Load file contents."""
        for path, name in [(self.pyqt6_path, "PyQt6"), (self.pyside6_path, "PySide6")]:
            if not os.path.exists(path):
                raise ValidationError(f"{name} file not found: {path}")
            with open(path, "r") as f:
                content = f.read()
            if name == "PyQt6":
                self.pyqt6_content = content
            else:
                self.pyside6_content = content

    def _parse_ast(self) -> None:
        """Parse AST from file contents."""
        try:
            self.pyqt6_ast = ast.parse(self.pyqt6_content)
        except SyntaxError as e:
            raise ValidationError(f"PyQt6 AST parsing failed: {e}")

        try:
            self.pyside6_ast = ast.parse(self.pyside6_content)
        except SyntaxError as e:
            raise ValidationError(f"PySide6 AST parsing failed: {e}")

    def _normalize_content(self, content: str) -> str:
        """Normalize content by replacing Qt binding specific imports."""
        lines = content.split("\n")
        normalized_lines = []
        for line in lines:
            normalized_line = line
            for pattern in [r"PyQt6", r"PySide6"]:
                normalized_line = re.sub(pattern, "QT_BINDING", normalized_line)
            normalized_lines.append(normalized_line)
        return "\n".join(normalized_lines)

    def _check_structure_consistency(self) -> None:
        """Check that structure is consistent beyond Qt bindings."""
        pyqt6_normalized = self._normalize_content(self.pyqt6_content)
        pyside6_normalized = self._normalize_content(self.pyside6_content)

        if pyqt6_normalized != pyside6_normalized:
            self.errors.append(
                "Structural inconsistency detected between PyQt6 and PySide6 implementations "
                "(beyond Qt binding imports)"
            )

    def _get_class_methods(self, tree: Any) -> Dict[str, Set[str]]:
        """Extract class methods from AST."""
        class_methods: Dict[str, Set[str]] = defaultdict(set)
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                class_name = node.name
                for body_node in node.body:
                    if isinstance(body_node, ast.FunctionDef):
                        class_methods[class_name].add(body_node.name)
        return dict(class_methods)

    def _check_methods_exist(self) -> None:
        """Check that critical methods exist in both implementations."""
        pyqt6_methods = self._get_class_methods(self.pyqt6_ast)
        pyside6_methods = self._get_class_methods(self.pyside6_ast)

        for class_name, expected_methods in self.CRITICAL_METHODS.items():
            for impl_name, impl_methods in [("PyQt6", pyqt6_methods), ("PySide6", pyside6_methods)]:
                if class_name not in impl_methods:
                    self.errors.append(f"{impl_name}: Class '{class_name}' not found")
                    continue

                for method in expected_methods:
                    if method not in impl_methods[class_name]:
                        self.errors.append(
                            f"{impl_name}: Critical method '{class_name}.{method}' not found"
                        )

        if pyqt6_methods != pyside6_methods:
            self.errors.append("Method sets differ between PyQt6 and PySide6 implementations")

    def _check_required_strings(self) -> None:
        """Check that required strings exist in both implementations."""
        for required_string in self.REQUIRED_STRINGS:
            for impl_name, content in [("PyQt6", self.pyqt6_content), ("PySide6", self.pyside6_content)]:
                if required_string not in content:
                    self.errors.append(
                        f"{impl_name}: Required string '{required_string}' not found"
                    )

    def _extract_signal_connections(self, content: str) -> Set[str]:
        """Extract signal connections from content."""
        connections: Set[str] = set()
        pattern = re.compile(r'\.(\w+)\.connect\(')

        for line in content.split("\n"):
            match = pattern.search(line)
            if match:
                signal = match.group(1)
                connections.add(signal)

        return connections

    def _check_signal_connections_consistency(self) -> None:
        """Check signal connections are consistent between implementations."""
        pyqt6_connections = self._extract_signal_connections(self.pyqt6_content)
        pyside6_connections = self._extract_signal_connections(self.pyside6_content)

        if pyqt6_connections != pyside6_connections:
            self.errors.append(
                "Signal connections differ between PyQt6 and PySide6 implementations. "
                f"PyQt6: {pyqt6_connections}, PySide6: {pyside6_connections}"
            )

    def _check_known_anti_patterns(self) -> None:
        """Check for known anti-patterns and bugs."""
        for impl_name, content in [("PyQt6", self.pyqt6_content), ("PySide6", self.pyside6_content)]:
            self_browser_pattern = re.compile(r'self\.browser\.')
            if self_browser_pattern.search(content):
                self.errors.append(
                    f"{impl_name}: Found 'self.browser.' - this is a critical bug! "
                    f"'self.browser' is not defined but is referenced. "
                    f"Check print_page() method - it should use self.tabs.currentWidget() instead."
                )

            tab_index_pattern = re.compile(r',\s*i\s*=\s*i\s*[,)]')
            if tab_index_pattern.search(content):
                self.errors.append(
                    f"{impl_name}: Found fixed tab index capture pattern ('i=i'). "
                    f"This is a known anti-pattern that can cause bugs when tabs are closed and reopened. "
                    f"Use self.tabs.indexOf(browser) to dynamically get the tab index instead."
                )


def main() -> int:
    """Main entry point."""
    validator = BrowserTabbedValidator(PYQT6_PATH, PYSIDE6_PATH)

    try:
        success = validator.validate()
        return 0 if success else 1
    except ValidationError as e:
        print(f"Error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
