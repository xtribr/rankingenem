# Etapa 1.9.5 — Governança e preparação do Supabase

21/12/2026 · Somente preparação. **Não aplicar 013 nem publicar arquivos isoladamente.**
Ver [reconciliação](reconciliacao-habilidades-2025.md) e [recálculo](recalculo-habilidades-2025.md).

## O que foi inspecionado

- Produção, GET pelo backend: `school_skills` tem 305.227 registros de 2024 e zero de
  2025. OpenAPI confirma PK `id` inteira, `codigo_inep varchar(8)`, `nome_escola
  varchar(255)`, `area varchar(2)`, `skill_num` e `ano` inteiros, `performance`
  numérica, `descricao` e `created_at`. As seis evidências ainda não existem.
- **Somente no esquema versionado** `backend/supabase/baseline_producao.sql`:
  `numeric(5,2)`, `school_skills_id_seq`, unicidade `(codigo_inep,area,skill_num,ano)`,
  índices por escola e área, RLS, SELECT público e alterações por administrador.
  A API REST não certifica esses objetos. Não houve conexão SQL de produção.
- Antes de prosseguir, executar `backend/scripts/skills/preflight.sql` no SQL Editor
  do projeto de destino e revisar todos os resultados. Conferir PK, default ou
  identidade, sequência à frente dos IDs utilizados e com capacidade, unicidade,
  tipos, índices, RLS, permissões efetivas (inclusive TRUNCATE), tamanho e contagens.
  Se `last_value` for nulo por falta de acesso, a sequência continua não verificada.
  Confirmar que a chave do candidato existe em `enem_results` para o mesmo ano,
  e obter `nome_escola` desse registro, não de outra edição. Não calcular IDs com
  `max(id)+1`. Divergência, falta de visibilidade ou escrita concorrente bloqueiam a carga.

## Política proposta para a candidata

`backend/data/skill_evidence.py` governa a API e a conferência local. **Não é uma
certificação de domínio.** O status `above`/`below` descreve só o sinal da diferença,
não significância estatística. Os limites de 95% acompanham a descrição, não validam
uma recomendação. A API retorna desempenho e limites em pontos percentuais de 0 a 100.

| Regra, na ordem de precedência | Destino |
|---|---|
| Anterior a 2025 | `legacy`; preservar comparações, sem fabricar contagens |
| Menos de dez participantes por célula | Não copiar à tabela pública; não devolver valores na API |
| Metadados inválidos ou ausentes em indicador escolar novo | Rejeitar carga e impedir uso na API |
| LC H8, MT H21, CN H25 ou MT H22, edição 2025 | `pending_review`, sem comparação |
| Um item distinto ou referência limitada | `single_item` ou `limited_reference`, só descritivo |
| Demais pares com escola e referência elegíveis | Comparação descritiva, não diagnóstico automático |

Mantém-se a candidata conservadora sem `IN_ITEM_ABAN=1` e sem os dois itens com
conflito de chave. Antes da publicação, revisar CN H25 e MT H22 pela sensibilidade
à escolha de questões; LC H8 pela língua e MT H21 pela baixa exposição. Não excluir
escolas do ranking. O universo de comparação é o das escolas integralmente cobertas.

A resposta `/{codigo_inep}/skills` separa `descriptive_only` de `by_area` e
`worst_overall` antes de limitar resultados. `total_skills` conta os publicáveis;
`comparable_skills` conta os comparáveis. Se nenhum for publicável, 404; sem
referência com evidências para a nova edição, 503. O agregado antigo de 2025 sem
denominadores aparece apenas como `unverified` no `/skills/all` administrativo;
`/skills/worst` não gera uma lista sem referências comparáveis. Os motores não
usam médias nacionais desqualificadas. A partir de 2025, o diagnóstico mantém a
análise de áreas, mas não transforma o z-score da área numa estimativa escolar por
habilidade (`skill_gaps=[]`). Ainda não há integração do diagnóstico com os
indicadores escolares observados. O frontend não foi alterado.

## Delimitação da migração

- `013_school_skills_evidence.sql`: transação de estrutura, sem INSERT/UPDATE de
  produção. Exige RLS, sequência/default e chave única. Seis colunas anuláveis
  para preservar o histórico. Para anos a partir de 2025 valida domínio, contagens,
  intervalos, taxa de acertos com tolerância de arredondamento e mínimo de dez.
  A tabela já é diretamente legível no esquema original; a API sozinha não basta.
  Flags redundantes são recalculados. A migração não muda políticas nem concede acessos.
- `scripts/skills/staging.sql`: preparar somente dentro de uma transação explícita
  em conexão PostgreSQL dedicada, com o mesmo usuário proprietário até o fim.
  Tabela temporária de sessão, RLS, `ON COMMIT DROP`; rollback também desfaz a
  criação. Não usar várias chamadas PostgREST para isso. Sem RPC de promoção.
  Em 1.9.6 verificar ordem do cabeçalho, unicidade, nomes, contagens e integridade
  antes de simular a promoção. Descartar linhas abaixo do corte na promoção.
  Não expor a preparação em `public`, não carregar CSV granular no Git.

## Reprodução e bloqueios

No diretório `enem-analytics/backend`:

```bash
python -m scripts.skills.check_candidate
python -m pytest tests -q
scripts/skills/test_local.sh 17  # Docker local, também testado em 15 e 18
```

A conferência local verifica hashes, junta as escolas ao ranking e classifica as
linhas com a própria regra da API, sem chamar Supabase. Na candidata de 21/12:
9.222 suprimidas, 1.409.711 só descritivas e 1.302.522 comparáveis. Total previsto
no destino: 2.712.233 linhas de 2025, sujeito a revisão. Das 120 referências, 113
são comparáveis, quatro aguardam revisão e três adicionais têm só um item.

Os testes SQL usam uma extração do DDL de `school_skills` do baseline e dados
sintéticos em contêiner descartável sem rede. Não simulam o Supabase inteiro,
perfis reais, volume completo, custo de índices ou restauração de backup.

**Etapa 1.9.6:** consultar o [ensaio local de carga e restauração](ensaio-habilidades-2025.md).
Antes de importar, aprovar a política, executar o preflight no destino, revisar o
diff com a `main` mais recente e gerar e validar um backup real.
Somente após aprovação coordenar a versão da API, referência nacional, manifesto e
carga. Não publicar o backend local contra o CSV nacional antigo de 2025.
