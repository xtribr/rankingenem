from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from ml.preprocessor import ENEMPreprocessor
from ml.temporal_features import SCORES, snapshots, training_pairs
from scripts import retrain_prediction_models as cli


def frame():
    return pd.DataFrame([
        dict(codigo_inep=code, ano=year, ranking_brasil=i + 1, porte=1,
             localizacao='Rural', tipo_escola='Pública',
             **{col: 600 + year - 2020 - 50*i for col in SCORES})
        for year in range(2020, 2025) for i, code in enumerate(('10000000', '20000000'))
    ])


def test_future_and_target_cannot_affect_training_inputs():
    source = frame()
    future = source.ano.ge(2023)
    mutated = source.copy()
    mutated.loc[future, [*SCORES, 'porte', 'ranking_brasil']] = 900
    def inputs(df):
        base = training_pairs(df, 3, [2023])
        return base.loc[:, ~base.columns.str.startswith('_')]
    pd.testing.assert_frame_equal(inputs(source), inputs(mutated.sample(frac=1, random_state=1)))
    assert 'ano' not in inputs(source)
    assert inputs(source).consecutive_above_mean_cn.tolist() == [3, 0]


def test_only_pairs_with_observed_previous_edition_and_score():
    df = frame()
    df = df.loc[~((df.codigo_inep == '10000000') & (df.ano == 2023))].copy()
    df.loc[df.ano == 2023, 'nota_mt'] = float('nan')
    p = ENEMPreprocessor.__new__(ENEMPreprocessor)
    p.df = df
    assert p.prepare_training_dataset('nota_mt', target_years=[2024]).empty
    assert len(p.prepare_training_dataset('nota_cn', target_years=[2024])) == 1
    assert p.temporal_snapshot('10000000')['consecutive_above_mean_cn'] == 1
    assert p.temporal_snapshot('99999999') is None


def test_serving_and_backtest_use_identical_inputs():
    p = ENEMPreprocessor.__new__(ENEMPreprocessor)
    p.df = frame()
    pairs = p.prepare_training_dataset('nota_media', target_years=[2024])
    p.df = p.df[p.df.ano < 2024]
    served = p.temporal_snapshot('10000000')
    assert not any(k.startswith('_tv_') for k in pairs)
    expected = pairs.drop(columns=[k for k in pairs if k.startswith('_') or k == 'codigo_inep'])
    pd.testing.assert_series_equal(expected.iloc[0], pd.Series(served), check_names=False)


def test_duplicate_key_rejected():
    df = frame()
    with pytest.raises(ValueError, match='Duplicidade'):
        snapshots(pd.concat([df, df.iloc[:1]]))


def test_failed_gates_block_promotion_without_optional_flag(tmp_path):
    with (patch('sys.argv', ['retrain', '--model-dir', str(tmp_path), '--promote-to', str(Path('models'))]),
          patch.object(cli, 'ENEMPredictionModel') as model, patch.object(cli, 'ENEMPreprocessor') as prep,
          patch.object(cli, 'promote_artifacts') as promote):
        prep.return_value.get_data_provenance.return_value = {}
        model.return_value.train_all.return_value = {}
        assert cli.main() == 2
        promote.assert_not_called()


def test_regression_against_previous_score_blocks_promotion(tmp_path):
    with (patch('sys.argv', ['retrain', '--model-dir', str(tmp_path), '--promote-to', 'models']),
          patch.object(cli, 'ENEMPredictionModel') as model, patch.object(cli, 'ENEMPreprocessor') as prep,
          patch.object(cli, 'promote_artifacts') as promote, patch.object(cli, 'gates_pass', return_value=True),
          patch.object(cli, 'validate_holdout') as check):
        prep.return_value.get_data_provenance.return_value = {}
        model.return_value.train_all.return_value = {}
        check.return_value = [{'target': col, 'review': col == 'nota_redacao'} for col in cli.TARGETS]
        assert cli.main() == 2
        assert (tmp_path / 'holdout.json').is_file()
        promote.assert_not_called()
