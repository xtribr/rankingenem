"""Teste local da rota com linhas do PostgreSQL e transporte PostgREST simulado."""
import json
import sys
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from postgrest import SyncPostgrestClient

from api.routes import schools
from data.national_skills import get_skills_df, read_national_skills
from data.skill_evidence import FIELDS, REVIEW_2025
from scripts.update_enem_year import DEFAULT_REPORT_DIR


def check_sample(sample):
    if not __debug__:
        raise RuntimeError('Executar sem -O para validar as respostas')
    assert len(sample) == 48
    school_rows = {rows[0]['codigo_inep']: rows for rows in sample}
    assert len(school_rows) == 48
    refs = {2024: get_skills_df(2024), 2025: read_national_skills(
        DEFAULT_REPORT_DIR / 'candidata_habilidades_2025' / 'habilidades_2025.csv')}
    national = {(r.area, r.skill_num): r for r in refs[2025].itertuples()}

    def respond(request):
        assert request.url.path == '/school_skills'
        params = request.url.params
        code = params['codigo_inep'].removeprefix('eq.')
        rows = school_rows.get(code, [])
        if params['select'] == 'ano':
            assert params['ano'] == 'in.(2024,2025)'
            return httpx.Response(200, json=[{'ano': r['ano']} for r in rows])
        if params['ano'] == 'not.is.null':
            assert params['order'] == 'ano.desc' and params['limit'] == '120'
            rows = rows[:120]
        else:
            rows = [r for r in rows if params['ano'] == f"eq.{r['ano']}"]
        return httpx.Response(200, json=rows)

    app = FastAPI()
    app.include_router(schools.router)
    app.dependency_overrides[schools.get_authorized_school_user] = lambda: None
    base = 'http://lab.invalid'
    store = SyncPostgrestClient(base)
    store.session.close()
    store.session = httpx.Client(base_url=base, transport=httpx.MockTransport(respond))
    with (TestClient(app) as api, store.session,
          patch.object(schools, 'get_supabase_store', return_value=store),
          patch.object(schools, 'get_skills_df', side_effect=refs.get)):
        for code, rows in school_rows.items():
            url = f'/{code}/skills?limit=30'
            latest = api.get(url)
            assert latest.status_code == 200, latest.text[:100]
            data = latest.json()
            assert data == api.get(url + '&ano=2025').json()
            assert data['ano'] == 2025 and data['available_years'] == [2025, 2024]
            expected = {(r['area'], r['skill_num']): r for r in rows if r['ano'] == 2025}
            assert data['total_skills'] == len(expected)
            ranked = [x for items in data['by_area'].values() for x in items]
            assert data['comparable_skills'] == len(ranked) > 0
            assert all(x in ranked for x in data['worst_overall'])
            for item in ranked + data['descriptive_only']:
                key = item['area'], item['skill_num']
                original = expected.pop(key)
                assert all(item[k] == original[k] for k in (*FIELDS, 'descricao', 'performance'))
                ref = national[key]
                if key in REVIEW_2025 or min(ref.n_itens, item['n_itens']) < 2:
                    assert item in data['descriptive_only']
                    assert not {'diff','national_avg','status'} & item.keys()
                else:
                    assert item in ranked and item['national_avg'] == round(ref.performance * 100, 1)
            assert not expected
            old = api.get(url + '&ano=2024').json()
            assert old['ano'] == 2024 and old['total_skills'] == sum(r['ano']==2024 for r in rows)
            assert all(i['evidence'] == 'legacy' for i in old['worst_overall'])
        assert api.get('/00000000/skills?ano=2025').status_code == 404
    print('FastAPI: 48 escolas, 2024/2025/última edição + ausência, transporte simulado OK')


if __name__ == '__main__':
    check_sample([json.loads(line) for line in sys.stdin])
