import sqlite3
import sys


def test_python_version():
    # transformers/torch are most reliable on 3.10-3.12
    assert sys.version_info >= (3, 10)


def test_src_package_importable():
    import src  # works because of src/__init__.py + pytest.ini pythonpath
    assert src is not None


def test_sqlite_available():
    conn = sqlite3.connect(":memory:")  # temporary in-memory database
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.execute("INSERT INTO t VALUES (1)")
    assert conn.execute("SELECT x FROM t").fetchone()[0] == 1
    conn.close()