import gzip

import pytest

from core.app import create_app
from core.config import Config
from core.storage import LocalStorage, StorageError
from tests.keys import FILE_KEY, OTHER_KEY


def test_stored_file_holds_no_readable_content(tmp_path):
    s = LocalStorage(tmp_path, FILE_KEY)
    data = b"Opening balance 1,24,500.00 " * 50
    s.put("t/job1", data)
    raw = (tmp_path / "t" / "job1.enc").read_bytes()
    assert raw[:4] == b"LPE1" and b"Opening" not in raw and s.get("t/job1") == data


def test_tampered_moved_or_wrong_key_fails(tmp_path):
    s = LocalStorage(tmp_path, FILE_KEY); s.put("t/job1", b"x" * 100)
    path = tmp_path / "t" / "job1.enc"
    good = path.read_bytes()
    (tmp_path / "t" / "job2.enc").write_bytes(good)            # moved to another job
    with pytest.raises(StorageError): s.get("t/job2")
    with pytest.raises(StorageError): LocalStorage(tmp_path, OTHER_KEY).get("t/job1")
    path.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))       # tampered
    with pytest.raises(StorageError): s.get("t/job1")
    path.write_bytes(b"LPE1")                                  # truncated
    with pytest.raises(StorageError): s.get("t/job1")


def test_rotation_reads_old_and_writes_new(tmp_path):
    LocalStorage(tmp_path, OTHER_KEY).put("t/old", b"old")
    both = LocalStorage(tmp_path, f"{FILE_KEY},{OTHER_KEY}")
    assert both.get("t/old") == b"old"
    both.put("t/new", b"new")
    assert LocalStorage(tmp_path, FILE_KEY).get("t/new") == b"new"


def test_old_plaintext_files_are_not_served(tmp_path):
    (tmp_path / "t").mkdir(parents=True)
    (tmp_path / "t" / "job1.gz").write_bytes(gzip.compress(b"plain"))
    with pytest.raises(FileNotFoundError): LocalStorage(tmp_path, FILE_KEY).get("t/job1")
    LocalStorage(tmp_path, FILE_KEY).delete("t/job1")          # retention can still remove it
    assert not (tmp_path / "t" / "job1.gz").exists()


def test_without_a_key_storage_only_deletes(tmp_path):
    s = LocalStorage(tmp_path)                                 # what retention builds
    with pytest.raises(StorageError): s.put("t/job1", b"x")
    with pytest.raises(StorageError): s.get("t/job1")
    LocalStorage(tmp_path, FILE_KEY).put("t/job1", b"x")
    s.delete("t/job1")
    assert s.list("t") == []
    with pytest.raises(ValueError, match="FILE_KEY"): LocalStorage(tmp_path, "short")


@pytest.mark.parametrize("key", ["", "short", FILE_KEY + ",bad"])
def test_core_refuses_to_start_without_a_valid_key(tmp_path, key):
    with pytest.raises(ValueError, match="FILE_KEY") as e:
        create_app(Config(data_dir=str(tmp_path), modules_file=str(tmp_path / "none.yaml"), file_key=key))
    assert not key or key not in str(e.value)
