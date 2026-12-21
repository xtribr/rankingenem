#!/usr/bin/env bash
# Laboratório PG17. Sem URL de banco, bind mount, acesso à rede ou modo de produção.
set -euo pipefail
cd "$(dirname "$0")/../.."
lab=scripts/skills
candidate=../../microdados-2025/reports/candidata_habilidades_2025
tmp=$(mktemp -d)
cid=''
cleanup() {
    if [[ -n "$cid" ]]; then docker rm -fv "$cid" >/dev/null || true; fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
trap 'exit 1' INT TERM
python -m scripts.skills.prepare_lab "$tmp"
cid=$(docker run --rm -d --network none --cpus 2 --memory 3g --memory-swap 3g \
    --shm-size 256m -e POSTGRES_HOST_AUTH_METHOD=trust postgres:17-alpine \
    -c cluster_name=skills_lab -c shared_buffers=256MB)
inside() { docker exec -i "$cid" "$@"; }
for i in {1..45}; do
    if inside pg_isready -h localhost -U postgres -q; then break; fi
    sleep 1
done
sql() { inside psql -X -q -U postgres -v ON_ERROR_STOP=1 -d "$db" "$@"; }
verify() {
    local got
    got=$(sql -Atc "$1")
    if [[ "$got" != "$2" ]]; then echo "Esperado $2, obtido $got" >&2; exit 1; fi
}
# Hash em fluxo ordenado por id, sem materializar um segundo CSV no host.
hash_rows() {
    sql -c "COPY (SELECT $1 FROM school_skills WHERE $2 ORDER BY id) TO STDOUT WITH CSV" \
        | sha256sum | cut -d' ' -f1
}
history() { hash_rows 'id,codigo_inep,nome_escola,area,skill_num,performance,descricao,ano,created_at' 'ano=2024'; }
check_history() {
    [[ $(history) == "$original" ]] || { echo 'Histórico alterado' >&2; exit 1; }
    verify "SELECT count(*) FROM school_skills WHERE ano=2024 AND n_participantes IS NULL" 305227
    verify "SELECT relrowsecurity FROM pg_class WHERE oid='school_skills'::regclass" t
    echo "$db: histórico conferido"
}
dump() {
    time inside pg_dump -U postgres -Fc -f "/tmp/$1.dump" "$db"
    inside wc -c "/tmp/$1.dump"
}
restore() {
    inside createdb -U postgres "$db"
    time inside pg_restore -U postgres -e -1 -d "$db" "/tmp/$1.dump"
}
for file in "$tmp"/*.csv "$lab/staging.sql" "$lab/promote.sql"; do docker cp "$file" "$cid:/tmp/"; done
docker cp "$candidate/school_skills_2025.csv" "$cid:/tmp/candidate.csv"
inside sha256sum /tmp/candidate.csv | grep '^7068b5ad390374d33850d7fa88449b7ca09b6d13b0bcc7f7b8d7a10e0fde1a2d '
db=ensaio
inside createdb -U postgres "$db"
sql -c 'SELECT version(),current_setting($$fsync$$),current_setting($$shared_buffers$$)'
bash "$lab/baseline.sh" | sql
sql < "$lab/fixture.sql"
verify 'SELECT count(*) FROM school_skills' 305227
original=$(history)
echo "Histórico sintético: $original"
sql < "$lab/preflight.sql" > "$tmp/preflight.log"
dump antes
migrate() { sql < scripts/migrations/013_school_skills_evidence.sql; }
migrate
sql -c "SELECT pg_total_relation_size('school_skills') AS antes_bytes"
# Amostrar memória anônima + compartilhada em separado do cache de arquivos.
inside sh -c 'while [ ! -f /tmp/stop-monitor ]; do awk '\''$1=="anon" || $1=="shmem" {n+=$2} END {print n}'\'' /sys/fs/cgroup/memory.stat; sleep 0.5; done' > "$tmp/mem" &
monitor=$!
time sql < "$lab/rehearse.sql"
inside touch /tmp/stop-monitor
wait "$monitor"
awk 'BEGIN{m=0} $1>m {m=$1} END{print "Pico anon+shmem amostrado:",m}' "$tmp/mem"
echo 'Pico cgroup até o commit (com cache):'; inside cat /sys/fs/cgroup/memory.peak
check_history
verify 'SELECT count(*) FROM school_skills' 3017460
sql < "$lab/benchmark.sql"
sql -At < "$lab/sample.sql" | python -m scripts.skills.check_lab_api
full=$(hash_rows '*' true)
echo "Base completa: $full"
dump depois
sql < "$lab/year_index_lab.sql"
# Restauração do backup pré-migração em outro banco e falha depois de todas as inserções.
db=falha
restore antes
[[ $(history) == "$original" ]]
verify "SELECT count(*) FROM information_schema.columns WHERE table_name='school_skills'" 9
verify 'SELECT last_value FROM school_skills_id_seq' 305227
migrate
if sql < "$lab/rehearse.sql" 2> "$tmp/error"; then echo 'Falha não disparada' >&2; exit 1; fi
grep -F 'ERROR:  FALHA_INJETADA_ANTES_DO_COMMIT' "$tmp/error" || { cat "$tmp/error" >&2; exit 1; }
check_history
verify 'SELECT count(*) FROM school_skills' 305227
verify 'SELECT last_value FROM school_skills_id_seq' 3017460
echo 'Rollback automático confirmado; a sequência não retrocedeu.'
# Desfazer a carga já confirmada apenas no laboratório de destino inicialmente vazio em 2025.
db=ensaio
time sql -c "BEGIN; DELETE FROM public.school_skills WHERE ano=2025; COMMIT;"
check_history
verify 'SELECT count(*) FROM school_skills' 305227
sql -c "SELECT pg_total_relation_size('school_skills') AS apos_delete_bytes"
db=recuperada
restore depois
check_history
verify 'SELECT last_value FROM school_skills_id_seq' 3017460
[[ $(hash_rows '*' true) == "$full" ]]
echo 'Backup posterior restaurado e conferido: todas as colunas, linhas, IDs e sequência.'
