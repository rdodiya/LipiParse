import gzip

import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.config import Config
from core.encrypt_files import ConversionError, encrypt_files, main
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


def test_converts_gzip_and_raw_files_and_can_be_rerun(tmp_path):
    (tmp_path / "t").mkdir(parents=True)
    (tmp_path / "t" / "a.gz").write_bytes(gzip.compress(b"A"))
    (tmp_path / "t" / "a.unlocked.gz").write_bytes(gzip.compress(b"U"))
    (tmp_path / "t" / "b").write_bytes(b"B")
    assert encrypt_files(tmp_path, FILE_KEY) == 3
    s = LocalStorage(tmp_path, FILE_KEY)
    assert [s.get(k) for k in ("t/a", "t/a.unlocked", "t/b")] == [b"A", b"U", b"B"]
    assert sorted(p.name for p in (tmp_path / "t").iterdir()) == ["a.enc", "a.unlocked.enc", "b.enc"]
    assert encrypt_files(tmp_path, FILE_KEY) == 0


def test_rerun_after_interruption_keeps_the_encrypted_copy(tmp_path):
    LocalStorage(tmp_path, FILE_KEY).put("t/a", b"A")
    (tmp_path / "t" / "a.gz").write_bytes(gzip.compress(b"A"))   # source not yet removed
    encrypt_files(tmp_path, FILE_KEY)
    assert LocalStorage(tmp_path, FILE_KEY).get("t/a") == b"A" and not (tmp_path / "t" / "a.gz").exists()


def test_stale_encrypted_copy_keeps_the_source_and_reports(tmp_path):
    LocalStorage(tmp_path, FILE_KEY).put("t/a", b"NEW")
    (tmp_path / "t" / "a.gz").write_bytes(gzip.compress(b"OLD"))
    with pytest.raises(ConversionError) as e: encrypt_files(tmp_path, FILE_KEY)
    assert e.value.failures == [("t/a.gz", "StorageError")]
    assert (tmp_path / "t" / "a.gz").exists() and LocalStorage(tmp_path, FILE_KEY).get("t/a") == b"NEW"


def test_raw_file_differing_from_its_gz_is_kept(tmp_path):
    (tmp_path / "t").mkdir(parents=True)
    (tmp_path / "t" / "a.gz").write_bytes(gzip.compress(b"A"))
    (tmp_path / "t" / "a").write_bytes(b"B")
    with pytest.raises(ConversionError) as e: encrypt_files(tmp_path, FILE_KEY)
    assert e.value.failures == [("t/a", "StorageError")]
    assert (tmp_path / "t" / "a").read_bytes() == b"B" and LocalStorage(tmp_path, FILE_KEY).get("t/a") == b"A"


def test_one_bad_file_does_not_stop_the_rest(tmp_path):
    (tmp_path / "t").mkdir(parents=True)
    (tmp_path / "t" / "bad.gz").write_bytes(gzip.compress(b"hello")[:-5])   # truncated
    (tmp_path / "t" / "bad name").write_bytes(b"x")                          # rejected by check_key
    (tmp_path / "t" / "ok").write_bytes(b"OK")
    with pytest.raises(ConversionError) as e: encrypt_files(tmp_path, FILE_KEY)
    assert sorted(e.value.failures) == [("t/bad name", "ValueError"), ("t/bad.gz", "EOFError")]
    assert LocalStorage(tmp_path, FILE_KEY).get("t/ok") == b"OK" and not (tmp_path / "t" / "ok").exists()


def test_command_reports_failures_exits_nonzero_and_never_prints_the_key(tmp_path, monkeypatch, capsys):
    (tmp_path / "files" / "t").mkdir(parents=True)
    (tmp_path / "files" / "t" / "bad.gz").write_bytes(gzip.compress(b"hello")[:-5])
    (tmp_path / "files" / "t" / "ok").write_bytes(b"OK")
    monkeypatch.setenv("CORE_ENV", str(tmp_path / "none.env"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path)); monkeypatch.setenv("FILE_KEY", FILE_KEY)
    with pytest.raises(SystemExit) as e: main()
    out = capsys.readouterr()
    assert e.value.code == 1 and "t/bad.gz" in out.err and "EOFError" in out.err
    assert FILE_KEY not in out.out + out.err
    assert LocalStorage(tmp_path / "files", FILE_KEY).get("t/ok") == b"OK"


def test_command_fails_when_the_data_folder_is_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "nope")); monkeypatch.setenv("FILE_KEY", FILE_KEY)
    with pytest.raises(SystemExit) as e: main()
    assert e.value.code


def test_download_of_an_unreadable_file(tmp_path):
    (tmp_path / "modules.yaml").write_text("modules:\n", encoding="utf-8")
    config = Config(file_key=FILE_KEY, cors_origin="http://localhost:3000", data_dir=str(tmp_path / "data"),
                    modules_file=str(tmp_path / "modules.yaml"), tokens={"token-a": ("tenant-a", "a@local")}, dev_login=True)
    with TestClient(create_app(config)) as client:
        job = client.app.state.store.create_job("tenant-a", "a@local", "statement.pdf", b"%PDF-1.4 original")
        (enc,) = (tmp_path / "data").rglob("*.enc")
        enc.write_bytes(b"LPE1junk")
        r = client.get(f"/jobs/{job.id}/file", headers={"Authorization": "Bearer token-a"})
    assert r.status_code == 500
    assert r.json()["code"] == "file_unreadable" and r.json()["retryable"] is False
    assert set(r.json()) == {"code", "message", "retryable"}
    assert FILE_KEY not in r.text


def test_put_fsyncs_the_temp_file_before_replace(tmp_path, monkeypatch):
    import os
    calls = []
    real_replace = os.replace
    monkeypatch.setattr(os, "fsync", lambda fd: calls.append("fsync"))
    monkeypatch.setattr(os, "replace", lambda a, b: (calls.append("replace"), real_replace(a, b)))
    LocalStorage(tmp_path, FILE_KEY).put("t/a", b"A")
    assert calls == ["fsync", "replace"]


def test_failed_put_leaves_no_temp_file(tmp_path, monkeypatch):
    import os
    def boom(a, b): raise OSError("disk")
    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError): LocalStorage(tmp_path, FILE_KEY).put("t/a", b"A")
    assert list((tmp_path / "t").iterdir()) == []


def test_wrong_key_fails_before_converting_anything(tmp_path, monkeypatch):
    LocalStorage(tmp_path / "files", OTHER_KEY).put("t/old", b"X")
    (tmp_path / "files" / "t" / "new").write_bytes(b"N")
    with pytest.raises(StorageError, match="wrong or replaced key"): encrypt_files(tmp_path / "files", FILE_KEY)
    assert (tmp_path / "files" / "t" / "new").read_bytes() == b"N" and not (tmp_path / "files" / "t" / "new.enc").exists()
    monkeypatch.setenv("CORE_ENV", str(tmp_path / "none.env"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path)); monkeypatch.setenv("FILE_KEY", FILE_KEY)
    with pytest.raises(SystemExit) as e: main()
    msg = str(e.value.code)
    assert "FILE_KEY" in msg and "wrong or replaced key" in msg and FILE_KEY not in msg and OTHER_KEY not in msg
    assert (tmp_path / "files" / "t" / "new").exists()


def test_mixed_tree_with_one_readable_enc_still_converts(tmp_path):
    LocalStorage(tmp_path, FILE_KEY).put("t/ok", b"OK")
    LocalStorage(tmp_path, OTHER_KEY).put("t/other", b"X")   # unreadable, but another .enc decrypts
    (tmp_path / "t" / "new").write_bytes(b"N")
    assert encrypt_files(tmp_path, FILE_KEY) == 1
    assert LocalStorage(tmp_path, FILE_KEY).get("t/new") == b"N"
