"""
Master Test Runner.
Executes all test suites in order and prints a comprehensive summary.
"""

import unittest
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from tests.test_extraction import TestExtractionAndDetection
from tests.test_classification import TestClassification
from tests.test_critical_workflows import TestCriticalWorkflows
from tests.test_security import (
    TestHtmlEscape,
    TestSanitizeFilename,
    TestValidateFileMagic,
    TestValidateSessionPath,
    TestSessionLimits,
)
from tests.test_export import (
    TestDocxGenerator,
    TestExcelGenerator,
    TestAllFormatsContainEventName,
)
from tests.test_keyword_import import (
    TestCSVImport,
    TestJSONRoundtrip,
    TestCSVExport,
    TestCustomCategoryClassification,
)
from tests.test_smoke_full_workflow import TestSmokeFullWorkflow

if __name__ == "__main__":
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # Core pipeline tests
    suite.addTests(loader.loadTestsFromTestCase(TestExtractionAndDetection))
    suite.addTests(loader.loadTestsFromTestCase(TestClassification))
    suite.addTests(loader.loadTestsFromTestCase(TestCriticalWorkflows))

    # Security tests
    suite.addTests(loader.loadTestsFromTestCase(TestHtmlEscape))
    suite.addTests(loader.loadTestsFromTestCase(TestSanitizeFilename))
    suite.addTests(loader.loadTestsFromTestCase(TestValidateFileMagic))
    suite.addTests(loader.loadTestsFromTestCase(TestValidateSessionPath))
    suite.addTests(loader.loadTestsFromTestCase(TestSessionLimits))

    # Export format tests
    suite.addTests(loader.loadTestsFromTestCase(TestDocxGenerator))
    suite.addTests(loader.loadTestsFromTestCase(TestExcelGenerator))
    suite.addTests(loader.loadTestsFromTestCase(TestAllFormatsContainEventName))

    # Keyword import/export tests
    suite.addTests(loader.loadTestsFromTestCase(TestCSVImport))
    suite.addTests(loader.loadTestsFromTestCase(TestJSONRoundtrip))
    suite.addTests(loader.loadTestsFromTestCase(TestCSVExport))
    suite.addTests(loader.loadTestsFromTestCase(TestCustomCategoryClassification))

    # Full end-to-end smoke tests
    suite.addTests(loader.loadTestsFromTestCase(TestSmokeFullWorkflow))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    total = result.testsRun
    failures = len(result.failures)
    errors = len(result.errors)
    passed = total - failures - errors

    print("\n" + "=" * 60)
    if result.wasSuccessful():
        print(f"✅  ALL {total} TESTS PASSED — 100% PASS RATE")
        print("=" * 60)
        sys.exit(0)
    else:
        print(f"❌  {failures + errors} FAILURES/ERRORS out of {total} tests ({passed} passed)")
        print("=" * 60)
        sys.exit(1)
