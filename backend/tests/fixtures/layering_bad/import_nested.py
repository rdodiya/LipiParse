def late():
    from backend.modules.ocr_liteparse import app  # noqa: F401  (imports inside functions count too)
    return app
