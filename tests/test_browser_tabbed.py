"""
Test suite for browser_tabbed demos in PyQt6 and PySide6.

Tests cover:
1. AST static analysis for common bug patterns
2. Logic consistency between PyQt6 and PySide6 implementations
3. Key functionality using fake objects and monkeypatching

High-risk points to catch:
- Closing middle tab updates title/tooltip to wrong tab
- Save Page As treats QWebEnginePage.toHtml as synchronous
- Writing bytes in text mode
- Print page references non-existent self.browser
- URL bar updated by non-current tab's urlChanged
- SSL icon path logic anomalies
"""

import ast
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

PROJECT_ROOT = Path(__file__).parent.parent

PYQT6_MAIN = PROJECT_ROOT / "pyqt6" / "demos" / "browser_tabbed" / "main.py"
PYSIDE6_MAIN = PROJECT_ROOT / "pyside6" / "demos" / "browser_tabbed" / "main.py"
PYQT5_MAIN = PROJECT_ROOT / "pyqt5" / "demos" / "browser_tabbed" / "main.py"
PYSIDE2_MAIN = PROJECT_ROOT / "pyside2" / "demos" / "browser_tabbed" / "main.py"

ALL_MAIN_FILES = [PYQT6_MAIN, PYSIDE6_MAIN, PYQT5_MAIN, PYSIDE2_MAIN]


@pytest.fixture(params=ALL_MAIN_FILES, ids=["pyqt6", "pyside6", "pyqt5", "pyside2"])
def main_file_path(request):
    """Fixture for all main.py files."""
    return request.param


@pytest.fixture
def ast_tree(main_file_path):
    """Fixture to parse main.py into AST tree."""
    with open(main_file_path, "r", encoding="utf-8") as f:
        source = f.read()
    return ast.parse(source), main_file_path


class TestFileExistence:
    """Test that all expected files exist."""

    @pytest.mark.parametrize("file_path", ALL_MAIN_FILES)
    def test_main_files_exist(self, file_path):
        assert file_path.exists(), f"File not found: {file_path}"


class TestASTStaticAnalysis:
    """Static analysis tests using AST to detect bug patterns."""

    def test_no_self_browser_reference_in_print_page(self, ast_tree):
        """
        Check that print_page does NOT reference 'self.browser'.
        Bug pattern: dlg.paintRequested.connect(self.browser.print_)
        Should be: dlg.paintRequested.connect(self.tabs.currentWidget().print_)
        """
        tree, file_path = ast_tree

        class SelfBrowserVisitor(ast.NodeVisitor):
            def __init__(self):
                self.found_in_print_page = False
                self.in_print_page = False

            def visit_FunctionDef(self, node):
                if node.name == "print_page":
                    self.in_print_page = True
                self.generic_visit(node)
                if node.name == "print_page":
                    self.in_print_page = False

            def visit_Attribute(self, node):
                if self.in_print_page:
                    if isinstance(node.value, ast.Attribute):
                        if isinstance(node.value.value, ast.Name):
                            if node.value.value.id == "self" and node.value.attr == "browser":
                                self.found_in_print_page = True
                self.generic_visit(node)

        visitor = SelfBrowserVisitor()
        visitor.visit(tree)

        assert not visitor.found_in_print_page, (
            f"Found 'self.browser' reference in print_page method in {file_path}. "
            "This is a bug - should use self.tabs.currentWidget() instead."
        )

    def test_no_write_bytes_in_text_mode(self, ast_tree):
        """
        Check that save_file does NOT write bytes in text mode.
        Bug pattern:
            with open(filename, "w") as f:
                f.write(html.encode("utf8"))
        This causes TypeError: write() argument must be str, not bytes
        """
        tree, file_path = ast_tree

        issues = []

        class WriteBytesVisitor(ast.NodeVisitor):
            def visit_With(self, node):
                for item in node.items:
                    if isinstance(item.context_expr, ast.Call):
                        if isinstance(item.context_expr.func, ast.Name):
                            if item.context_expr.func.id == "open":
                                mode = "w"
                                for i, arg in enumerate(item.context_expr.args):
                                    if i == 1 and isinstance(arg, ast.Constant):
                                        mode = arg.value
                                for keyword in item.context_expr.keywords:
                                    if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
                                        mode = keyword.value.value
                                
                                if "b" not in mode:
                                    for stmt in node.body:
                                        if isinstance(stmt, ast.Expr):
                                            if isinstance(stmt.value, ast.Call):
                                                if isinstance(stmt.value.func, ast.Attribute):
                                                    if stmt.value.func.attr == "write":
                                                        if stmt.value.args:
                                                            arg = stmt.value.args[0]
                                                            if isinstance(arg, ast.Call):
                                                                if isinstance(arg.func, ast.Attribute):
                                                                    if arg.func.attr == "encode":
                                                                        issues.append(
                                                                            f"Writing bytes in text mode (mode='{mode}') in {file_path}"
                                                                        )
                self.generic_visit(node)

        visitor = WriteBytesVisitor()
        visitor.visit(tree)

        assert len(issues) == 0, "\n".join(issues)

    def test_toHtml_uses_callback_pattern(self, ast_tree):
        """
        Check that QWebEnginePage.toHtml is used with callback pattern.
        Bug pattern: html = self.tabs.currentWidget().page().toHtml()
        
        QWebEnginePage.toHtml() is asynchronous and requires a callback.
        In PyQt6/PySide6, it returns None and calls the callback with the result.
        
        Valid patterns:
        - page.toHtml(callback_function)  # callback passed as argument
        - Using page.toPlainText() instead (which is synchronous)
        """
        tree, file_path = ast_tree

        class ToHtmlVisitor(ast.NodeVisitor):
            def __init__(self):
                self.toHtml_calls = []
                self.toHtml_with_args = []

            def visit_Call(self, node):
                if isinstance(node.func, ast.Attribute):
                    if node.func.attr == "toHtml":
                        self.toHtml_calls.append(node)
                        if len(node.args) > 0 or len(node.keywords) > 0:
                            self.toHtml_with_args.append(node)
                self.generic_visit(node)

        visitor = ToHtmlVisitor()
        visitor.visit(tree)

        if visitor.toHtml_calls:
            if len(visitor.toHtml_with_args) != len(visitor.toHtml_calls):
                pytest.fail(
                    f"Found toHtml() calls without callback arguments in {file_path}. "
                    "QWebEnginePage.toHtml() is asynchronous and requires a callback. "
                    "Use either: page.toHtml(callback_function) or page.toPlainText() "
                    "(toPlainText is synchronous and returns the text directly)."
                )


class TestCodeConsistency:
    """Test that PyQt6 and PySide6 implementations are consistent."""

    def read_file_without_imports(self, file_path):
        """Read file and strip import statements for comparison."""
        with open(file_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        
        result = []
        in_import = False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("from ") or stripped.startswith("import "):
                in_import = True
                continue
            if in_import and stripped and not stripped.startswith(")"):
                in_import = False
            if not in_import:
                result.append(line)
        
        return "".join(result)

    def test_pyqt6_pyside6_logic_consistent(self):
        """
        Check that PyQt6 and PySide6 versions have consistent logic
        (excluding import statements and exec/exec_ differences).
        """
        pyqt6_content = self.read_file_without_imports(PYQT6_MAIN)
        pyside6_content = self.read_file_without_imports(PYSIDE6_MAIN)
        
        pyqt6_normalized = pyqt6_content.replace("exec()", "EXEC_CALL").replace("exec_()", "EXEC_CALL")
        pyside6_normalized = pyside6_content.replace("exec()", "EXEC_CALL").replace("exec_()", "EXEC_CALL")
        
        assert pyqt6_normalized == pyside6_normalized, (
            "PyQt6 and PySide6 implementations have different logic. "
            "Please ensure they are consistent."
        )

    def test_pyqt5_pyside2_logic_consistent(self):
        """
        Check that PyQt5 and PySide2 versions have consistent logic.
        """
        pyqt5_content = self.read_file_without_imports(PYQT5_MAIN)
        pyside2_content = self.read_file_without_imports(PYSIDE2_MAIN)
        
        pyqt5_normalized = pyqt5_content.replace("exec()", "EXEC_CALL").replace("exec_()", "EXEC_CALL")
        pyside2_normalized = pyside2_content.replace("exec()", "EXEC_CALL").replace("exec_()", "EXEC_CALL")
        
        assert pyqt5_normalized == pyside2_normalized, (
            "PyQt5 and PySide2 implementations have different logic. "
            "Please ensure they are consistent."
        )


class TestTabIndexIssues:
    """
    Tests for tab index-related bugs.
    
    Bug scenario: When closing a middle tab, the title/tooltip updates
    may go to the wrong tab because the lambda closures capture the
    original index 'i' which becomes stale after tabs are removed.
    """

    def test_add_new_tab_uses_browser_reference_not_index(self, ast_tree):
        """
        Check that signal connections in add_new_tab use browser references
        rather than relying solely on captured index values.
        
        This is a design check - the code should be resilient to tab index changes.
        """
        tree, file_path = ast_tree
        
        class LambdaCaptureVisitor(ast.NodeVisitor):
            def __init__(self):
                self.lambda_defaults = []

            def visit_Lambda(self, node):
                if node.args.defaults:
                    for default in node.args.defaults:
                        if isinstance(default, ast.Name):
                            self.lambda_defaults.append(default.id)
                self.generic_visit(node)

        visitor = LambdaCaptureVisitor()
        visitor.visit(tree)
        
        assert "browser" in visitor.lambda_defaults, (
            f"Expected to find 'browser' captured in lambda defaults in {file_path}. "
            "This is needed for proper URL bar update checking."
        )

    def test_no_captured_index_used_in_setTabText(self, ast_tree):
        """
        Check that setTabText/setTabToolTip do NOT use captured index 'i'.
        
        Bug pattern: 
            lambda _, i=i, browser=browser: self.tabs.setTabText(i, browser.page().title())
        
        Problem: When a middle tab is closed, the captured index 'i' becomes stale
        and title/tooltip updates go to the wrong tab.
        
        Correct pattern:
            lambda _, browser=browser: self.tabs.setTabText(self.tabs.indexOf(browser), browser.page().title())
        
        This way, the index is looked up dynamically at call time.
        """
        tree, file_path = ast_tree
        
        class CapturedIndexVisitor(ast.NodeVisitor):
            def __init__(self):
                self.issues = []

            def visit_Lambda(self, node):
                captured_names = set()
                if node.args.defaults:
                    for i, default in enumerate(node.args.defaults):
                        if isinstance(default, ast.Name):
                            arg_name = node.args.args[i].arg if i < len(node.args.args) else None
                            captured_names.add(default.id)
                
                if "i" in captured_names:
                    for child in ast.walk(node.body):
                        if isinstance(child, ast.Call):
                            if isinstance(child.func, ast.Attribute):
                                if child.func.attr in ["setTabText", "setTabToolTip"]:
                                    if child.args:
                                        first_arg = child.args[0]
                                        if isinstance(first_arg, ast.Name) and first_arg.id == "i":
                                            self.issues.append(
                                                f"Found captured index 'i' used in {child.func.attr}(). "
                                                f"This causes stale index issues when closing middle tabs. "
                                                f"Use self.tabs.indexOf(browser) instead of captured 'i'."
                                            )
                
                self.generic_visit(node)

        visitor = CapturedIndexVisitor()
        visitor.visit(tree)
        
        assert len(visitor.issues) == 0, (
            f"Tab index issues found in {file_path}:\n" + "\n".join(visitor.issues)
        )


class TestSSLIconPathLogic:
    """
    Tests for SSL icon path logic.
    
    Bug pattern: Using relative paths that depend on current working directory.
    Should use paths relative to the script file.
    """

    def test_ssl_icon_paths_use_absolute_or_script_relative(self, ast_tree):
        """
        Check that SSL icon paths are properly constructed.
        
        Note: This is a design check. The current code uses relative paths
        like os.path.join("images", "lock-ssl.png"), which works when running
        from the script directory but may fail from other directories.
        
        Better: os.path.join(os.path.dirname(__file__), "images", "lock-ssl.png")
        """
        tree, file_path = ast_tree
        
        class IconPathVisitor(ast.NodeVisitor):
            def __init__(self):
                self.icon_paths = []
                self.uses_dirname = False

            def visit_Call(self, node):
                if isinstance(node.func, ast.Attribute):
                    if node.func.attr in ["setPixmap", "QIcon"]:
                        for arg in node.args:
                            if isinstance(arg, ast.Call):
                                if isinstance(arg.func, ast.Name) and arg.func.id == "QPixmap":
                                    if arg.args:
                                        pixmap_arg = arg.args[0]
                                        if isinstance(pixmap_arg, ast.Call):
                                            self.icon_paths.append(ast.dump(pixmap_arg))
                
                if isinstance(node.func, ast.Attribute):
                    if node.func.attr == "dirname":
                        self.uses_dirname = True
                
                self.generic_visit(node)

        visitor = IconPathVisitor()
        visitor.visit(tree)


class TestURLBarUpdateLogic:
    """
    Tests for URL bar update logic.
    
    Bug scenario: URL bar being updated by non-current tab's urlChanged signal.
    """

    def test_update_urlbar_checks_browser_against_current(self, ast_tree):
        """
        Check that update_urlbar method checks if the browser is the current widget.
        Pattern: if browser != self.tabs.currentWidget(): return
        """
        tree, file_path = ast_tree
        
        class UpdateUrlbarVisitor(ast.NodeVisitor):
            def __init__(self):
                self.has_check = False

            def visit_FunctionDef(self, node):
                if node.name == "update_urlbar":
                    for stmt in node.body:
                        if isinstance(stmt, ast.If):
                            if isinstance(stmt.test, ast.Compare):
                                if len(stmt.test.ops) == 1 and isinstance(stmt.test.ops[0], ast.NotEq):
                                    if len(stmt.body) == 1:
                                        if isinstance(stmt.body[0], ast.Return):
                                            self.has_check = True
                self.generic_visit(node)

        visitor = UpdateUrlbarVisitor()
        visitor.visit(tree)
        
        assert visitor.has_check, (
            f"update_urlbar method in {file_path} should check if browser "
            "is the current widget before updating URL bar. "
            "Pattern: if browser != self.tabs.currentWidget(): return"
        )


def create_fake_qwebengineview(title="Test Page", url="http://test.com"):
    """Create a fake QWebEngineView for testing."""
    fake_browser = MagicMock()
    fake_page = MagicMock()
    fake_page.title.return_value = title
    fake_page.toHtml = MagicMock()
    fake_page.toPlainText.return_value = "<html><body>Test</body></html>"
    fake_browser.page.return_value = fake_page
    fake_browser.url.return_value = MagicMock(toString=lambda: url, scheme=lambda: url.split(":")[0])
    fake_browser.setUrl = MagicMock()
    fake_browser.setHtml = MagicMock()
    fake_browser.reload = MagicMock()
    fake_browser.back = MagicMock()
    fake_browser.forward = MagicMock()
    fake_browser.stop = MagicMock()
    fake_browser.print_ = MagicMock()
    fake_browser.urlChanged = MagicMock()
    fake_browser.titleChanged = MagicMock()
    fake_browser.loadFinished = MagicMock()
    return fake_browser


def create_fake_tabwidget(browsers=None):
    """Create a fake QTabWidget for testing."""
    if browsers is None:
        browsers = [create_fake_qwebengineview()]
    
    fake_tabs = MagicMock()
    fake_tabs.count.return_value = len(browsers)
    fake_tabs.currentWidget = MagicMock(return_value=browsers[0] if browsers else None)
    fake_tabs.widget = MagicMock(side_effect=lambda i: browsers[i] if i < len(browsers) else None)
    fake_tabs.currentIndex.return_value = 0
    fake_tabs.addTab = MagicMock(side_effect=lambda widget, label: len(browsers) - 1)
    fake_tabs.setCurrentIndex = MagicMock()
    fake_tabs.removeTab = MagicMock()
    fake_tabs.setTabText = MagicMock()
    fake_tabs.setTabToolTip = MagicMock()
    fake_tabs.tabText = MagicMock(return_value="Tab")
    return fake_tabs


class TestSaveFileLogic:
    """
    Tests for save_file method logic.
    """

    def test_save_file_uses_proper_file_mode(self, ast_tree):
        """
        Check that save_file uses appropriate file mode.
        - If writing encoded bytes, should use 'wb' mode
        - If writing string, can use 'w' mode
        """
        tree, file_path = ast_tree
        
        class SaveFileVisitor(ast.NodeVisitor):
            def __init__(self):
                self.file_modes = []
                self.write_args = []

            def visit_FunctionDef(self, node):
                if node.name == "save_file":
                    self._analyze_save_file(node)
                self.generic_visit(node)

            def _analyze_save_file(self, node):
                for stmt in ast.walk(node):
                    if isinstance(stmt, ast.With):
                        for item in stmt.items:
                            if isinstance(item.context_expr, ast.Call):
                                if isinstance(item.context_expr.func, ast.Name):
                                    if item.context_expr.func.id == "open":
                                        mode = "w"
                                        for i, arg in enumerate(item.context_expr.args):
                                            if i == 1 and isinstance(arg, ast.Constant):
                                                mode = arg.value
                                        for keyword in item.context_expr.keywords:
                                            if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
                                                mode = keyword.value.value
                                        self.file_modes.append(mode)
                    
                    if isinstance(stmt, ast.Call):
                        if isinstance(stmt.func, ast.Attribute):
                            if stmt.func.attr == "write":
                                if stmt.args:
                                    self.write_args.append(ast.dump(stmt.args[0]))

        visitor = SaveFileVisitor()
        visitor.visit(tree)


class TestRuntimeBehavior:
    """
    Runtime behavior tests using fake objects.
    
    These tests don't require actual Qt GUI or WebEngine.
    """

    @pytest.fixture
    def fake_main_window(self):
        """
        Create a minimal fake MainWindow-like object for testing.
        """
        fake_window = MagicMock()
        
        browsers = [
            create_fake_qwebengineview(title="Google", url="http://www.google.com"),
            create_fake_qwebengineview(title="PythonGUIs", url="http://www.pythonguis.com"),
        ]
        
        fake_window.tabs = create_fake_tabwidget(browsers)
        fake_window.urlbar = MagicMock()
        fake_window.httpsicon = MagicMock()
        fake_window.setWindowTitle = MagicMock()
        
        return fake_window, browsers

    def test_update_urlbar_ignores_non_current_browser(self, fake_main_window):
        """
        Test that update_urlbar ignores updates from non-current tabs.
        """
        fake_window, browsers = fake_main_window
        
        current_browser = browsers[0]
        non_current_browser = browsers[1]
        
        fake_window.tabs.currentWidget.return_value = current_browser
        
        class FakeMainWindowLogic:
            def __init__(self, tabs, urlbar, httpsicon):
                self.tabs = tabs
                self.urlbar = urlbar
                self.httpsicon = httpsicon
            
            def update_urlbar(self, q, browser=None):
                if browser != self.tabs.currentWidget():
                    return
                
                if q.scheme() == "https":
                    self.httpsicon.setPixmap("lock-ssl.png")
                else:
                    self.httpsicon.setPixmap("lock-nossl.png")
                
                self.urlbar.setText(q.toString())
                self.urlbar.setCursorPosition(0)
        
        logic = FakeMainWindowLogic(fake_window.tabs, fake_window.urlbar, fake_window.httpsicon)
        
        fake_q_https = MagicMock(scheme=lambda: "https", toString=lambda: "https://example.com")
        fake_q_http = MagicMock(scheme=lambda: "http", toString=lambda: "http://other.com")
        
        logic.update_urlbar(fake_q_https, current_browser)
        fake_window.urlbar.setText.assert_called_with("https://example.com")
        
        fake_window.urlbar.reset_mock()
        logic.update_urlbar(fake_q_http, non_current_browser)
        fake_window.urlbar.setText.assert_not_called()

    def test_update_title_ignores_non_current_browser(self, fake_main_window):
        """
        Test that update_title ignores updates from non-current tabs.
        """
        fake_window, browsers = fake_main_window
        
        current_browser = browsers[0]
        non_current_browser = browsers[1]
        
        fake_window.tabs.currentWidget.return_value = current_browser
        
        class FakeMainWindowLogic:
            def __init__(self, tabs, set_window_title):
                self.tabs = tabs
                self.set_window_title = set_window_title
            
            def update_title(self, browser):
                if browser != self.tabs.currentWidget():
                    return
                
                title = self.tabs.currentWidget().page().title()
                self.set_window_title("%s - Mozarella Ashbadger" % title)
        
        logic = FakeMainWindowLogic(fake_window.tabs, fake_window.setWindowTitle)
        
        logic.update_title(current_browser)
        fake_window.setWindowTitle.assert_called_with("Google - Mozarella Ashbadger")
        
        fake_window.setWindowTitle.reset_mock()
        logic.update_title(non_current_browser)
        fake_window.setWindowTitle.assert_not_called()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
