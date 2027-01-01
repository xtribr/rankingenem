"""
Clustering API endpoints for ENEM Analytics
School personas and similar schools
"""

import asyncio
import logging
import threading

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional

import numpy as np
from ml.clustering_model import SchoolClusteringModel
from data.year_resolver import get_latest_year_from_df, get_previous_year_from_df
from api.auth.authorization import get_authorized_school_user
from api.auth.supabase_dependencies import UserProfile, get_current_admin
from api.safe_logging import log_failure

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/clusters", tags=["clusters"])

_model_lock = threading.Lock()
_train_lock = threading.Lock()
_clustering_model = None


class TrainingInProgress(Exception):
    pass


def get_clustering_model() -> SchoolClusteringModel:
    """Get or create clustering model instance"""
    global _clustering_model
    if _clustering_model is not None:
        return _clustering_model

    with _model_lock:
        if _clustering_model is not None:
            return _clustering_model

        candidate = SchoolClusteringModel()
        if not candidate.load_model():
            result = candidate.train()
            if "error" in result:
                raise RuntimeError("Treino indisponível")

        _clustering_model = candidate
        return _clustering_model


def _train_and_publish() -> dict:
    global _clustering_model

    if not _train_lock.acquire(blocking=False):
        raise TrainingInProgress()

    try:
        with _model_lock:
            existing = _clustering_model
            if existing is not None:
                candidate = SchoolClusteringModel(
                    n_clusters=existing.n_clusters,
                    model_dir=existing.model_dir,
                )
            else:
                candidate = SchoolClusteringModel()

        result = candidate.train()

        if "error" in result:
            raise RuntimeError("Treino indisponível")

        with _model_lock:
            _clustering_model = candidate
        return result

    finally:
        _train_lock.release()


@router.get("/personas")
async def get_all_personas(
    _: UserProfile = Depends(get_current_admin),
):
    """
    Get all school personas (cluster descriptions)

    Returns:
        List of cluster personas with descriptions
    """
    model = await asyncio.to_thread(get_clustering_model)
    return {
        'personas': model.get_cluster_summary()
    }


@router.post("/train")
async def train_model(
    _: UserProfile = Depends(get_current_admin),
):
    """
    Train or retrain the clustering model

    Returns:
        Training metrics
    """
    try:
        return await asyncio.to_thread(_train_and_publish)
    except TrainingInProgress:
        raise HTTPException(
            status_code=409,
            detail="Já existe um treinamento em andamento.",
        ) from None
    except Exception as exc:
        log_failure(logger, "Falha no treino de clusters", exc)
        raise HTTPException(
            status_code=500,
            detail="Não foi possível treinar o modelo.",
        ) from None


@router.get("/{codigo_inep}/cluster")
async def get_school_cluster(
    codigo_inep: str,
    _: UserProfile = Depends(get_authorized_school_user),
):
    """
    Get cluster/persona for a specific school

    Args:
        codigo_inep: School INEP code

    Returns:
        Cluster information including persona and scores
    """
    model = await asyncio.to_thread(get_clustering_model)

    result = model.predict_cluster(codigo_inep)

    if result is None:
        raise HTTPException(status_code=404, detail="School not found or insufficient data")

    return result


@router.get("/{codigo_inep}/similar")
async def get_similar_schools(
    codigo_inep: str,
    limit: int = Query(10, ge=1, le=50),
    same_cluster: bool = Query(True),
    _: UserProfile = Depends(get_authorized_school_user),
):
    """
    Find schools similar to the given school

    Args:
        codigo_inep: School INEP code
        limit: Maximum number of similar schools
        same_cluster: Only include schools from the same cluster

    Returns:
        List of similar schools sorted by similarity
    """
    model = await asyncio.to_thread(get_clustering_model)

    # First get the school's cluster
    school_cluster = model.predict_cluster(codigo_inep)
    if school_cluster is None:
        raise HTTPException(status_code=404, detail="School not found")

    similar = model.get_similar_schools(codigo_inep, limit, same_cluster)

    return {
        'codigo_inep': codigo_inep,
        'school_cluster': school_cluster,
        'similar_schools': similar
    }


@router.get("/{codigo_inep}/similar-improved")
async def get_similar_improved_schools(
    codigo_inep: str,
    limit: int = Query(10, ge=1, le=50),
    min_improvement: float = Query(10.0, ge=0),
    _: UserProfile = Depends(get_authorized_school_user),
):
    """
    Find similar schools that improved significantly

    These are schools that:
    - Had similar scores to the target school in the previous cycle
    - Improved by at least min_improvement points in the latest cycle

    Args:
        codigo_inep: School INEP code
        limit: Maximum number of schools
        min_improvement: Minimum improvement in nota_media

    Returns:
        List of similar schools that improved
    """
    model = await asyncio.to_thread(get_clustering_model)

    # Get school's cluster first
    school_cluster = model.predict_cluster(codigo_inep)
    if school_cluster is None:
        raise HTTPException(status_code=404, detail="School not found")

    improved = model.get_improved_similar_schools(codigo_inep, limit, min_improvement)

    return {
        'codigo_inep': codigo_inep,
        'school_cluster': school_cluster,
        'improved_similar_schools': improved,
        'insight': f'Schools similar to yours that improved by {min_improvement}+ points in the latest cycle'
    }


@router.get("/stats")
async def get_cluster_stats(
    _: UserProfile = Depends(get_current_admin),
):
    """
    Get statistics about the clustering

    Returns:
        Cluster distribution and statistics
    """
    model = await asyncio.to_thread(get_clustering_model)

    if model.df is None:
        model.df = model._load_data()

    # Get cluster distribution
    summary = model.get_cluster_summary()

    # Calculate sizes
    latest_year = get_latest_year_from_df(model.df)
    previous_year = get_previous_year_from_df(model.df, latest_year)
    if latest_year is None:
        raise HTTPException(status_code=500, detail="No ENEM cycle available for clustering stats")

    df_latest = model.df[model.df['ano'] == latest_year]

    # Batch predict: extract feature matrix, scale, and predict in one pass
    features_df = df_latest[model.feature_cols].dropna()
    cluster_sizes = {}
    if len(features_df) > 0 and model.model is not None and model.scaler is not None:
        X_scaled = model.scaler.transform(features_df.values)
        labels = model.model.predict(X_scaled)
        unique, counts = np.unique(labels, return_counts=True)
        cluster_sizes = dict(zip(unique.tolist(), counts.tolist()))

    # Add sizes to summary
    for s in summary:
        s['size'] = cluster_sizes.get(s['cluster'], 0)

    return {
        'year': latest_year,
        'comparison_years': {'previous': previous_year, 'current': latest_year},
        'n_clusters': model.n_clusters,
        'cluster_summary': summary,
        'total_schools': sum(cluster_sizes.values())
    }
