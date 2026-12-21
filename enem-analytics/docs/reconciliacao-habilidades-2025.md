# Etapa 1.8 — Reconciliação das habilidades de 2025

21/12/2026 · Complemento à [auditoria das fontes](auditoria-fontes-2025.md).
**Não importar o CSV escolar atual.** As 496 diferenças de códigos estão explicadas,
mas os participantes das duas métricas não coincidem. Não houve escrita na produção.

## O que foi comparado

- `RESULTADOS_2025.csv` e `ITENS_PROVA_2025.csv` da distribuição local do INEP.
- `enem_2018_2025_completo.csv` (recorte 2025) e `school_skills_2025.csv`.
- Supabase, por GET a partir do contêiner da API: códigos e quantidades em
  `enem_results`, contrato OpenAPI e contagens em `school_skills`.

Os 23.167 códigos e as respectivas quantidades de participantes do ranking
coincidem nos microdados, no consolidado (`qt_matriculas`) e na produção
(`num_participantes`): **1.174.234 participantes**. Não é uma validação das notas.
Para repetir a comparação, ler as páginas de 2025 ordenadas por `codigo_inep`,
confirmar a unicidade e calcular SHA-256 das linhas em UTF-8 ordenadas pelo código,
separadas por LF, sem LF final. Na consulta remota só foram retornados os resumos:

| Conteúdo de cada linha | SHA-256 local e remoto |
|---|---|
| `codigo_inep` | `14a2aef01604f7e6910e27caed7bc10f480d23a9b98fbfa11c1e8ca5f1275f34` |
| `codigo_inep:num_participantes` (inteiro) | `fe83ccfcde2a2e7f623268ff016f2fa8f6be73b906da2fdff1207e0501cdcf9e` |

## Por que os conjuntos diferem

| Presença | Escolas | Evidência |
|---|---:|---|
| Ambos | 23.070 | Ter pelo menos uma linha não garante representatividade. |
| Só habilidades | 399 | 4.352 presentes nas quatro áreas; 1.043 não passaram na regra da redação. Nenhuma perda por nota ausente. Sobram 3.309 elegíveis, de 1 a 9 por escola. São 47.472 linhas fora do ranking. |
| Só ranking | 97 | 3.849 elegíveis. Nenhuma área aproveitável pelo extrator nessas escolas. Belém (63), Ananindeua (30), Marituba (4). |
| Nenhum, com pelo menos dez presentes nas quatro provas | 4 | Abaixo do corte de elegíveis e sem avaliações mapeadas. Não fazem parte das 496 divergências. |

`update_enem_year.py` exige as quatro presenças, cinco notas numéricas,
`TP_STATUS_REDACAO=1`, redação positiva e pelo menos dez elegíveis por escola.
O extrator local usa as quatro presenças apenas no **corte da escola**. Para
calcular o indicador, ele aproveita cada área com presença, respostas, gabarito
e mapa disponíveis, inclusive de quem não integra o ranking.

A auditoria reproduziu, por escola, a soma de `n_avaliacoes` nas 2.791.936 linhas.
Nas escolas do ranking, **19.775.669 de 225.068.856 avaliações (8,79%)** vêm de
fora da população do ranking, em **19.124 escolas**. São oportunidades de resposta
a itens, não pessoas. Essa verificação não reproduz acertos ou percentuais por
habilidade. Excluir as 399 escolas não corrige os denominadores das demais.

## Aplicação especial e cobertura real

O `Leia_Me_Enem_2025.pdf` registra a aplicação de 30/11 e 07/12 nos três municípios
em razão da COP30. O dicionário do INEP identifica como BAM os **24 códigos**
observados em `RESULTADOS` e ausentes no `ITENS_PROVA` local:

| Área | Códigos sem mapa de habilidades |
|---|---|
| CH | 1583–1587, 1631 |
| LC | 1595–1599, 1632 |
| MT | 1607–1611, 1633 |
| CN | 1619–1623, 1634 |

Entre os elegíveis do ranking, 14.429 não têm mapa em nenhuma área e um tem
mapa parcial. Os outros 1.159.804 têm as quatro áreas mapeadas. Não extrapolar
a disponibilidade dos PDFs de provas e gabaritos para `CO_HABILIDADE`.

| Participantes elegíveis com as quatro áreas mapeadas | Escolas |
|---|---:|
| Todos | 22.874 |
| Pelo menos dez, mas não todos | 85 |
| De um a nove | 101 |
| Nenhum | 107 |

As 293 escolas sem cobertura integral incluem as 97 ausentes e **196 presentes**
no CSV. Das 107 sem nenhum participante completo, dez ainda têm linhas no CSV.
Cobertura integral de cadernos não significa que todas as 120 habilidades foram
avaliadas, nem que o CSV já usa os participantes corretos.

## Condições para a etapa 1.9

1. Procurar versão atualizada do mapa oficial BAM. Não transferir posições de
   cadernos de outras aplicações, estimar habilidades ou preencher lacunas com zero.
2. Para comparar com o ranking, recalcular **escolas e referência nacional** com
   a mesma regra de participantes e documentar o universo nacional. Sem mapa novo,
   recomendar inicialmente só as 22.874 escolas com cobertura integral, sinalizando
   a indisponibilidade das demais. É uma proposta, não uma carga aprovada.
3. O OpenAPI de `school_skills` exige `id`, `nome_escola`, `codigo_inep`, `ano`,
   `area`, `skill_num`, `performance`; `descricao` é opcional. O CSV não tem nome
   nem ID e o destino não tem `n_avaliacoes`. Obter o nome pelo código no ranking,
   verificar geração do ID, restrições e unicidade no PostgreSQL; preservar
   denominadores na preparação, sem enviar campos desconhecidos. Conferir escala
   0–100 da escola e 0–1 da referência nacional. Não houve teste de escrita.
4. Preparar uma carga de ensaio em ambiente separado, conferir chaves, acertos,
   denominadores e resultados por amostra. Antes da publicação, testar substituição
   transacional limitada a 2025, com cópia do recorte anterior e reversão ensaiada.
   Conferir a identidade das linhas de 2024 antes e depois. Na leitura atual:
   **305.227 em 2024 e zero em 2025**. Não aplicar automaticamente este relatório.

## Reprodução local

No backend, com dependências de desenvolvimento e DuckDB (testado em 2.0.1):

```bash
python -m scripts.audit_skills_2025
python -m pytest tests/test_audit_skills_2025.py -q
```

A rotina é offline, sem credenciais, e não repete a consulta remota. Lê os dois
CSVs brutos de `microdados-2025/microdados_enem_2025/DADOS/` e os dois agregados
em `backend/data/`. Grava `audit_skills_2025.json` e `audit_skills_2025.csv` em
`microdados-2025/reports/` (ignorado pelo Git). O CSV de exceções lista apenas
código e classificações: 399 + 4 fora do ranking e 293 do ranking. O script
interrompe se os conjuntos ou os totais por escola não forem reproduzidos.
