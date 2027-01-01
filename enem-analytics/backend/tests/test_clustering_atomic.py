"""Persistência atômica do modelo de clustering."""

import os
from pathlib import Path

import joblib
import pytest

from ml import clustering_model as module


def _temp_files(directory: Path):
    return [p for p in directory.iterdir() if p.name != "clustering_model.joblib"]


def test_destino_inicialmente_ausente(tmp_path):
    target = tmp_path / "clustering_model.joblib"
    payload = {"model": "m", "n_clusters": 2}

    module._atomic_joblib_dump(payload, target)

    assert target.exists()
    assert joblib.load(target) == payload
    assert _temp_files(tmp_path) == []


def test_destino_existente_substituido(tmp_path):
    target = tmp_path / "clustering_model.joblib"
    joblib.dump({"old": True}, target)

    module._atomic_joblib_dump({"new": True, "values": [1, 2]}, target)

    assert joblib.load(target) == {"new": True, "values": [1, 2]}
    assert _temp_files(tmp_path) == []


def test_falha_apos_escrita_parcial_preserva_destino(tmp_path, monkeypatch):
    target = tmp_path / "clustering_model.joblib"
    joblib.dump({"original": True}, target)
    marker = "falha-simulada"

    def partial_dump(payload, stream):
        stream.write(b"parcial")
        raise RuntimeError(marker)

    monkeypatch.setattr(module.joblib, "dump", partial_dump)
    with pytest.raises(RuntimeError, match=marker):
        module._atomic_joblib_dump({"novo": True}, target)

    monkeypatch.undo()
    assert joblib.load(target) == {"original": True}
    assert _temp_files(tmp_path) == []


def test_falha_os_replace_preserva_destino(tmp_path, monkeypatch):
    target = tmp_path / "clustering_model.joblib"
    joblib.dump({"original": True}, target)

    def fail_replace(src, dst):
        raise OSError("replace falhou")

    monkeypatch.setattr(module.os, "replace", fail_replace)
    with pytest.raises(OSError):
        module._atomic_joblib_dump({"novo": True}, target)

    monkeypatch.undo()
    assert joblib.load(target) == {"original": True}
    assert _temp_files(tmp_path) == []


def test_replace_seguido_de_fsync_do_diretorio(tmp_path, monkeypatch):
    target = tmp_path / "clustering_model.joblib"
    original_open = os.open
    original_fsync = os.fsync
    opened = []
    synced = []

    def spy_open(path, flags, *args, **kwargs):
        fd = original_open(path, flags, *args, **kwargs)
        opened.append((Path(path), flags, fd))
        return fd

    def spy_fsync(fd):
        synced.append(fd)
        return original_fsync(fd)

    monkeypatch.setattr(module.os, "open", spy_open)
    monkeypatch.setattr(module.os, "fsync", spy_fsync)

    module._atomic_joblib_dump({"ok": True}, target)

    dir_calls = [entry for entry in opened if entry[0] == target.parent]
    assert dir_calls, "diretório do destino deveria ser aberto para fsync"
    dir_path, flags, dir_fd = dir_calls[-1]
    assert flags == os.O_RDONLY
    assert dir_fd in synced
    assert joblib.load(target) == {"ok": True}


def test_falha_fsync_diretorio_e_ignorada(tmp_path, monkeypatch):
    target = tmp_path / "clustering_model.joblib"
    original_open = os.open
    original_fsync = os.fsync
    dir_fds = []

    def spy_open(path, flags, *args, **kwargs):
        fd = original_open(path, flags, *args, **kwargs)
        if Path(path) == target.parent:
            dir_fds.append(fd)
        return fd

    def spy_fsync(fd):
        if fd in dir_fds:
            raise OSError("fsync do diretório falhou")
        return original_fsync(fd)

    monkeypatch.setattr(module.os, "open", spy_open)
    monkeypatch.setattr(module.os, "fsync", spy_fsync)

    module._atomic_joblib_dump({"ok": True}, target)

    assert joblib.load(target) == {"ok": True}
    assert _temp_files(tmp_path) == []


def test_temporario_mesmo_diretorio_e_stream_fechado_antes_do_replace(tmp_path, monkeypatch):
    target = tmp_path / "sub" / "clustering_model.joblib"
    target.parent.mkdir()
    observed = {}
    original_named_temp = module.tempfile.NamedTemporaryFile
    opened = []

    def spy_named_temp(*args, **kwargs):
        handle = original_named_temp(*args, **kwargs)
        opened.append(handle)
        observed["dir"] = Path(handle.name).parent
        return handle

    def spy_replace(src, dst):
        observed["stream_closed"] = opened[0].closed
        observed["src_parent"] = Path(src).parent
        original_replace(src, dst)

    original_replace = os.replace
    monkeypatch.setattr(module.tempfile, "NamedTemporaryFile", spy_named_temp)
    monkeypatch.setattr(module.os, "replace", spy_replace)

    module._atomic_joblib_dump({"ok": True}, target)

    assert observed["dir"] == target.parent
    assert observed["src_parent"] == target.parent
    assert observed["stream_closed"] is True
    assert target.exists()
    assert _temp_files(target.parent) == []


def test_limpeza_falha_nao_mascara_excecao_original(tmp_path, monkeypatch, caplog):
    target = tmp_path / "clustering_model.joblib"
    marker = "erro-original"

    def fail_dump(payload, stream):
        stream.write(b"x")
        raise RuntimeError(marker)

    class FakeTemp:
        def __init__(self, real):
            self._real = real
            self.name = real.name

        def unlink(self, *a, **k):
            raise OSError("falha ao remover")

    original_unlink = Path.unlink

    def fake_unlink(self, *args, **kwargs):
        if self.name.startswith(".clustering_model.joblib."):
            raise OSError("falha ao remover")
        return original_unlink(self, *args, **kwargs)

    monkeypatch.setattr(module.joblib, "dump", fail_dump)
    monkeypatch.setattr(Path, "unlink", fake_unlink)
    with pytest.raises(RuntimeError, match=marker):
        module._atomic_joblib_dump({"x": 1}, target)

    assert "Falha ao remover temporário do modelo" in caplog.text
    assert marker not in caplog.text
