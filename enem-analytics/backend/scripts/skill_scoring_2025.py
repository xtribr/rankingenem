"""Acerto observado (não TRI), por escola e habilidade, na edição 2025."""

import csv
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.audit_skills_2025 import MINIMUM, item_codes

# Divergências RESULTADOS x ITENS: colocar o item todo em quarentena, não só uma cor.
CONFLICTS = {('LC', '158737', 'B', 'D'), ('CN', '141774', 'X', 'C')}
QUARANTINE = {(area, item) for area, item, _, _ in CONFLICTS}


def load_maps(path: Path):
    codes = item_codes(path)  # valida posições, idiomas, 4 áreas e habilidades 1..30
    maps = defaultdict(dict)
    identities = {}
    with path.open(encoding='latin-1', newline='') as f:
        for row in csv.DictReader(f, delimiter=';'):
            area, code, lang = row['SG_AREA'], row['CO_PROVA'], row['TP_LINGUA']
            item, key = row['CO_ITEM'], row['TX_GABARITO']
            abandoned = row['IN_ITEM_ABAN']
            if not item or abandoned not in ('0', '1') or key not in set('ABCDEX'):
                raise ValueError(f'Item inválido: {area}/{code}')
            skill = int(row['CO_HABILIDADE'])
            identity = skill, key, abandoned
            if identities.setdefault((area, item), identity) != identity:
                raise ValueError(f'Item inconsistente: {area}/{item}')
            pos = int(row['CO_POSICAO']) - {'LC': 1, 'CH': 46, 'CN': 91, 'MT': 136}[area]
            keep = abandoned == '0' and key != 'X' and (area, item) not in QUARANTINE
            for language in (['0', '1'] if area == 'LC' and not lang else [lang]):
                maps[area, code, language][pos] = (item, skill, key, keep)
    return codes, {k: [v[i] for i in range(45)] for k, v in maps.items()}


def checked_positions(area, lang, key, items):
    if area == 'LC':
        if len(key) != 50 or lang not in ('0', '1'):
            raise ValueError('Língua ou gabarito de LC inválido')
        key = (key[:5] if lang == '0' else key[5:10]) + key[10:]
    if len(key) != 45 or len(items) != 45:
        raise ValueError('Comprimento do gabarito inválido')
    positions = []
    for i, (item, skill, expected, keep) in enumerate(items):
        if key[i] != expected and (area, item, expected, key[i]) not in CONFLICTS:
            raise ValueError(f'Novo conflito no gabarito: {area}/{item}')
        if keep:
            positions.append((i, item, skill, expected))
    return positions


class AreaScores:
    """Cada pessoa contribui uma vez por habilidade, mesmo com vários itens."""

    def __init__(self, area, schools):
        self.area = area
        self.schools = schools
        self.counts = np.zeros((len(schools), 30, 4), dtype=np.int64)
        self.seen = {}
        self.skill_of = {}
        self.students = np.zeros(len(schools), dtype=np.int64)

    def add(self, indices, responses, positions):
        if any(len(r) != 45 for r in responses):
            raise ValueError('Comprimento das respostas inválido')
        matrix = np.frombuffer(''.join(responses).encode('ascii'), dtype=np.uint8).reshape(-1, 45)
        if not np.isin(matrix, list(b'ABCDE.*')).all():
            raise ValueError('Resposta com símbolo desconhecido')
        schools, start, n = np.unique(indices, return_index=True, return_counts=True)
        # O SQL fornece cada lote ordenado por escola; reduceat depende dessa ordem.
        if np.any(np.diff(indices) < 0):
            raise ValueError('Lote não ordenado por escola')
        self.students[schools] += n
        by_skill = defaultdict(list)
        for i, item, skill, key in positions:
            if item not in self.seen:
                self.seen[item] = np.zeros(len(self.schools), dtype=bool)
                self.skill_of[item] = skill
            self.seen[item][schools] = True
            by_skill[skill].append((i, ord(key)))
        for skill, cols in by_skill.items():
            m = len(cols)
            correct = sum((matrix[:, i] == key).astype(np.int16) for i, key in cols)
            hits = np.add.reduceat(correct, start, dtype=np.int64)
            self.counts[schools, skill - 1] += np.column_stack((hits, n * m, n, n * m * m))

    def frames(self):
        distinct = np.zeros((len(self.schools), 30), dtype=np.int64)
        national = np.zeros(30, dtype=np.int64)
        for item, mask in self.seen.items():
            h = self.skill_of[item] - 1
            distinct[mask, h] += 1
            national[h] += 1
        i, j = np.nonzero(self.counts[:, :, 1])
        school = metrics(self.area, j + 1, self.counts[i, j], distinct[i, j], 100)
        school.insert(0, 'codigo_inep', np.asarray(self.schools)[i])
        active = national > 0
        country = metrics(self.area, np.where(active)[0] + 1, self.counts.sum(axis=0)[active],
                          national[active], 1)
        return school, country


def metrics(area, skills, counts, items, scale):
    hits, trials, people, sum_squared = counts.T
    p = hits / trials
    # Hoeffding ponderado: unidade independente = pessoa, peso = nº de itens expostos.
    # Limites conservadores por célula; não tratam respostas da mesma pessoa como iid.
    half = np.sqrt(np.log(40) * sum_squared / 2) / trials
    digits = 2 if scale == 100 else 6
    return pd.DataFrame({
        'ano': 2025, 'area': area, 'skill_num': skills,
        'performance': np.round(scale * p, digits), 'n_avaliacoes': trials,
        'n_acertos': hits, 'n_participantes': people, 'n_itens': items,
        'limite_inf_95': np.round(scale * np.maximum(0, p - half), digits),
        'limite_sup_95': np.round(scale * np.minimum(1, p + half), digits),
        'abaixo_corte': people < MINIMUM, 'item_unico': items == 1,
    })
