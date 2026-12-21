#!/usr/bin/env bash
# Banco efêmero, isolado e sem portas. Não lê a configuração de produção.
set -eu -o pipefail
cd "$(dirname "$0")/../.."
version=${1:-15}
[[ "$version" =~ ^(15|16|17|18)$ ]] || exit 2
cid=$(docker run -d --rm --network none -e POSTGRES_HOST_AUTH_METHOD=trust \
    -e PGDATA=/tmp/pg-skills --tmpfs /tmp "postgres:$version-alpine")
trap 'docker rm -f "$cid" >/dev/null 2>&1 || true' EXIT
for i in {1..45}; do
    if docker exec "$cid" pg_isready -h localhost -U postgres -q; then break; fi
    sleep 1
done
run_sql() { docker exec -i "$cid" psql -U postgres -X -v ON_ERROR_STOP=1 -q; }
# Extrair a tabela e objetos originais sem instalar o restante do Supabase.
{
    bash scripts/skills/baseline.sh
    echo "INSERT INTO public.school_skills(codigo_inep,nome_escola,area,skill_num,performance,ano)
          VALUES ('10000001','Histórico','CN',1,42.12,2024);"
} | run_sql
run_sql < scripts/skills/preflight.sql >/dev/null
run_sql < scripts/migrations/013_school_skills_evidence.sql
docker exec -i "$cid" sh -c 'cat > /tmp/staging.sql' < scripts/skills/staging.sql
run_sql < tests/sql/test_skills_evidence.sql
echo "PostgreSQL $version: verificações concluídas"
