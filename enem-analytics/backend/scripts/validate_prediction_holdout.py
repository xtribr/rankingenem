"""Backtest integral da edição mais recente, sem gravar ou ajustar os artefatos."""
import json

import numpy as np

from ml.prediction_model import ENEMPredictionModel, TARGETS
from ml.prediction_quality import SCORE_BOUNDS, apply_prediction_guardrails, build_snapshot_from_feature_row
from ml.preprocessor import ENEMPreprocessor


def rmse(actual, predicted):
    return float(np.sqrt(np.mean(np.square(actual - predicted))))


def evaluate(preprocessor, target, predictor):
    dataset = preprocessor.prepare_training_dataset(target_col=target, min_years=3)
    latest = int(dataset._target_year.max())
    train = dataset[dataset._target_year < latest]
    test = dataset[dataset._target_year == latest]
    features = [k for k in train if not k.startswith('_') and k != 'codigo_inep']
    model = predictor._get_model().fit(train[features], train._target_value)
    raw = model.predict(test[features])
    # Nenhum rótulo da edição em teste entra na apresentação dos resultados.
    error = rmse(train._target_value.to_numpy(), model.predict(train[features]))
    area = target.removeprefix('nota_')
    bounds = SCORE_BOUNDS[target]
    shown = []
    for row, score in zip(test[features].to_dict('records'), raw, strict=True):
        snapshot = build_snapshot_from_feature_row(row, area)
        score = float(np.clip(score, bounds['min'], bounds['max']))
        ci = {'low': max(bounds['min'], score - 1.96 * error), 'high': min(bounds['max'], score + 1.96 * error)}
        shown.append(apply_prediction_guardrails(area, score, ci, snapshot, error)['display_score'])
    actual = test._target_value.to_numpy()
    baseline = rmse(actual, test[target + '_lag1'].to_numpy())
    calibrated = rmse(actual, np.asarray(shown))
    return dict(target=target, year=latest, samples=len(actual), raw=rmse(actual, raw),
                calibrated=calibrated, persistence=baseline, review=calibrated >= baseline)


def validate_holdout(processor, predictor):
    reports = [evaluate(processor, col, predictor) for col in TARGETS]
    year = int(processor.df.ano.max())
    for row in reports:
        if row['year'] != year or not np.isfinite([row['raw'], row['persistence'], row['calibrated']]).all():
            raise ValueError(f"Validação temporal incompleta para {row['target']}")
        print(json.dumps(row, allow_nan=False), flush=True)
    return reports


if __name__ == '__main__':
    processor = ENEMPreprocessor()
    processor.validate_training_sources()
    results = validate_holdout(processor, ENEMPredictionModel())
    if any(r['review'] for r in results):
        raise SystemExit(2)
