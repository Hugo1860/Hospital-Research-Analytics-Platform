"""Test package marker and unittest discovery filter."""


def load_tests(loader, tests, pattern):
    """Limit unittest discovery to unittest-style modules.

    This keeps `python -m unittest discover` aligned with the project docs by
    excluding pytest-only modules such as `tests/test_api.py`.
    """
    return loader.discover(start_dir=__path__[0], pattern="test_*_unittest.py")
