"""Acesso por escola. Nunca varrer o catálogo global para montar um seletor local."""
from fastapi import HTTPException

from data.national_skills import DATA_DIR
from data.skill_evidence import FIELDS
from data.year_resolver import get_file_year


def fetch(client, code, year=None):
    try:
        query = client.table('school_skills').select('*').eq('codigo_inep', code)
        if year is not None:
            query = query.eq('ano', year)
        else:
            query = query.not_.is_('ano', 'null').order('ano', desc=True).limit(120)
        rows = query.execute().data
    except Exception as exc:
        raise HTTPException(503, 'Consulta de habilidades indisponível') from exc
    if not rows:
        return []
    selected = year if year is not None else rows[0]['ano']
    return [{
        'area': r['area'], 'skill_num': r['skill_num'], 'performance': float(r['performance']),
        'descricao': r.get('descricao'), 'ano': selected,
        **{k: r.get(k) for k in FIELDS},
    } for r in rows if r.get('ano') == selected]


def available_years(client, code):
    # No máximo 120 chaves por edição. A consulta só lê a coluna ano desta escola.
    supported = sorted({get_file_year(p) for p in DATA_DIR.glob('habilidades_*.csv')} - {None})
    if not supported:
        return []
    try:
        query = client.table('school_skills').select('ano').eq('codigo_inep', code).in_('ano', supported)
        years = set()
        for start in range(0, 120 * len(supported), 480):
            rows = query.order('ano').order('area').order('skill_num').range(start, start + 479).execute().data
            years.update(r['ano'] for r in rows)
            if len(rows) < 480:
                break
        return sorted(years, reverse=True)
    except Exception as exc:
        raise HTTPException(503, 'Consulta das edições indisponível') from exc
