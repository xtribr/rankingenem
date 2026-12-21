"""Comparações descritivas observadas, não estimativas de domínio ou causalidade."""
from fastapi import HTTPException

from api.skill_report import school_report
from api.skill_store import fetch
from data.national_skills import get_skills_df
from data.supabase_store import get_client


def enrich_diagnosis(diagnosis, area=None):
    year = diagnosis.get('school_info', {}).get('ano')
    if not year or year < 2025:
        return diagnosis
    result = dict(diagnosis, skill_gaps=[], skill_evidence='unavailable')
    if area == 'redacao':
        return dict(result, skill_evidence='not_applicable')
    try:
        rows = fetch(get_client(), diagnosis['codigo_inep'], year)
        national = get_skills_df(year)
        if not rows or national is None:
            return result
        report = school_report(rows, national, 30)
    except HTTPException:
        # Preservar a análise das áreas, sem substituir resultados por estimativas.
        return result
    observed = []
    for key, items in report['by_area'].items():
        if area and area != key:
            continue
        for row in items:
            if row['diff'] >= 0:
                continue
            observed.append({
                **row, 'skill_code': f"{key}_H{row['skill_num']}", 'skill_number': row['skill_num'],
                'estimated_school': row['performance'],  # alias do contrato existente
                'observed_school': row['performance'], 'gap': row['diff'], 'source': 'observed',
                # Não converter uma diferença descritiva em recomendação automática.
                'priority_score': 0,
            })
    count = len(report['by_area'][area]) if area else report['comparable_skills']
    return dict(result, skill_gaps=sorted(observed, key=lambda row: row['gap'])[:30],
                skill_evidence='observed' if count else 'insufficient', comparable_skills=count)
