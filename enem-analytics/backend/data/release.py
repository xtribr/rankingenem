"""Inventário reproduzível dos arquivos de execução, sem acessar banco ou carregar joblib."""

import argparse
import json
from pathlib import Path

import pandas as pd

from data.national_skills import read_national_skills
from data.year_resolver import (
    file_sha256,
    find_latest_enem_results_file,
    find_latest_oracle_predictions_file,
    find_latest_skills_file,
    get_file_year,
)

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ('cn', 'ch', 'lc', 'mt', 'redacao', 'media')


def inventory(root: Path) -> dict:
    data = root / 'data'
    models = root / 'models'
    results = find_latest_enem_results_file(data)
    if results is None:
        raise ValueError('Consolidado ENEM ausente')
    year = get_file_year(results)
    years = pd.read_csv(results, usecols=['ano'])['ano']
    if years.empty or years.isna().any() or years.max() != year:
        raise ValueError(f'{results.name}: ano do conteúdo incompatível')

    latest = find_latest_skills_file(data)
    if latest != data / f'habilidades_{year}.csv':
        raise ValueError(f'Esperado habilidades_{year}.csv; encontrado {latest and latest.name}')
    skills = sorted(data.glob('habilidades_*.csv'))
    for path in skills:
        read_national_skills(path)

    report = models / 'prediction_audit_report.json'
    audit = json.loads(report.read_text(encoding='utf-8'))
    targets = audit['targets']
    if audit.get('model_version') == 'temporal-v2':
        from data.skill_evidence import evidence
        national = read_national_skills(latest).to_dict('records')
        if any(evidence(r, national=True)[0] == 'suppressed' for r in national):
            raise ValueError('Referência nacional com evidências inválidas')
        provenance = audit['data_provenance']
        for key, path in (('enem_results', results), ('national_skills', latest)):
            if provenance[key]['sha256'] != file_sha256(path):
                raise ValueError(f'Proveniência divergente no treino: {key}')
        for name in TARGETS:
            info = targets[name]
            gates = info['promotion_gates']
            required = ('pass_top10_signed_error_gate', 'pass_top20_negative_share_gate', 'pass_rmse_gate')
            if not all(gates.get(g) is True for g in required) or info.get('holdout_year') != year:
                raise ValueError(f'Modelo sem validação temporal aprovada: {name}')
    for name in TARGETS:
        info = targets[name]
        if (info['latest_data_year'], info['prediction_target_year']) != (year, year + 1):
            raise ValueError(f'{report.name}: ciclo incompatível para {name}')

    oracle = find_latest_oracle_predictions_file(data)
    if oracle is None or get_file_year(oracle) != year + 1:
        raise ValueError(f'Previsões do Oráculo incompatíveis com {year + 1}')
    files = [
        results, *skills, data / 'conteudos_tri_gliner.csv', oracle,
        data / 'redacao_2025_analysis.json',  # mesma edição fixa de api/routes/redacao.py
        report, models / 'clustering_model.joblib',
        *(models / f'prediction_{target}.joblib' for target in TARGETS),
    ]
    return {
        'results_year': year,
        'prediction_year': year + 1,
        'sha256': {path.relative_to(root).as_posix(): file_sha256(path) for path in files},
    }


def verify(root: Path = ROOT) -> dict:
    expected = json.loads((root / 'data' / 'release.json').read_text(encoding='utf-8'))
    actual = inventory(root)
    if actual != expected:
        old, new = expected['sha256'], actual['sha256']
        changed = sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))
        raise ValueError('Manifesto divergente: ' + (', '.join(changed) or 'ciclo'))
    return actual


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', action='store_true', help='Imprime candidato sem alterar o manifesto aprovado.')
    args = parser.parse_args()
    try:
        manifest = inventory(ROOT) if args.candidate else verify()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f'Falha na validação da imagem: {exc}') from exc
    print(json.dumps(manifest, indent=2, sort_keys=True))
