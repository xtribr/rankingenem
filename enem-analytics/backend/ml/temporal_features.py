"""Snapshots de previsão: cada linha usa somente informações disponíveis até sua edição."""
import numpy as np
import pandas as pd

SCORES = ('nota_cn', 'nota_ch', 'nota_lc', 'nota_mt', 'nota_redacao', 'nota_media')
VERSION = 'temporal-v2'


def snapshots(source: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por escola/ano observado; a ordem de entrada não altera os resultados."""
    df = source.loc[source.codigo_inep.astype(str).str.fullmatch(r'[0-9]{8}')].copy()
    if df.duplicated(['codigo_inep', 'ano']).any():
        raise ValueError('Duplicidade de escola e ano')
    df = df.sort_values(['codigo_inep', 'ano']).reset_index(drop=True)
    school, year = df.codigo_inep, df.ano
    groups = df.groupby('codigo_inep', sort=False)
    history = groups.cumcount() + 1
    features = dict(codigo_inep=school, ano=year, years_of_data=history,
                    n_years_history=history, porte=df.porte,
                    localizacao_rural=df.localizacao.eq('Rural').astype(int),
                    tipo_privada=df.tipo_escola.eq('Privada').astype(int))
    for col in (*SCORES, 'ranking_brasil'):
        x = df[col].astype(float)
        for lag in range(3):
            features[f'{col}_lag{lag+1}'] = groups[col].shift(lag)
        n = x.notna().groupby(school).cumsum().replace(0, np.nan)
        total = x.fillna(0).groupby(school).cumsum()
        mean = total / n
        if col == 'ranking_brasil':
            features['avg_historical_ranking'] = mean
            continue
        key = col.removeprefix('nota_')
        scores = x.groupby(school)
        std = scores.expanding().std(ddof=0).droplevel(0)
        by_year = x.groupby(year)
        above = x.gt(by_year.transform('mean'))
        # Uma edição ausente também interrompe a série consecutiva.
        breaks = (~above | groups.ano.diff().ne(1)).groupby(school).cumsum()
        streak = above.groupby([school, breaks]).cumsum()
        # Regressão sobre anos efetivos, inclusive quando a escola pulou uma edição.
        t = (year - 2000).where(x.notna(), 0).astype(float)
        tx = (t * x.fillna(0)).groupby(school).cumsum()
        tsum = t.groupby(school).cumsum()
        variance = (t * t).groupby(school).cumsum() - tsum**2 / n
        features.update({
            f'historical_mean_{key}': mean,
            f'historical_min_{key}': scores.cummin().groupby(school).ffill(),
            f'historical_max_{key}': scores.cummax().groupby(school).ffill(),
            f'volatility_{key}': std,
            f'cv_{key}': (std / mean.clip(lower=1)).where(n.ge(2), 1.0),
            f'percentile_rank_{key}': (by_year.rank(method='min')-1) * 100 / by_year.transform('count'),
            f'consecutive_above_mean_{key}': streak,
            f'trend_{key}': ((tx - tsum * mean) / variance.where(variance > 0)).fillna(0),
            f'yoy_{key}': scores.diff().where(groups.ano.diff().eq(1)),
        })
    return pd.DataFrame(features)


def training_pairs(source, min_years, target_years):
    history = snapshots(source)
    history = history.loc[history.years_of_data.ge(min_years - 1)].copy()
    history['ano'] += 1
    targets = source.loc[source.ano.isin(target_years) &
                         source.codigo_inep.astype(str).str.fullmatch(r'[0-9]{8}'),
                         ['codigo_inep', 'ano', 'ranking_brasil', *SCORES]].copy()
    # O ranking da edição avaliada é apenas metadado de segmentação, nunca feature.
    targets['_rank_percent'] = targets.ranking_brasil / targets.groupby('ano').codigo_inep.transform('size')
    targets.rename(columns={'ranking_brasil': '_ranking_brasil',
                            **{c: '_tv_' + c for c in SCORES}}, inplace=True)
    return history.merge(targets, on=['codigo_inep', 'ano'], validate='one_to_one').rename(
        columns={'ano': '_target_year'})
