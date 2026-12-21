"""Referência nacional da mesma edição dos dados da escola."""

from functools import lru_cache
from pathlib import Path

import pandas as pd

from data.year_resolver import find_latest_skills_file, get_file_year

DATA_DIR = Path(__file__).resolve().parent
EXPECTED_SKILLS = {(area, n) for area in ('CH', 'CN', 'LC', 'MT') for n in range(1, 31)}


def read_national_skills(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    required = {'ano', 'area', 'skill_num', 'performance', 'descricao'}
    if not required.issubset(df.columns) or df[list(required)].isna().any().any():
        raise ValueError(f'{path.name}: colunas obrigatórias ausentes ou incompletas')
    if not df['ano'].eq(get_file_year(path)).all():
        raise ValueError(f'{path.name}: ano do conteúdo incompatível com o nome')
    pairs = set(zip(df['area'], df['skill_num']))
    if pairs != EXPECTED_SKILLS or len(df) != len(EXPECTED_SKILLS):
        raise ValueError(f'{path.name}: esperadas 120 habilidades distintas, 30 por área')
    if not pd.to_numeric(df['performance'], errors='coerce').between(0, 1).all():
        raise ValueError(f'{path.name}: performance deve estar entre 0 e 1')
    return df


@lru_cache(maxsize=12)
def get_skills_df(ano: int | None = None) -> pd.DataFrame | None:
    # Imagem imutável: arquivos novos só entram em um novo deploy.
    path = find_latest_skills_file(DATA_DIR) if ano is None else DATA_DIR / f'habilidades_{ano}.csv'
    return read_national_skills(path) if path and path.is_file() else None


def get_skills_year() -> int | None:
    df = get_skills_df()
    return int(df['ano'].iloc[0]) if df is not None else None
