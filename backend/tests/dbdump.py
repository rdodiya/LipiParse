"""core.db is SQLCipher: its file bytes are ciphertext, so "X is not stored" checks read the rows through the key instead."""


def db_text(store) -> str:
    """Every row of every table, as text (sqlcipher3 has no iterdump)."""
    with store._db() as db:
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        return "\n".join(repr(tuple(r)) for t in tables for r in db.execute(f'SELECT * FROM "{t}"'))
