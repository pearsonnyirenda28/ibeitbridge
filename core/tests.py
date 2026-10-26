from unittest import mock

from django.test import SimpleTestCase

from . import checks


class PythonDjangoCompatibilityCheckTests(SimpleTestCase):
    def test_flags_python_314_on_old_django(self):
        self.assertIn("5.2.8", checks._problem((3, 14), (5, 0, 14)))
        self.assertIn("5.2.8", checks._problem((3, 14), (5, 2, 7)))

    def test_flags_python_313_on_django_50(self):
        self.assertIn("5.1", checks._problem((3, 13), (5, 0, 14)))

    def test_accepts_supported_pairs(self):
        for py, dj in (((3, 12), (5, 0, 14)), ((3, 12), (5, 2, 18)), ((3, 13), (5, 1, 0)),
                       ((3, 13), (5, 2, 0)), ((3, 14), (5, 2, 8)), ((3, 14), (5, 2, 18))):
            self.assertIsNone(checks._problem(py, dj), (py, dj))

    def test_check_emits_a_warning_with_a_fix_hint(self):
        with mock.patch("core.checks.sys") as fake_sys, mock.patch("core.checks.django") as fake_dj:
            fake_sys.version_info = (3, 14, 6, "final", 0)
            fake_dj.VERSION = (5, 0, 14, "final", 0)
            fake_dj.get_version.return_value = "5.0.14"
            out = checks.python_django_compatibility(None)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].id, "ibeitbridge.W001")
        self.assertIn("Django>=5.2.8", out[0].hint)
