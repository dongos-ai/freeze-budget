"""Check the sanitizer launcher without invoking make or copying market data."""

import os
import unittest
from unittest.mock import patch

from scripts import check_native


class NativeLauncher(unittest.TestCase):
    def test_staged_build_has_no_caller_import_path(self):
        with (
            patch.dict(os.environ, PYTHONPATH="external-checkout"),
            patch.object(check_native.shutil, "copyfile"),
            patch.object(check_native.shutil, "copytree"),
            patch.object(check_native.subprocess, "run") as run,
        ):
            check_native.main()
            run.assert_called_once()
            settings = run.call_args.kwargs
            self.assertNotEqual(settings["cwd"], check_native.ROOT)
            self.assertNotIn("PYTHONPATH", settings["env"])
            self.assertIn("halt_on_error=1", settings["env"]["UBSAN_OPTIONS"])
            self.assertEqual(os.environ["PYTHONPATH"], "external-checkout")
