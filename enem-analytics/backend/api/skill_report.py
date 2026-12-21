"""Serialização dos indicadores, antes de ordenar e limitar os resultados."""

from fastapi import HTTPException

from data.skill_evidence import FIELDS, evidence


def national_item(row):
    kind, info = evidence(row, national=True)
    if kind == 'suppressed':
        # O agregado antigo continua consultável apenas em /all (administrador).
        if any(k in row for k in FIELDS):
            return None
        kind = 'unverified'
    for k in ('limite_inf_95', 'limite_sup_95'):
        if k in info:
            info[k] = round(info[k] * 100, 4)
    return {
        'skill_num': int(row['skill_num']), 'performance': round(float(row['performance']) * 100, 1),
        'descricao': str(row['descricao']), 'evidence': kind, **info,
    }


def school_report(rows, national_df, limit):
    year = rows[0]['ano']
    if year >= 2025 and not set(FIELDS).issubset(national_df.columns):
        raise HTTPException(status_code=503, detail=f'Referência de {year} sem dados de evidência')
    national = {(r['area'], int(r['skill_num'])): r for r in national_df.to_dict('records')
                if int(r['ano']) == year}
    eligible, descriptive = [], []
    for row in rows:
        kind, info = evidence(row)
        if kind == 'suppressed':
            continue
        area, number = row['area'], row['skill_num']
        ref = national.get((area, number))
        if ref is None:
            raise HTTPException(status_code=503, detail='Referência nacional incompleta')
        ref_kind, _ = evidence(ref, national=True)
        item = {k: row[k] for k in ('area', 'skill_num', 'performance', 'descricao')}
        item['descricao'] = item['descricao'] or ref.get('descricao') or f'Habilidade {number}'
        item.update(info)
        if kind not in ('eligible', 'legacy') or ref_kind not in ('eligible', 'legacy'):
            # Sem diferença, status ou ordenação pedagógica. Clientes antigos não
            # devem interpretar a linha como uma força ou uma fragilidade.
            item['evidence'] = kind if kind != 'eligible' else 'limited_reference'
            descriptive.append(item)
            continue
        avg = round(float(ref['performance']) * 100, 1)
        diff = round(item['performance'] - avg, 1)
        item.update(evidence=kind, national_avg=avg, diff=diff,
                    status='above' if diff > 0 else 'below' if diff < 0 else 'equal')
        eligible.append(item)
    eligible.sort(key=lambda r: r['performance'])
    areas = {a: [r for r in eligible if r['area'] == a][:limit] for a in ('CN','CH','LC','MT')}
    return {
        'total_skills': len(eligible) + len(descriptive),
        'comparable_skills': len(eligible),
        'worst_overall': eligible[:limit], 'by_area': areas,
        'descriptive_only': sorted(descriptive, key=lambda r: (r['area'], r['skill_num'])),
    }
