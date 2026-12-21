#!/usr/bin/env bash
# Preparar o build com os três NEXT_PUBLIC_* descritos no README. Nunca usar o build de produção.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
: "${LAB_API_IMAGE:?Defina o nome da imagem local com as dependências Python do backend}"
: "${LAB_DATA:?Informe o diretório da candidata privada}"
data=$(realpath "$LAB_DATA")
work=$(mktemp -d)
result=$(mktemp -d)
trap 'if [[ -n ${cid:-} ]]; then docker rm -f "$cid" >/dev/null; fi; rm -rf "$work"' EXIT
mkdir "$work/shots"
version=$(node -p 'require("@playwright/test/package.json").version')
engine=$(realpath "node_modules/.pnpm/playwright-core@$version/node_modules")
[[ -d $engine/playwright-core && -f .next/standalone/server.js ]]
cid=$(docker create --pull=never -i --network none -w /lab -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python "$LAB_API_IMAGE" -u -)
(
 cd ../backend
 tar -cf - data/{skill_evidence,national_skills,year_resolver,supabase_store}.py api/{skill_store,observed_skills,skill_report}.py \
    ml/{diagnosis_engine,content_bridge}.py data/conteudos_tri_gliner.csv data/enem_2018_2025_completo.csv data/censo_escolas_2024.csv
) | docker cp - "$cid:/lab/"
docker cp "$data/habilidades_2025.csv" "$cid:/lab/data/"
docker cp "$data/school_skills_2025.csv" "$cid:/lab/"
docker start -ai "$cid" < tests/visual/candidate.py >"$work/data.json"
docker rm "$cid" >/dev/null
cid=$(docker create --pull=never --shm-size=768m --network none -w /lab "mcr.microsoft.com/playwright:v$version-noble" bash -c 'HOSTNAME=127.0.0.1 PORT=13900 node server.js & sleep 2; node lab.cjs')
tar -cf - -C .next/standalone . -C "$PWD" .next/static public -C "$engine" playwright-core -C "$PWD/tests/visual" lab.cjs -C "$work" data.json shots | docker cp - "$cid:/lab/"
status=0
docker start -ai "$cid" || status=$?
docker cp "$cid:/lab/shots/." "$result/"
printf 'Capturas privadas: %s\n' "$result"
exit "$status"
