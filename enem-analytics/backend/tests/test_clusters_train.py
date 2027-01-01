"""Treino de clusters: autorização, thread, concorrência e publicação."""

import asyncio
import sys
import threading
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient


@pytest.fixture
def clusters_env(monkeypatch):
    for name in (
        "api.auth",
        "api.auth.supabase_dependencies",
        "api.auth.supabase_service",
        "api.auth.authorization",
        "api.routes.clusters",
    ):
        sys.modules.pop(name, None)

    import importlib
    clusters = importlib.import_module("api.routes.clusters")
    from api.auth.supabase_dependencies import UserProfile

    monkeypatch.setattr(clusters, "_clustering_model", None)
    monkeypatch.setattr(clusters, "_model_lock", threading.Lock())
    monkeypatch.setattr(clusters, "_train_lock", threading.Lock())
    return clusters, UserProfile


def _admin(UserProfile):
    return UserProfile(
        id="admin-1",
        email="admin@example.invalid",
        codigo_inep="",
        nome_escola="XTRI",
        is_admin=True,
    )


def _fake_class(train_fn=None, load_fn=None, init_hook=None):
    class FakeModel:
        def __init__(self, n_clusters=8, model_dir=None):
            self.n_clusters = n_clusters
            self.model_dir = model_dir
            self.df = None
            self.model = None
            self.scaler = None
            self.feature_cols = ["nota_cn"]
            self.train_calls = 0
            self.load_calls = 0
            if init_hook:
                init_hook(self)

        def load_model(self):
            self.load_calls += 1
            if load_fn:
                return load_fn(self)
            return False

        def train(self):
            self.train_calls += 1
            if train_fn:
                return train_fn(self)
            return {"n_samples": 10, "silhouette_score": 0.5}

    return FakeModel


def _app_for(clusters, UserProfile, dependency_override=None):
    app = FastAPI()
    app.include_router(clusters.router)
    if dependency_override:
        app.dependency_overrides[clusters.get_current_admin] = dependency_override
    return TestClient(app)


def test_requisicao_sem_autenticacao_rejeitada(clusters_env, monkeypatch):
    clusters, UserProfile = clusters_env
    monkeypatch.setattr(clusters, "SchoolClusteringModel", _fake_class())
    client = _app_for(clusters, UserProfile)

    resp = client.post("/api/clusters/train")

    assert resp.status_code in (401, 403)


def test_usuario_comum_403(clusters_env, monkeypatch):
    clusters, UserProfile = clusters_env
    from api.auth.supabase_dependencies import get_current_user

    regular = UserProfile(
        id="user-1",
        email="user@example.invalid",
        codigo_inep="00000001",
        nome_escola="Escola",
        is_admin=False,
    )
    monkeypatch.setattr(clusters, "SchoolClusteringModel", _fake_class())
    app = FastAPI()
    app.include_router(clusters.router)
    app.dependency_overrides[get_current_user] = lambda: regular
    client = TestClient(app)

    resp = client.post("/api/clusters/train")

    assert resp.status_code == 403


def test_admin_recebe_metricas_preservadas(clusters_env, monkeypatch):
    clusters, UserProfile = clusters_env
    admin = _admin(UserProfile)
    metrics = {"n_samples": 42, "silhouette_score": 0.321, "cluster_summary": []}
    monkeypatch.setattr(
        clusters,
        "SchoolClusteringModel",
        _fake_class(train_fn=lambda _self: metrics),
    )
    client = _app_for(clusters, UserProfile, dependency_override=lambda: admin)

    resp = client.post("/api/clusters/train")

    assert resp.status_code == 200
    assert resp.json() == metrics


def test_ausencia_artefato_provoca_um_treino_no_post(clusters_env, monkeypatch):
    clusters, UserProfile = clusters_env
    created = []
    monkeypatch.setattr(
        clusters,
        "SchoolClusteringModel",
        _fake_class(
            init_hook=lambda instance: created.append(instance),
            load_fn=lambda _self: pytest.fail("POST não deve inicializar via load_model"),
        ),
    )
    client = _app_for(
        clusters,
        UserProfile,
        dependency_override=lambda: _admin(UserProfile),
    )

    resp = client.post("/api/clusters/train")

    assert resp.status_code == 200
    assert len(created) == 1
    assert created[0].train_calls == 1
    assert clusters._clustering_model is created[0]


def test_treino_executado_em_thread_separada(clusters_env, monkeypatch):
    clusters, UserProfile = clusters_env
    idents = []

    def train(_self):
        idents.append(threading.get_ident())
        return {"n_samples": 1}

    monkeypatch.setattr(clusters, "SchoolClusteringModel", _fake_class(train_fn=train))

    result = asyncio.run(clusters.train_model(_admin(UserProfile)))

    assert result == {"n_samples": 1}
    assert idents[0] != threading.get_ident()


def test_segunda_requisicao_simultanea_recebe_409(clusters_env, monkeypatch):
    clusters, UserProfile = clusters_env
    admin = _admin(UserProfile)
    started = threading.Event()
    release = threading.Event()

    def train(_self):
        started.set()
        assert release.wait(timeout=5)
        return {"n_samples": 2}

    monkeypatch.setattr(clusters, "SchoolClusteringModel", _fake_class(train_fn=train))

    first_result = {}

    def run_first():
        try:
            first_result["value"] = asyncio.run(clusters.train_model(admin))
        except Exception as exc:  # pragma: no cover - diagnóstico
            first_result["error"] = exc

    thread = threading.Thread(target=run_first)
    thread.start()
    try:
        assert started.wait(timeout=5)
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(clusters.train_model(admin))
        assert exc_info.value.status_code == 409
        assert exc_info.value.detail == "Já existe um treinamento em andamento."
    finally:
        release.set()
        thread.join(timeout=5)

    assert first_result.get("value") == {"n_samples": 2}


def test_falha_libera_lock(clusters_env, monkeypatch):
    clusters, _UserProfile = clusters_env
    monkeypatch.setattr(
        clusters,
        "SchoolClusteringModel",
        _fake_class(train_fn=lambda _self: {"error": "sem dados"}),
    )

    with pytest.raises(RuntimeError):
        clusters._train_and_publish()

    assert clusters._model_lock.acquire(blocking=False) is True
    clusters._model_lock.release()


def test_falha_mantem_singleton_anterior(clusters_env, monkeypatch):
    clusters, _UserProfile = clusters_env
    previous = SimpleNamespace(n_clusters=8, model_dir="modelos-teste")
    clusters._clustering_model = previous

    def fail(_self):
        raise RuntimeError("treino falhou")

    monkeypatch.setattr(clusters, "SchoolClusteringModel", _fake_class(train_fn=fail))

    with pytest.raises(RuntimeError):
        clusters._train_and_publish()

    assert clusters._clustering_model is previous


def test_sucesso_publica_novo_singleton(clusters_env, monkeypatch):
    clusters, _UserProfile = clusters_env
    previous = SimpleNamespace(n_clusters=3, model_dir="modelos-teste")
    clusters._clustering_model = previous
    monkeypatch.setattr(clusters, "SchoolClusteringModel", _fake_class())

    result = clusters._train_and_publish()

    assert result["n_samples"] == 10
    assert clusters._clustering_model is not previous
    assert type(clusters._clustering_model).__name__ == "FakeModel"
    assert clusters._clustering_model.n_clusters == 3
    assert clusters._clustering_model.model_dir == "modelos-teste"
    assert clusters._model_lock.acquire(blocking=False) is True
    clusters._model_lock.release()


def test_modelo_anterior_disponivel_durante_treino(clusters_env, monkeypatch):
    clusters, _UserProfile = clusters_env
    previous = SimpleNamespace(n_clusters=8, model_dir="modelos-teste")
    clusters._clustering_model = previous
    started = threading.Event()
    release = threading.Event()

    def train(_self):
        started.set()
        assert release.wait(timeout=5)
        return {"n_samples": 3}

    monkeypatch.setattr(clusters, "SchoolClusteringModel", _fake_class(train_fn=train))
    thread = threading.Thread(target=clusters._train_and_publish)
    thread.start()
    try:
        assert started.wait(timeout=5)
        assert clusters._clustering_model is previous
    finally:
        release.set()
        thread.join(timeout=5)

    assert clusters._clustering_model is not previous


def test_treino_explicito_nao_segura_lock_de_leitura(clusters_env, monkeypatch):
    clusters, _UserProfile = clusters_env
    previous = SimpleNamespace(n_clusters=8, model_dir="modelos-teste")
    clusters._clustering_model = previous
    started = threading.Event()
    release = threading.Event()

    def train(_self):
        started.set()
        assert release.wait(timeout=5)
        return {"n_samples": 3}

    monkeypatch.setattr(clusters, "SchoolClusteringModel", _fake_class(train_fn=train))
    thread = threading.Thread(target=clusters._train_and_publish)
    thread.start()
    try:
        assert started.wait(timeout=5)
        assert clusters._model_lock.acquire(blocking=False) is True
        clusters._model_lock.release()
        assert clusters.get_clustering_model() is previous
    finally:
        release.set()
        thread.join(timeout=5)

    assert clusters._clustering_model is not previous


def test_treino_explicito_aguarda_lock_de_leitura_sem_falso_409(
    clusters_env, monkeypatch
):
    clusters, _UserProfile = clusters_env
    previous = SimpleNamespace(n_clusters=8, model_dir="modelos-teste")
    clusters._clustering_model = previous

    attempt = threading.Event()

    class SignalingLock:
        def __init__(self):
            self._inner = threading.Lock()

        def __enter__(self):
            attempt.set()
            self._inner.acquire()
            return self

        def __exit__(self, *_exc):
            self._inner.release()

        def acquire(self, *args, **kwargs):
            return self._inner.acquire(*args, **kwargs)

        def release(self):
            self._inner.release()

    lock = SignalingLock()
    lock.acquire()
    monkeypatch.setattr(clusters, "_model_lock", lock)
    monkeypatch.setattr(clusters, "SchoolClusteringModel", _fake_class())

    results = []

    def run():
        try:
            results.append(("ok", clusters._train_and_publish()))
        except Exception as exc:  # pragma: no cover - diagnóstico
            results.append(("error", exc))

    thread = threading.Thread(target=run)
    thread.start()
    try:
        assert attempt.wait(timeout=5)
    finally:
        lock.release()
        thread.join(timeout=5)

    assert results and results[0][0] == "ok"
    assert clusters._clustering_model is not previous
    assert clusters._clustering_model.train_calls == 1


def test_inicializacao_lazy_concorrente_publica_unica_instancia(clusters_env, monkeypatch):
    clusters, _UserProfile = clusters_env
    created = []
    load_started = threading.Event()
    release_load = threading.Event()

    class FakeModel:
        def __init__(self, n_clusters=8, model_dir=None):
            self.n_clusters = n_clusters
            self.model_dir = model_dir
            self.train_calls = 0
            created.append(self)

        def load_model(self):
            load_started.set()
            assert release_load.wait(timeout=5)
            return True

        def train(self):
            self.train_calls += 1
            return {}

    attempts = 0
    lock_event = threading.Event()
    attempts_lock = threading.Lock()

    class TrackingLock:
        def __init__(self):
            self._inner = threading.Lock()

        def __enter__(self):
            nonlocal attempts
            with attempts_lock:
                attempts += 1
                if attempts >= 2:
                    lock_event.set()
            self._inner.acquire()
            return self

        def __exit__(self, *_exc):
            self._inner.release()

        def acquire(self, *a, **k):
            return self._inner.acquire(*a, **k)

        def release(self):
            self._inner.release()

    monkeypatch.setattr(clusters, "SchoolClusteringModel", FakeModel)
    monkeypatch.setattr(clusters, "_model_lock", TrackingLock())

    results = []

    def call():
        results.append(clusters.get_clustering_model())

    first = threading.Thread(target=call)
    first.start()
    try:
        assert load_started.wait(timeout=5)
        second = threading.Thread(target=call)
        second.start()
        assert lock_event.wait(timeout=5)
        release_load.set()
        first.join(timeout=5)
        second.join(timeout=5)
    finally:
        release_load.set()

    assert len(created) == 1
    assert created[0].train_calls == 0
    assert len(results) == 2
    assert results[0] is results[1] is created[0]


def test_lazy_treina_quando_artefato_ausente(clusters_env, monkeypatch):
    clusters, _UserProfile = clusters_env
    created = []
    monkeypatch.setattr(
        clusters,
        "SchoolClusteringModel",
        _fake_class(
            init_hook=lambda instance: created.append(instance),
            load_fn=lambda _self: False,
            train_fn=lambda _self: {"n_samples": 5},
        ),
    )

    model = clusters.get_clustering_model()

    assert model is created[0]
    assert model.load_calls == 1
    assert model.train_calls == 1
    assert clusters._clustering_model is model


def test_personas_de_duas_instancias_sao_independentes(tmp_path):
    from ml.clustering_model import SchoolClusteringModel

    one = SchoolClusteringModel(model_dir=str(tmp_path / "m1"))
    two = SchoolClusteringModel(model_dir=str(tmp_path / "m2"))
    original = SchoolClusteringModel.PERSONA_DESCRIPTIONS[0]["name"]

    one.PERSONA_DESCRIPTIONS[0]["name"] = "Alterado"
    one.PERSONA_DESCRIPTIONS[9] = {"name": "Novo"}

    assert two.PERSONA_DESCRIPTIONS[0]["name"] == original
    assert 9 not in two.PERSONA_DESCRIPTIONS
    assert SchoolClusteringModel.PERSONA_DESCRIPTIONS[0]["name"] == original
