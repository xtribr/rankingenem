"""Configuração obrigatória do Supabase nos scripts de skills."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = BACKEND_ROOT / "scripts"


def _load_script(module_name: str, filename: str):
    spec = importlib.util.spec_from_file_location(module_name, SCRIPTS_DIR / filename)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def dotenv_noop(monkeypatch):
    import dotenv

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: None)


@pytest.fixture
def clean_env(monkeypatch, dotenv_noop):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)


@pytest.fixture(params=["import_school_skills_csv", "upload_skills_to_supabase"])
def script(request, monkeypatch):
    module = _load_script(f"skills_script_{request.param}", f"{request.param}.py")
    created = []
    fake_module = SimpleNamespace(
        create_client=lambda url, key: created.append((url, key)) or SimpleNamespace(url=url, key=key)
    )
    monkeypatch.setitem(__import__("sys").modules, "supabase", fake_module)
    return module, created


def test_import_sem_variaveis(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    _load_script("skills_script_import_only", "import_school_skills_csv.py")
    _load_script("skills_script_upload_only", "upload_skills_to_supabase.py")


def test_url_ausente(script, clean_env, monkeypatch):
    module, created = script
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "chave-sintetica")
    with pytest.raises(RuntimeError) as exc_info:
        module.get_supabase_client()
    assert "SUPABASE_URL" in str(exc_info.value)
    assert created == []


@pytest.mark.parametrize("value", ["", "   "])
def test_url_vazia_ou_espacos(script, clean_env, monkeypatch, value):
    module, created = script
    monkeypatch.setenv("SUPABASE_URL", value)
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "chave-sintetica")
    with pytest.raises(RuntimeError):
        module.get_supabase_client()
    assert created == []


@pytest.mark.parametrize("value", [None, "", "   "])
def test_chave_ausente_ou_vazia(script, clean_env, monkeypatch, value):
    module, created = script
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    if value is None:
        monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    else:
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", value)
    with pytest.raises(RuntimeError):
        module.get_supabase_client()
    assert created == []


def test_configuracao_valida_entregue_ao_create_client(script, clean_env, monkeypatch):
    module, created = script
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "chave-sintetica")
    client = module.get_supabase_client()
    assert client is not None
    assert created == [("https://example.invalid", "chave-sintetica")]


def test_erro_nao_expõe_credenciais(script, clean_env, monkeypatch, capsys):
    module, created = script
    secret = "segredo-sintetico-"+("x" * 20)
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", secret)
    with pytest.raises(RuntimeError) as exc_info:
        module.get_supabase_client()
    captured = capsys.readouterr()
    assert secret not in str(exc_info.value)
    assert secret not in captured.out
    assert secret not in captured.err
    assert created == []


def test_dry_run_import_csv_sem_configuracao(clean_env, tmp_path, capsys):
    module = _load_script("skills_script_dry_run", "import_school_skills_csv.py")
    csv_path = tmp_path / "skills.csv"
    csv_path.write_text(
        "codigo_inep,nome_escola,area,skill_num,performance,descricao\n"
        "00000001,Escola Sintetica,CN,1,50.0,Habilidade 1\n",
        encoding="utf-8",
    )
    module.import_csv(str(csv_path), 2025, dry_run=True)
    captured = capsys.readouterr()
    assert "DRY RUN" in captured.out
    assert "SUPABASE_SERVICE_KEY" not in captured.out
