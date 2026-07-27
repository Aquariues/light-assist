from __future__ import annotations

import contextlib
import io
import unittest

from light_assist.cli import main


class CliTests(unittest.TestCase):
    def test_root_without_command_displays_help(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = main([])
        self.assertEqual(result, 0)
        self.assertIn("report", output.getvalue())

    def test_report_requires_credentials(self) -> None:
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            result = main(["report", "--api-key", "", "--token", ""])
        self.assertEqual(result, 2)
        self.assertIn("TRELLO_API_KEY", errors.getvalue())

    def test_report_validates_positive_days(self) -> None:
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            result = main(
                ["report", "--api-key", "key", "--token", "token", "--mentions-days", "0"]
            )
        self.assertEqual(result, 2)
        self.assertIn("--mentions-days", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
