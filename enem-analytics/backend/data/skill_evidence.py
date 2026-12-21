"""Política da candidata de 2025. Não inferir confiabilidade a partir do percentual."""

import math


FIELDS = ('n_avaliacoes', 'n_acertos', 'n_participantes', 'n_itens', 'limite_inf_95', 'limite_sup_95')
MIN_PEOPLE = 10
# Sem comparação até revisão de população / tratamento de itens abandonados.
REVIEW_2025 = {('LC', 8), ('MT', 21), ('CN', 25), ('MT', 22)}


def evidence(row, *, national=False):
    """Não confiar nos flags do CSV. Devolver motivo e campos validados ou suprimir."""
    year = int(row['ano'])
    if year < 2025:
        return 'legacy', {}
    try:
        values = [float(row[k]) for k in FIELDS]
        if not all(math.isfinite(x) for x in values) or not all(x.is_integer() for x in values[:4]):
            return 'suppressed', {}
        trials, hits, people, items = map(int, values[:4])
        lower, upper = values[4:]
        score = float(row['performance'])
        scale, tolerance = (1, 0.000000501) if national else (100, 0.005001)
        if not (MIN_PEOPLE <= people <= trials <= people * items and 1 <= items <= trials
                and 0 <= hits <= trials and 0 <= lower <= score <= upper <= scale
                and abs(scale * hits / trials - score) <= tolerance):
            return 'suppressed', {}
    except (KeyError, ValueError, TypeError, OverflowError):
        return 'suppressed', {}
    info = dict(zip(FIELDS, (trials, hits, people, items, lower, upper)))
    if year == 2025 and (row['area'], int(row['skill_num'])) in REVIEW_2025:
        return 'pending_review', info
    return ('single_item' if items == 1 else 'eligible'), info


def comparable_national(df):
    """Para rankings e motores; /all pode mostrar também os descritivos identificados."""
    return df.loc[[evidence(r, national=True)[0] in ('eligible', 'legacy')
                   for r in df.to_dict('records')]]
