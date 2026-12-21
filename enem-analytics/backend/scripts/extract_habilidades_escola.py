#!/usr/bin/env python3
"""Aggregate per-skill (habilidade) accuracy per school from INEP microdata.

The 2024 pipeline scraped this from a (now deprecated) PowerBI report. From 2025
on, INEP ships everything we need in the raw microdata, so we derive it directly:

    accuracy(school, area, habilidade) = correct_answers / answered_items * 100

mapped through ITENS_PROVA (CO_PROVA + position -> CO_HABILIDADE).

Key facts verified against the 2025 microdata (see skill `microdados`):
  * The 2025 INEP release splits the old monolithic CSV into RESULTADOS + PARTICIPANTES.
    Everything we need (responses, answer keys, school code) lives in RESULTADOS.
  * The answer KEY used for correctness is TX_GABARITO_* from RESULTADOS itself
    (it already carries 'X' on annulled items). ITENS_PROVA is used ONLY to map
    each position to its CO_HABILIDADE.
  * LC answer key (TX_GABARITO_LC) is 50 chars: [0:5] Espanhol, [5:10] Ingles,
    [10:50] 40 common items. TX_RESPOSTAS_LC is 45 chars: 5 language + 40 common.
  * Annulled items (gabarito char in 'X*.') are dropped from the denominator.

Output: data/school_skills_{year}.csv with columns
    codigo_inep, ano, area, skill_num, performance, n_avaliacoes

`performance` is 0-100 (matching the school_skills table scale).

Usage:
    python scripts/extract_habilidades_escola.py \
        --resultados ../../microdados-2025/microdados_enem_2025/DADOS/RESULTADOS_2025.csv \
        --itens      ../../microdados-2025/microdados_enem_2025/DADOS/ITENS_PROVA_2025.csv \
        --year 2025 \
        --min-participantes 10 \
        --output data/school_skills_2025.csv \
        --national-output data/habilidades_2025.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

AREAS = ("CN", "CH", "LC", "MT")
ANNULLED = set("X*.")


# --------------------------------------------------------------------------- #
# Pure logic (unit-tested in tests/test_habilidades_escola.py)
# --------------------------------------------------------------------------- #
def build_item_maps(
    itens_rows: Iterable[dict],
) -> Tuple[Dict[str, List[int]], Dict[Tuple[str, str], List[int]]]:
    """Build position -> CO_HABILIDADE maps keyed by CO_PROVA.

    Returns (nonlc_map, lc_map):
      nonlc_map[prova]          -> list of habilidades ordered by CO_POSICAO 1..45
      lc_map[(prova, lingua)]   -> 5 language habilidades (pos 1..5) + 40 common (pos 6..45)
                                   matching the 45-char TX_RESPOSTAS_LC layout.
    """
    by_prova: Dict[str, List[dict]] = defaultdict(list)
    for row in itens_rows:
        by_prova[row["CO_PROVA"]].append(row)

    nonlc: Dict[str, List[int]] = {}
    lc: Dict[Tuple[str, str], List[int]] = {}

    def pos(x: dict) -> int:
        return int(x["CO_POSICAO"])

    def hab(x: dict) -> int:
        return int(x["CO_HABILIDADE"])

    for prova, items in by_prova.items():
        area = items[0]["SG_AREA"]
        if area != "LC":
            nonlc[prova] = [hab(x) for x in sorted(items, key=pos)]
        else:
            common = sorted((x for x in items if x["TP_LINGUA"] == ""), key=pos)
            for lingua in ("0", "1"):
                lang = sorted((x for x in items if x["TP_LINGUA"] == lingua), key=pos)
                lc[(prova, lingua)] = [hab(x) for x in lang] + [hab(x) for x in common]
    return nonlc, lc


def derive_lc_gabarito(gab50: str, lingua: str) -> str:
    """Collapse the 50-char LC answer key to the 45-char layout of the responses."""
    language = gab50[0:5] if lingua == "0" else gab50[5:10]
    return language + gab50[10:50]


def score_area(resp: str, gab: str, hab_list: List[int]) -> Dict[int, Tuple[int, int]]:
    """Return {habilidade: (correct, answered)} for one student/area.

    Annulled items (gabarito char in 'X*.') are skipped. Iterates over the common
    length of the three sequences, so callers must pass aligned 45-char inputs.
    """
    out: Dict[int, List[int]] = {}
    for r, g, h in zip(resp, gab, hab_list):
        if g in ANNULLED:
            continue
        slot = out.setdefault(h, [0, 0])
        slot[1] += 1
        if r == g:
            slot[0] += 1
    return {h: (c, n) for h, (c, n) in out.items()}


# --------------------------------------------------------------------------- #
# Streaming aggregation over RESULTADOS
# --------------------------------------------------------------------------- #
class Aggregator:
    """Accumulates correct/answered per (school, area, habilidade) and nationally."""

    def __init__(self) -> None:
        # acc[(escola, area)][hab] = [correct, answered]
        self.acc: Dict[Tuple[str, str], Dict[int, List[int]]] = defaultdict(
            lambda: defaultdict(lambda: [0, 0])
        )
        # national[(area, hab)] = [correct, answered]  (all present students)
        self.national: Dict[Tuple[str, int], List[int]] = defaultdict(lambda: [0, 0])
        # present count = students present in all 4 areas (ranking population)
        self.present_4: Dict[str, int] = defaultdict(int)

    def add(self, escola: str, area: str, scored: Dict[int, Tuple[int, int]]) -> None:
        target = self.acc[(escola, area)] if escola else None
        for hab, (c, n) in scored.items():
            if target is not None:
                slot = target[hab]
                slot[0] += c
                slot[1] += n
            nat = self.national[(area, hab)]
            nat[0] += c
            nat[1] += n


def _col_index(header: List[str]) -> Dict[str, int]:
    return {name: i for i, name in enumerate(header)}


def process_resultados(path: Path, nonlc, lc, agg: Aggregator, limit: int = 0) -> int:
    """Single streaming pass over RESULTADOS. Returns rows read."""
    with open(path, encoding="latin-1", newline="") as f:
        reader = csv.reader(f, delimiter=";")
        header = next(reader)
        ix = _col_index(header)

        c_esc = ix["CO_ESCOLA"]
        c_ling = ix["TP_LINGUA"]
        pres = {a: ix[f"TP_PRESENCA_{a}"] for a in AREAS}
        prova = {a: ix[f"CO_PROVA_{a}"] for a in AREAS}
        resp = {a: ix[f"TX_RESPOSTAS_{a}"] for a in AREAS}
        gab = {a: ix[f"TX_GABARITO_{a}"] for a in AREAS}

        n = 0
        for row in reader:
            n += 1
            if limit and n > limit:
                n -= 1
                break
            if n % 500_000 == 0:
                print(f"  ... {n:,} rows", file=sys.stderr)

            escola = row[c_esc].strip()
            if all(row[pres[a]] == "1" for a in AREAS) and escola:
                agg.present_4[escola] += 1

            for area in AREAS:
                if row[pres[area]] != "1":
                    continue
                pv = row[prova[area]]
                rsp = row[resp[area]]
                gb = row[gab[area]]
                if not pv or not rsp or not gb:
                    continue
                if area == "LC":
                    if len(gb) != 50 or len(rsp) != 45:
                        continue
                    hab_list = lc.get((pv, row[c_ling]))
                    if hab_list is None:
                        continue
                    gb = derive_lc_gabarito(gb, row[c_ling])
                else:
                    hab_list = nonlc.get(pv)
                    if hab_list is None or len(rsp) != len(gb):
                        continue
                agg.add(escola, area, score_area(rsp, gb, hab_list))
    return n


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #
def write_school_csv(
    agg: Aggregator, year: int, min_part: int, out: Path
) -> Tuple[int, int]:
    eligible = {e for e, c in agg.present_4.items() if c >= min_part}
    out.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["codigo_inep", "ano", "area", "skill_num", "performance", "n_avaliacoes"])
        for (escola, area), habs in sorted(agg.acc.items()):
            if escola not in eligible:
                continue
            for hab in sorted(habs):
                c, total = habs[hab]
                if total <= 0:
                    continue
                w.writerow([escola, year, area, hab, round(100 * c / total, 2), total])
                written += 1
    return written, len(eligible)


def write_national_csv(agg: Aggregator, year: int, descriptions, out: Path) -> int:
    out.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["area", "skill_num", "performance", "ano", "descricao"])
        for (area, hab) in sorted(agg.national):
            c, total = agg.national[(area, hab)]
            if total <= 0:
                continue
            desc = descriptions.get(area, {}).get(hab, f"Habilidade {hab}")
            w.writerow([area, hab, round(c / total, 6), year, desc])  # 0-1 scale (matches 2024)
            written += 1
    return written


def load_descriptions() -> dict:
    """Reuse the canonical skill descriptions from the legacy extractor."""
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here))
    try:
        from extract_all_school_skills import SKILL_DESCRIPTIONS  # type: ignore
        return SKILL_DESCRIPTIONS
    except Exception:  # pragma: no cover - descriptions are best-effort
        return {}


def main(argv: List[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--resultados", type=Path, required=True)
    p.add_argument("--itens", type=Path, required=True)
    p.add_argument("--year", type=int, required=True)
    p.add_argument("--min-participantes", type=int, default=10)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--national-output", type=Path, required=True)
    p.add_argument("--limit-rows", type=int, default=0, help="debug: stop after N rows")
    args = p.parse_args(argv)

    for path in (args.resultados, args.itens):
        if not path.exists():
            print(f"input not found: {path}", file=sys.stderr)
            return 1

    print(f"Loading item map from {args.itens} ...", file=sys.stderr)
    with open(args.itens, encoding="latin-1", newline="") as f:
        nonlc, lc = build_item_maps(csv.DictReader(f, delimiter=";"))
    print(f"  provas (non-LC): {len(nonlc)} | LC (prova,lingua): {len(lc)}", file=sys.stderr)

    agg = Aggregator()
    print(f"Streaming {args.resultados} ...", file=sys.stderr)
    rows = process_resultados(args.resultados, nonlc, lc, agg, limit=args.limit_rows)
    print(f"  read {rows:,} students", file=sys.stderr)

    written, n_schools = write_school_csv(agg, args.year, args.min_participantes, args.output)
    print(f"Wrote {written:,} rows for {n_schools:,} schools -> {args.output}")

    nat = write_national_csv(agg, args.year, load_descriptions(), args.national_output)
    print(f"Wrote {nat} national rows -> {args.national_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
