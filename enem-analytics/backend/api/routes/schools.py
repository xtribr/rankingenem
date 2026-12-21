"""School endpoints for ENEM Analytics API."""

from fastapi import APIRouter, Depends, Query, HTTPException
from typing import Optional, List, Dict
from pydantic import BaseModel

from api.auth.authorization import get_authorized_school_user
from api.auth.supabase_dependencies import UserProfile, get_current_admin, get_optional_user
from api.skill_report import national_item, school_report
from data.skill_evidence import comparable_national
from api import skill_store
from starlette.concurrency import run_in_threadpool
from data.national_skills import get_skills_df, get_skills_year

# Supabase-backed data layer. Imported as a module so route handlers named
# list_schools, search_schools, etc. don't collide with the store functions.
from data import supabase_store

router = APIRouter()

def fetch_school_skills_from_supabase(codigo_inep: str, ano: Optional[int] = None) -> List[Dict]:
    return skill_store.fetch(get_supabase_store(), codigo_inep, ano)


def get_available_years(codigo_inep: str) -> List[int]:
    return skill_store.available_years(get_supabase_store(), codigo_inep)


class SchoolScore(BaseModel):
    ano: int
    nota_cn: Optional[float] = None
    nota_ch: Optional[float] = None
    nota_lc: Optional[float] = None
    nota_mt: Optional[float] = None
    nota_redacao: Optional[float] = None
    nota_media: Optional[float] = None
    ranking_brasil: Optional[int] = None
    desempenho_habilidades: Optional[float] = None
    competencia_redacao_media: Optional[float] = None


class SchoolSummary(BaseModel):
    codigo_inep: str
    nome_escola: str
    uf: Optional[str] = None
    municipio: Optional[str] = None
    tipo_escola: Optional[str] = None
    localizacao: Optional[str] = None
    porte: Optional[int] = None
    porte_label: Optional[str] = None
    qt_matriculas: Optional[int] = None
    ultimo_ranking: Optional[int] = None
    ranking_uf: Optional[int] = None
    ultima_nota: Optional[float] = None
    media_cn: Optional[float] = None
    media_ch: Optional[float] = None
    media_lc: Optional[float] = None
    media_mt: Optional[float] = None
    media_redacao: Optional[float] = None
    anos_participacao: Optional[int] = None


class SchoolDetail(BaseModel):
    codigo_inep: str
    nome_escola: str
    uf: Optional[str] = None
    tipo_escola: Optional[str] = None
    historico: List[SchoolScore]
    tendencia: Optional[str] = None
    melhor_ano: Optional[int] = None
    melhor_ranking: Optional[int] = None


class SchoolSeoIndexItem(BaseModel):
    codigo_inep: str
    ano: int


class SchoolSeoIndex(BaseModel):
    ano: int
    offset: int
    limit: int
    total: int
    schools: List[SchoolSeoIndexItem]


def get_supabase_store():
    """Get Supabase store client"""
    from data.supabase_store import get_client
    return get_client()


@router.get("/", response_model=List[SchoolSummary])
async def list_schools(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    search: Optional[str] = None,
    uf: Optional[str] = None,
    municipio: Optional[str] = None,
    tipo_escola: Optional[str] = None,
    localizacao: Optional[str] = None,
    porte: Optional[int] = None,
    min_participantes: Optional[int] = Query(None, ge=0),
    max_participantes: Optional[int] = Query(None, ge=0),
    min_media: Optional[float] = Query(None, ge=0),
    max_media: Optional[float] = Query(None, ge=0),
    ano: Optional[int] = None,
    order_by: str = Query("ranking", pattern="^(ranking|nota|nome)$"),
    order: str = Query("asc", pattern="^(asc|desc)$"),
    _: Optional[UserProfile] = Depends(get_optional_user),
):
    """
    List schools with pagination and filtering.

    Filters:
    - uf: State code (e.g., SP, RJ, CE)
    - municipio: Exact municipality name from INEP data
    - tipo_escola: "Privada" or "Pública"
    - localizacao: "Urbana" or "Rural"
    - porte: 1-5 (1=Muito pequena, 2=Pequena, 3=Média, 4=Grande, 5=Muito grande)
    - search: Search by name or INEP code
    """
    records = supabase_store.list_schools(
        page=page,
        limit=limit,
        search=search,
        uf=uf,
        municipio=municipio,
        tipo_escola=tipo_escola,
        localizacao=localizacao,
        porte=porte,
        min_participantes=min_participantes,
        max_participantes=max_participantes,
        min_media=min_media,
        max_media=max_media,
        ano=ano,
        order_by=order_by,
        order=order
    )

    return [
        SchoolSummary(
            codigo_inep=str(r["codigo_inep"]),
            nome_escola=str(r["nome_escola"]),
            uf=r.get("uf"),
            municipio=r.get("municipio"),
            tipo_escola=r.get("tipo_escola"),
            localizacao=r.get("localizacao"),
            porte=r.get("porte"),
            porte_label=r.get("porte_label"),
            qt_matriculas=r.get("qt_matriculas"),
            ultimo_ranking=r.get("ultimo_ranking"),
            ranking_uf=r.get("ranking_uf"),
            ultima_nota=r.get("ultima_nota"),
            media_cn=r.get("media_cn"),
            media_ch=r.get("media_ch"),
            media_lc=r.get("media_lc"),
            media_mt=r.get("media_mt"),
            media_redacao=r.get("media_redacao"),
            anos_participacao=r.get("anos_participacao", 1)
        )
        for r in records
    ]


@router.get("/filter-bounds")
async def filter_bounds(
    uf: Optional[str] = None,
    municipio: Optional[str] = None,
    tipo_escola: Optional[str] = None,
    localizacao: Optional[str] = None,
    ano: Optional[int] = None,
    _: Optional[UserProfile] = Depends(get_optional_user),
):
    """Limites (min/max de alunos e media) do recorte atual, para os sliders de range."""
    return supabase_store.get_filter_bounds(
        uf=uf, municipio=municipio, tipo_escola=tipo_escola,
        localizacao=localizacao, ano=ano,
    )


@router.get("/top")
async def get_top_schools(
    ano: Optional[int] = None,
    limit: int = Query(10, ge=1, le=100),
    uf: Optional[str] = None,
    municipio: Optional[str] = None,
    tipo_escola: Optional[str] = None,
    localizacao: Optional[str] = None,
    porte: Optional[int] = None,
    _: Optional[UserProfile] = Depends(get_optional_user),
):
    """
    Get top ranked schools.

    Filters:
    - uf: State code (e.g., SP, RJ, CE)
    - municipio: Exact municipality name from INEP data
    - tipo_escola: "Privada" or "Pública"
    - localizacao: "Urbana" or "Rural"
    - porte: 1-5 (1=Muito pequena, 2=Pequena, 3=Média, 4=Grande, 5=Muito grande)
    """
    return supabase_store.get_top_schools(
        limit=limit,
        ano=ano,
        uf=uf,
        municipio=municipio,
        tipo_escola=tipo_escola,
        localizacao=localizacao,
        porte=porte
    )


@router.get("/municipios")
async def list_municipios(
    ano: Optional[int] = None,
    uf: Optional[str] = None,
    _: Optional[UserProfile] = Depends(get_optional_user),
):
    """
    Lista municipios disponíveis no ranking.

    Use com uf para popular filtro dependente de estado sem carregar uma lista
    nacional grande no frontend.
    """
    municipios = supabase_store.list_municipios(ano=ano, uf=uf)
    return {
        "ano": ano or supabase_store.get_latest_year(),
        "uf": uf.upper() if uf else None,
        "total": len(municipios),
        "municipios": municipios,
    }


@router.get("/search")
async def search_schools(
    q: str = Query(..., min_length=2),
    limit: int = Query(20, ge=1, le=100),
    _: Optional[UserProfile] = Depends(get_optional_user),
):
    """
    Quick search for schools by name or INEP code.
    """
    return supabase_store.search_schools(q=q, limit=limit)


@router.get("/seo-index", response_model=SchoolSeoIndex)
async def get_school_seo_index(
    offset: int = Query(0, ge=0),
    limit: int = Query(5000, ge=1, le=5000),
):
    """Latest-year ranked school codes for the public sitemap."""
    return supabase_store.list_school_seo_index(offset=offset, limit=limit)


@router.get("/{codigo_inep}", response_model=SchoolDetail)
async def get_school(
    codigo_inep: str,
    _: UserProfile = Depends(get_authorized_school_user),
):
    """
    Get detailed information for a specific school.
    """
    result = supabase_store.get_school_detail(codigo_inep)

    if result is None:
        raise HTTPException(status_code=404, detail=f"School {codigo_inep} not found")

    # Convert history dicts to SchoolScore models
    historico = [
        SchoolScore(
            ano=h["ano"],
            nota_cn=h.get("nota_cn"),
            nota_ch=h.get("nota_ch"),
            nota_lc=h.get("nota_lc"),
            nota_mt=h.get("nota_mt"),
            nota_redacao=h.get("nota_redacao"),
            nota_media=h.get("nota_media"),
            ranking_brasil=h.get("ranking_brasil"),
            desempenho_habilidades=h.get("desempenho_habilidades"),
            competencia_redacao_media=h.get("competencia_redacao_media")
        )
        for h in result["historico"]
    ]

    return SchoolDetail(
        codigo_inep=result["codigo_inep"],
        nome_escola=result["nome_escola"],
        uf=result.get("uf"),
        tipo_escola=result.get("tipo_escola"),
        historico=historico,
        tendencia=result.get("tendencia"),
        melhor_ano=result.get("melhor_ano"),
        melhor_ranking=result.get("melhor_ranking")
    )


@router.get("/{codigo_inep}/summary")
async def get_school_summary(
    codigo_inep: str,
    _: Optional[UserProfile] = Depends(get_optional_user),
):
    """
    Public summary for a school: latest-year snapshot only (ranking + scores).
    Used by the public vitrine. Deep history/analysis stays behind auth.
    """
    result = supabase_store.get_school_detail(codigo_inep)

    if result is None:
        raise HTTPException(status_code=404, detail=f"School {codigo_inep} not found")

    historico = result.get("historico") or []
    latest = historico[-1] if historico else {}

    return {
        "codigo_inep": result["codigo_inep"],
        "nome_escola": result["nome_escola"],
        "uf": result.get("uf"),
        "municipio": result.get("municipio"),
        "tipo_escola": result.get("tipo_escola"),
        "anos_participacao": len(historico),
        "ultimo_ano": latest.get("ano"),
        "ranking_brasil": latest.get("ranking_brasil"),
        "ranking_uf": latest.get("ranking_uf"),
        "nota_media": latest.get("nota_media"),
        "nota_cn": latest.get("nota_cn"),
        "nota_ch": latest.get("nota_ch"),
        "nota_lc": latest.get("nota_lc"),
        "nota_mt": latest.get("nota_mt"),
        "nota_redacao": latest.get("nota_redacao"),
    }


@router.get("/{codigo_inep}/history")
async def get_school_history(
    codigo_inep: str,
    _: UserProfile = Depends(get_authorized_school_user),
):
    """Get complete history for a school with year-over-year comparison"""
    client = get_supabase_store()
    result = client.table("enem_results").select(
        "ano, nome_escola, uf, dependencia, media_cn, media_ch, media_lc, "
        "media_mt, media_redacao, media_geral, ranking_nacional, ranking_uf, "
        "desempenho_habilidades, competencia_redacao_media, nota_tri_media"
    ).eq("codigo_inep", codigo_inep).order("ano").execute()

    if not result.data:
        raise HTTPException(status_code=404, detail=f"School {codigo_inep} not found")

    latest = result.data[-1]
    history = []
    prev_ranking = None
    prev_nota = None

    for row in result.data:
        ranking = row.get("ranking_nacional")
        nota = float(row["media_geral"]) if row.get("media_geral") else None

        ranking_change = None
        nota_change = None
        if ranking is not None and prev_ranking is not None:
            ranking_change = prev_ranking - ranking
        if nota is not None and prev_nota is not None:
            nota_change = round(nota - prev_nota, 2)

        history.append({
            "ano": row["ano"],
            "ranking_brasil": ranking,
            "ranking_uf": row.get("ranking_uf"),
            "ranking_change": ranking_change,
            "nota_media": round(nota, 2) if nota else None,
            "nota_change": nota_change,
            "nota_cn": float(row["media_cn"]) if row.get("media_cn") else None,
            "nota_ch": float(row["media_ch"]) if row.get("media_ch") else None,
            "nota_lc": float(row["media_lc"]) if row.get("media_lc") else None,
            "nota_mt": float(row["media_mt"]) if row.get("media_mt") else None,
            "nota_redacao": float(row["media_redacao"]) if row.get("media_redacao") else None,
            "nota_tri_media": float(row["nota_tri_media"]) if row.get("nota_tri_media") is not None else None,
            "desempenho_habilidades": float(row["desempenho_habilidades"]) if row.get("desempenho_habilidades") is not None else None,
            "competencia_redacao_media": float(row["competencia_redacao_media"]) if row.get("competencia_redacao_media") is not None else None,
        })
        prev_ranking = ranking
        prev_nota = nota

    return {
        "codigo_inep": codigo_inep,
        "nome_escola": latest.get("nome_escola"),
        "uf": latest.get("uf"),
        "tipo_escola": latest.get("dependencia"),
        "anos_participacao": len(history),
        "history": history
    }


@router.get("/compare/{inep1}/{inep2}")
async def compare_schools(
    inep1: str,
    inep2: str,
    _: UserProfile = Depends(get_current_admin),
):
    """Compare two schools side by side"""
    client = get_supabase_store()

    r1 = client.table("enem_results").select(
        "ano, nome_escola, uf, media_geral, ranking_nacional"
    ).eq("codigo_inep", inep1).order("ano").execute()

    r2 = client.table("enem_results").select(
        "ano, nome_escola, uf, media_geral, ranking_nacional"
    ).eq("codigo_inep", inep2).order("ano").execute()

    if not r1.data:
        raise HTTPException(status_code=404, detail=f"School {inep1} not found")
    if not r2.data:
        raise HTTPException(status_code=404, detail=f"School {inep2} not found")

    years1 = {r["ano"]: r for r in r1.data}
    years2 = {r["ano"]: r for r in r2.data}
    common_years = sorted(set(years1.keys()) & set(years2.keys()))

    comparison = []
    for year in common_years:
        row1 = years1[year]
        row2 = years2[year]
        comparison.append({
            "ano": year,
            "escola1": {
                "nota_media": float(row1["media_geral"]) if row1.get("media_geral") else None,
                "ranking": row1.get("ranking_nacional"),
            },
            "escola2": {
                "nota_media": float(row2["media_geral"]) if row2.get("media_geral") else None,
                "ranking": row2.get("ranking_nacional"),
            }
        })

    return {
        "escola1": {
            "codigo_inep": inep1,
            "nome_escola": r1.data[-1].get("nome_escola"),
            "uf": r1.data[-1].get("uf"),
        },
        "escola2": {
            "codigo_inep": inep2,
            "nome_escola": r2.data[-1].get("nome_escola"),
            "uf": r2.data[-1].get("uf"),
        },
        "common_years": common_years,
        "comparison": comparison
    }


@router.get("/skills/worst")
async def get_worst_skills(
    area: Optional[str] = Query(None, pattern="^(CN|CH|LC|MT)$"),
    limit: int = Query(10, ge=1, le=30),
    _: Optional[UserProfile] = Depends(get_optional_user),
):
    """
    Get the worst performing skills (most missed by students) per area.
    Returns the 10 most difficult skills for each area or a specific area.
    """
    df = get_skills_df()
    if df is None:
        raise HTTPException(status_code=500, detail="Skills data not available")

    df = comparable_national(df)
    if df.empty:
        raise HTTPException(status_code=503, detail="Sem referência nacional comparável")
    result = {}
    for a in ([area] if area else ["CN", "CH", "LC", "MT"]):
        chosen = df[df["area"] == a].sort_values("performance").head(limit)
        result[a] = [national_item(row) for row in chosen.to_dict("records")]

    return {
        "ano": get_skills_year(),
        "skills_by_area": result
    }


@router.get("/skills/all")
async def get_all_skills(
    area: Optional[str] = Query(None, pattern="^(CN|CH|LC|MT)$"),
    _: Optional[UserProfile] = Depends(get_optional_user),
):
    """
    Get all skills performance data, optionally filtered by area.
    """
    df = get_skills_df()
    if df is None:
        raise HTTPException(status_code=500, detail="Skills data not available")

    if area:
        df = df[df["area"] == area]

    result = []
    for row in df.to_dict("records"):
        item = national_item(row)
        if item is not None:
            result.append({"area": row["area"], **item})

    return {
        "ano": get_skills_year(),
        "total": len(result),
        "skills": result
    }


@router.get("/{codigo_inep}/skills")
async def get_school_skills(
    codigo_inep: str,
    limit: int = Query(10, ge=1, le=30),
    ano: Optional[int] = Query(None, description="Year of data (defaults to latest)"),
    _: UserProfile = Depends(get_authorized_school_user),
):
    """
    Get skill performance for a specific school.
    Returns the worst performing skills compared to national average.

    - **ano**: Year of data. If not specified, returns the latest available cycle.
    """
    # Fetch school-specific skills from Supabase (local database)
    school_skills = await run_in_threadpool(fetch_school_skills_from_supabase, codigo_inep, ano=ano)

    if not school_skills:
        raise HTTPException(status_code=404, detail=f"Skills data not available for school {codigo_inep}")

    actual_ano = school_skills[0]["ano"]
    national_df = get_skills_df(actual_ano)
    if national_df is None:
        raise HTTPException(status_code=503, detail=f"Referência nacional indisponível para {actual_ano}")

    report = school_report(school_skills, national_df, limit)
    if not report["total_skills"]:
        raise HTTPException(status_code=404, detail="Habilidades sem evidência publicável")
    years = await run_in_threadpool(get_available_years, codigo_inep)
    available_years = sorted({actual_ano, *years}, reverse=True)

    return {
        "codigo_inep": codigo_inep,
        "ano": actual_ano,
        "available_years": available_years,
        **report,
    }
