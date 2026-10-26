"""
Startup check: refuse to let a Python/Django combination fail silently.

Django releases only support specific Python versions. Running newer Python on
an older Django doesn't fail at startup -- it fails later, in odd places. Real
example found in this project: Python 3.14 with Django 5.0.x breaks the
template engine's Context copying (`'super' object has no attribute 'dicts'`),
which crashes EVERY Django admin list/change page and Django's own test client,
while ordinary pages keep working. Nothing tells you why. This check does.

Supported pairs (from Django's release notes):
  Django 5.0       -> Python 3.10-3.12
  Django 5.1       -> Python 3.10-3.13
  Django 5.2 (LTS) -> Python 3.10-3.13, and 3.14 from Django 5.2.8
"""

import sys

import django
from django.core.checks import Tags, Warning, register


def _problem(py, dj):
    if py >= (3, 14) and dj < (5, 2, 8):
        return "Python 3.14 needs Django 5.2.8 or newer"
    if py >= (3, 13) and dj < (5, 1):
        return "Python 3.13 needs Django 5.1 or newer"
    return None


@register(Tags.compatibility)
def python_django_compatibility(app_configs, **kwargs):
    py = sys.version_info[:3]
    problem = _problem(py[:2], django.VERSION[:3])
    if not problem:
        return []
    return [Warning(
        f"Django {django.get_version()} is not supported on Python {py[0]}.{py[1]}.{py[2]} -- {problem}.",
        hint="Run: pip install --upgrade \"Django>=5.2.8,<5.3\"   (or use Python 3.12 / 3.13). "
             "Until then expect crashes in the Django admin and in `manage.py test`.",
        id="ibeitbridge.W001",
    )]
