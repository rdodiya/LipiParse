"""Root conftest: the options of the contract suite must live at the rootdir so every invocation sees them."""
KINDS = ("ocr", "document", "export", "policy", "compare")


def pytest_addoption(parser):
    parser.addoption("--base-url", default=None, help="URL of a running module to check; without it the suite checks the built-in stubs")
    parser.addoption("--kind", default=None, choices=KINDS, help="Module kind of --base-url (required with --base-url)")
