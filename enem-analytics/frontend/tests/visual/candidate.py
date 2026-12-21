"""Executar fora da aplicação, na imagem Python sem rede. Saída privada no stdout."""
import json
from unittest.mock import patch
from api import observed_skills
from ml.diagnosis_engine import DiagnosisEngine
import pandas as pd
from api.skill_report import national_item, school_report

national = pd.read_csv('data/habilidades_2025.csv')
engine = DiagnosisEngine('data')
items = [dict(area=r['area'], **national_item(r)) for r in national.to_dict('records')]
assert len(items) == 120
# O CSV é particionado por área, não por escola. Ler todas as áreas em blocos.
source = 'school_skills_2025.csv'
codes = pd.read_csv(source,nrows=1500,dtype={'codigo_inep':str}).codigo_inep.unique()
rows = pd.concat(chunk.loc[chunk.codigo_inep.isin(codes)] for chunk in
    pd.read_csv(source,chunksize=100000,dtype={'codigo_inep':str}))
ranking = pd.read_csv('data/enem_2018_2025_completo.csv', dtype={'codigo_inep':str}, low_memory=False)
censo = pd.read_csv('data/censo_escolas_2024.csv',dtype={'codigo_inep':str})
ranking = ranking.merge(censo[['codigo_inep','uf']],on='codigo_inep',how='left')
reports = []
for code in rows.codigo_inep.unique():
    history = ranking.loc[ranking.codigo_inep == code].sort_values('ano')
    if len(history) < 3 or history.ano.max()!=2025:
        continue
    school = json.loads(history.to_json(orient='records'))
    subset = rows.loc[rows.codigo_inep == code].assign(descricao=None)
    result = school_report(subset.to_dict('records'),national,30)
    assert set(subset.area) == {"CN", "CH", "LC", "MT"}
    with patch.object(observed_skills, 'get_client', return_value=None), patch.object(observed_skills, 'fetch', return_value=subset.to_dict('records')):
        diagnosis = observed_skills.enrich_diagnosis(engine.diagnose(code))
    assert diagnosis['skill_evidence']=='observed'
    reports.append(dict(**school[-1],diagnosis=diagnosis,historico=school,report=dict(ano=2025,codigo_inep=code,available_years=[2025],**result)))
    if len(reports) == 2:
        break
assert len(reports)==2
latest = ranking[ranking.ano==2025].sort_values('ranking_brasil').head(50)
latest = latest.assign(ultimo_ranking=latest.ranking_brasil,ranking=latest.ranking_brasil,ultima_nota=latest.nota_media, **{'media_'+a:latest['nota_'+a] for a in ['cn','ch','lc','mt','redacao']})
top = json.loads(latest.to_json(orient='records'))
for s in top:
    s['history'] = json.loads(ranking.loc[ranking.codigo_inep==s['codigo_inep'],['ano','nota_media']].to_json(orient='records'))
scores = ['nota_'+key for key in ('cn','ch','lc','mt','redacao')]
stats = dict(total_records=len(ranking),total_schools=ranking.codigo_inep.nunique(),years=sorted(ranking.ano.unique().tolist()),states=sorted(ranking.uf.dropna().unique().tolist()),avg_scores=ranking[scores].mean().to_dict())
base=ranking[ranking.ano==2025]
bounds=dict(min_alunos=int(base.qt_matriculas.min()),max_alunos=int(base.qt_matriculas.max()),min_media=float(base.nota_media.min()),max_media=float(base.nota_media.max()))
comparison = engine.compare_schools(*[s['codigo_inep'] for s in reports])
print(json.dumps(dict(diagnosis=comparison,stats=stats,bounds=bounds,schools=reports,top=top,national=dict(ano=2025,skills=items,total=len(items))),allow_nan=False,default=lambda x:x.item()))
