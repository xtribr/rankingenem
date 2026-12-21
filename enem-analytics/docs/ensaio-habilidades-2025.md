# Etapa 1.9.6 — Ensaio local da carga de habilidades de 2025

21/12/2026. Teste de volume, não um importador de produção. Ver também a
[política de evidências](governanca-habilidades-2025.md). Não usar os SQLs de
laboratório no Supabase. O teste não usa chaves, URLs de banco nem serviços da aplicação.

## Reprodução

Na raiz de `enem-analytics/backend`, com Python 3.12, as dependências de testes
do backend, DuckDB, Docker Linux com cgroup v2 e a imagem `postgres:17-alpine`:

```bash
python -m pytest tests -q
scripts/skills/test_local.sh 17
scripts/skills/rehearse.sh
```

O último comando requer espaço local para múltiplas cópias da tabela, índices,
WAL, temporários e dumps. Reservar, por prudência, pelo menos 10 GiB livres para
o ensaio. O script cria um único contêiner sem rede ou portas, sem volumes do
host, com armazenamento PostgreSQL em disco, 2 CPUs, 3 GiB de limite, sem swap,
`shared_buffers=256MB`, `work_mem=64MB` na carga e `fsync` ligado. Os bancos,
volumes anônimos e dumps são descartados ao sair. O código falha com status não
zero em caso de divergência; registrar stdout e stderr para conservar as medidas.

### Fontes e alcance

- `prepare_lab.py` reaproveita `check_candidate.py` para comparar SHA-256 do ranking
  e dos dois CSVs com `microdados-2025/reports/candidata_habilidades_2025/validacao.json`
  e repetir a classificação. Não usa o CSV escolar antigo da imagem da aplicação.
- `baseline.sh` extrai tabela, sequência, chaves, índices, RLS e política de leitura
  do esquema versionado, sem as funções de autenticação do Supabase. `fixture.sql`
  projeta apenas código, ano, nome e participantes do ranking em `enem_results`.
  As 23.167 escolas do ranking de 2025 são usadas sem filtro de código.
- **2024 é sintético.** O CSV histórico de desempenho agregado por escola não é
  um dump de habilidades. A simulação distribui 305.227 indicadores fictícios em
  códigos e nomes válidos do ranking de 2024. Duas linhas de teste com códigos `1`
  e `2` e sem participantes impediram a primeira preparação e ficaram fora somente
  dessa seleção histórica. Nenhum arquivo de origem foi alterado.
- `rehearse.sql` importa a candidata com `COPY ... HEADER MATCH` sobre a tabela
  temporária da etapa 1.9.5, confere totais e chaves, confronta participantes e
  referências e só promove valores com pelo menos dez participantes. Nomes vêm do
  ranking da mesma edição; descrições, da referência nacional candidata. O script
  rejeita destino com 2025 já presente. Contagens, unicidade e comparação campo a
  campo entre os publicáveis e o destino são verificadas **antes** do commit.
- `sample.sql` e `check_lab_api.py` submetem ao FastAPI linhas retornadas pelo banco
  local para as primeiras 48 escolas comuns às edições, não uma amostra estatística.
  O cliente PostgREST recebe respostas via transporte HTTP simulado. O teste troca a
  dependência de autorização e injeta a referência candidata sem substituir os
  arquivos ativos. Verifica 2024, 2025, ano implícito, ausência, todos os indicadores
  e a separação entre descritivos e comparáveis. Não testa login, RLS por perfil,
  disponibilidade da RPC nem latência de rede.

## Execução em PostgreSQL 17.12

A candidata `school_skills_2025.csv` (SHA-256 `7068b5ad390374d33850d7fa88449b7ca09b6d13b0bcc7f7b8d7a10e0fde1a2d`)
produziu o mesmo resultado da etapa anterior: 2.721.455 linhas de 22.874 escolas,
9.222 abaixo do corte e **2.712.233 inseridas** (1.302.522 comparáveis, 1.409.711
descritivas). Mínimo observado no destino: dez participantes. Incluindo 2024, o
banco de ensaio chegou a 3.017.460 linhas. Não foram observadas diferenças na
conferência integral de chaves, nomes, descrições, percentuais ou evidências.

| Fase ou recurso | Medida |
|---|---:|
| COPY da candidata para a tabela temporária com restrições | 21,24 s |
| Validação de totais, referências e ranking | 3,63 s |
| INSERT com índices, checagens e sequência ativos | 53,61 s |
| Conferência de todas as linhas promovidas | 20,13 s |
| **Do início do COPY ao commit, incluindo demais comandos intermediários** | **99,14 s** |
| Tabela e índices antes | 57,97 MiB |
| Dados após a carga / índices após a carga | 532,62 / 267,19 MiB |
| Total após a carga / aumento líquido | 799,81 / 741,84 MiB |
| Área temporária com índice | 395,95 MiB |
| WAL gerado, diferença dos LSNs do cluster de teste | 1,51 GiB |
| Pico de memória anônima + compartilhada (amostras a cada 0,5 s) | 305,98 MiB |
| Pico do contêiner desde sua criação até o commit, incluindo cache de arquivos | 2,54 GiB |

Os 99,14 s não incluem preparação Python, envio dos arquivos, estrutura inicial,
backup ou restauração. O WAL gerado não é necessariamente espaço retido; o pico de
disco também depende de retenção, checkpoints, arquivos de trabalho e backups. As
medidas de memória não incluem o processo Python do host e não são recomendações
de dimensionamento do Supabase. Não há concorrência de usuários simulada.

### Consultas e API

`benchmark.sql`: segunda passagem em 200 escolas escolhidas por ordenação estável
do hash do código. `EXPLAIN ANALYZE`, tempo do executor com cache aquecido, sem
planejamento, transporte nem serialização HTTP. Não equivale à latência da API.

| Consulta | Mediana | p95 | Máximo |
|---|---:|---:|---:|
| Escola + ano | 0,077 ms | 0,102 ms | 0,261 ms |
| Escola + ano + Matemática | 0,044 ms | 0,061 ms | 0,225 ms |
| Última edição, até 120 linhas | 0,169 ms | 0,236 ms | 0,443 ms |

Os planos individuais usaram a chave única composta nos dois primeiros casos e
`idx_school_skills_inep` com ordenação no último. **Sem justificativa para outro
índice de escola nesta amostra.** As 145 requisições locais à rota passaram.

A consulta global `SELECT DISTINCT ano ... ORDER BY ano DESC` percorreu toda a
tabela em paralelo (518,620 ms). `year_index_lab.sql` ensaiou, dentro de uma
transação desfeita, um índice de 19,96 MiB sobre `ano`. A mesma consulta continuou
com varredura sequencial (736,915 ms); as execuções não foram controladas para
isolar a diferença de tempo. Uma consulta recursiva que busca só a próxima edição
pelo índice retornou os dois anos em 0,402 ms. São medições exploratórias únicas,
não uma indicação para alterar a produção. **A definição da RPC real não está no
baseline.** Confirmar `get_school_skills_years` e seu plano; se a chamada estiver
no caminho crítico, considerar um catálogo de edições ou cache invalidado na
publicação. O fallback atual que lê uma amostra sem ordenação pode omitir anos.

### Falha, reversão e recuperação

1. `pg_dump -Fc` anterior à 013: 6,39 MiB em 1,29 s. `pg_restore` com transação
   única em outro banco: 2,56 s. Conferidos nove campos, 305.227 linhas históricas
   por SHA-256 do CSV ordenado por ID e sequência 305.227. Reaplicada a 013 no
   laboratório para repetir a carga em volume.
2. Na segunda carga, uma consulta adicional em outra sessão, antes do commit, leu
   305.227 registros de 2024 e zero de 2025 apesar de a sequência já ter atingido
   1.859.203. Após inserir e conferir os 2.712.233 registros, o script provocou
   `FALHA_INJETADA_ANTES_DO_COMMIT`. Com a transação abortada e a sessão encerrada,
   restaram apenas os registros históricos, com o mesmo hash. A sequência ficou em
   3.017.460; `nextval()` não é transacional. Não rebaixar a sequência para eliminar
   lacunas. Verificar a capacidade antes de cada tentativa.
3. No banco que já tinha confirmado a primeira carga, a reversão lógica removeu a
   edição em 3,10 s e preservou o hash histórico, com a 013 ainda instalada. Esse
   teste pressupõe 2025 vazio antes do ensaio e nenhum outro escritor. **Não usar
   exclusão por ano em produção** sem comprovar a origem de todas as linhas.
   O tamanho imediato ficou em 799,83 MiB: `DELETE` não devolveu o espaço ao disco.
4. `pg_dump -Fc` após a confirmação: 57,75 MiB em 15,50 s. Restauração em banco
   vazio em 34,07 s. Conferidos RLS habilitado, sequência 3.017.460 e SHA-256 de
   todas as colunas das 3.017.460 linhas, ordenadas por ID: idêntico antes e depois
   (`99505d17459fa64bfa00384f63cb2cf0ca0a5ddbef84dd125c9392c87b100c53`). Esse
   hash identifica a execução, não a fonte: `created_at` muda a cada novo ensaio.
   Os dumps incluem apenas os objetos do laboratório, não o Supabase inteiro.

O teste SQL da migração em PG17 passou e o pytest registrou 165 testes aprovados,
com dois avisos de dependências. Evidências locais (fora do Git):
`microdados-2025/reports/ensaio_habilidades_2025/` — `volume.log`, `ano.log`,
`pytest.log`. O erro injetado no log é deliberado. O contêiner foi removido.

## Critérios antes da etapa 1.9.7

- Confirmar a política pedagógica das quatro habilidades pendentes e a versão dos
  arquivos nacionais. Não publicar dados escolares contra a referência antiga.
- Executar `preflight.sql` no destino **somente para leitura**, conferir privilégios,
  RLS, sequência, índices, histórico e ausência de carga anterior; cotejar o ranking
  real e verificar RPC, plano, espaço, WAL, limites de tempo e conexão de sessão.
- Validar backup real e restauração em destino separado, janela de escrita, chaves
  do lote e procedimento de reversão. A reversão de dados após o commit é distinta
  da reversão da migração e da recuperação de um backup.
- Preparar o importador autorizado para o destino, sem os dados sintéticos e sem
  depender de caminhos de arquivo no servidor. Coordenar API, referência nacional,
  manifesto e carga. Não houve migração, publicação nem alteração remota nesta etapa.
