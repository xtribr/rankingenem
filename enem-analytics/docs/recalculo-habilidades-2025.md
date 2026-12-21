# Etapas 1.9.1–1.9.4 — Candidata de habilidades 2025

21/12/2026. **Somente para revisão local**. Não usar como carga nem como fonte de
produção. Complementa a [reconciliação](reconciliacao-habilidades-2025.md).

## Fontes e recorte

O [catálogo do INEP](https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/enem)
descreve um ajuste no Leia-me em 01/09/2026. A tabela de itens foi recuperada
por intervalo HTTP do [ZIP oficial](https://download.inep.gov.br/microdados/microdados_enem_2025.zip)
e comparada byte a byte à local (SHA-256 `16688912785563f418773a5c99e562f4b43a95cac79357622f05b3d47c7a35d0`).
Os 24 códigos BAM seguem ausentes. Para RESULTADOS o CRC-32 local coincide com
o índice do ZIP (1450265236); não houve segundo download integral desse arquivo.

A unidade é a resposta a um item, não a nota TRI. A população é a do ranking
de 2025: escola identificada, quatro presenças, cinco notas válidas e redação
positiva com status 1. Exigem-se dez elegíveis por escola e igualdade de contagens
por código com o ranking. Se faltar o mapa de qualquer caderno de um elegível,
a escola inteira fica fora **dos dois agregados**, sem imputação. Falhas de
formato ou gabaritos desconhecidos interrompem o processamento.

- Incluídas: 22.874 escolas e 1.154.711 participantes (98,34% dos elegíveis).
- Excluídas: 293 escolas e 19.523 elegíveis. Não retirar essas escolas do ranking.
- A referência agregada representa as escolas cobertas, **não todos os inscritos**
  nem todos os participantes do Brasil. O arquivo mantém o nome usado pela API
  apenas para ensaio de compatibilidade. A exclusão regional pode gerar viés.

## Correção e incerteza

Usam-se posição, área, código de prova e idioma. Em LC, os dois blocos de cinco
são selecionados por `TP_LINGUA`, seguidos dos 40 comuns. Branco e marcação
múltipla contam como erro. Só se pontuam chaves A–E. Além das anulações, a
candidata exclui todo `IN_ITEM_ABAN=1`, inclusive itens com alternativa publicada
mas excluídos da análise do INEP. É uma opção conservadora de cálculo, não uma
obrigação para percentuais descritivos. Foi isolado seu efeito abaixo.

`ITENS_PROVA` e `RESULTADOS` divergem em sete cadernos: CN 141774 (X/C, já
abandonado) e LC 158737 (B/D). Ambos ficam fora em todas as cores. `CO_ITEM`
é usado para contar itens distintos dentro da área nesta edição, não como chave
para juntar a resposta nem para equalizar provas. A contagem de itens distintos
na escola não implica que cada aluno tenha visto todos eles.

A taxa é a razão entre somas de acertos e de oportunidades (escola em 0–100;
referência em 0–1), sem fazer média de percentuais arredondados. Por célula,
`n_participantes` conta pessoas expostas, não respostas. Os limites conservadores
pontuais de 95% de Hoeffding têm semiamplitude em proporção
`sqrt(log(40) * sum(m_i²) / 2) / sum(m_i)`, onde `m_i` é o número de itens da
habilidade para a pessoa i. Pressupõem independência **entre pessoas** e pesos
fixos, não entre questões da mesma pessoa. Não corrigem correlação entre colegas,
seleção, diferenças entre cadernos ou multiplicidade. Não são incerteza de θ
nem atestado de domínio pedagógico. Para a coorte observada o percentual é exato
salvo arredondamento; os limites referem-se à expectativa sob essas hipóteses.

## Controle de qualidade

| Área | Indicadores escolares | Mudança absoluta média vs. CSV anterior | Percentil 95 absoluto |
|---|---:|---:|---:|
| CH | 686.220 | 1,63 p.p. | 5,36 p.p. |
| CN | 686.220 | 1,52 p.p. | 5,55 p.p. |
| LC | 685.513 | 1,76 p.p. | 5,75 p.p. |
| MT | 663.502 | 1,14 p.p. | 4,41 p.p. |

Todos os 2.721.455 indicadores têm par anterior, dos quais 157.493 mudaram pelo
menos 5 p.p. São 75.862.288 acertos em 202.075.222 oportunidades. Há 120 pares
área/habilidade na referência. As somas de acertos, oportunidades e participantes
por habilidade conferem com os agregados escolares. Um segundo cálculo em SQL,
por posição e idioma, conferiu também os itens distintos em 48 escolas (amostra
determinística a cada 500 códigos, escola de controle e maior escola). Essa
amostra testa implementação; não estima viés nem substitui validação externa.

### Sensibilidade à regra de correção

Na mesma coorte da candidata, a validação repôs apenas as respostas que a regra
anterior aproveitava e a nova descarta. O efeito da população inclui a exclusão
de escolas sem cobertura integral. Percentuais nacionais observados:

| Habilidade | CSV anterior | Só nova população | Nova população e seleção de itens |
|---|---:|---:|---:|
| CH H29 | 35,6846% | 36,1869% | 36,1879% |
| CN H9 | 16,6950% | 16,1413% | 16,0702% |
| CN H25 | 43,5611% | 42,4927% | 57,8007% |
| LC H10 | 78,0706% | 78,0070% | 78,0060% |
| MT H22 | 15,6719% | 15,7306% | 19,4270% |

Em CN H25, o recorte muda a taxa em −1,0684 p.p. e a retirada do item 96748
(`IN_ITEM_ABAN=1`, problema de convergência) em +15,3080 p.p. São 1.154.516
respostas a esse item. A mudança líquida de +14,2396 p.p. **não é ganho de
aprendizagem**. A mesma escolha afeta MT H22 (+3,6964 p.p. com público fixo).
Esses resultados exigem revisão da regra antes de usá-la em diagnósticos.

### Restrições para publicação

- 9.222 registros têm menos de dez pessoas expostas e 1.396.455 têm item único.
  A união soma 1.405.512 (51,65%). Só 1.315.943 passam por ambos os filtros, o
  que **não garante precisão**. 1.002.059 intervalos têm largura maior que 50 p.p.
- MT H21: 51 acertos em 195 participantes de 156 escolas, um único item. Nenhuma
  escola chega a dez expostos. Não publicar como referência geral. LC H8 tem
  438.516 expostos; explicitar dependência da opção de língua antes de comparar.
- Proposta: suprimir células com menos de dez participantes, mostrar item único
  apenas como acerto descritivo e impedir seu uso isolado em recomendações. Não
  confundir ausência de observação com 0%. A API atual não aplica essas regras.
- Submeter a seleção dos itens e a política de suficiência a revisão pedagógica
  antes de qualquer etapa de banco. Não trocar o manifesto nem os arquivos ativos.

## Reprodução

No backend (Python 3.12, DuckDB 2.0.1 e dependências locais):

```bash
python -m scripts.recalculate_skills_2025
python -m pytest tests/test_recalculate_skills_2025.py -q
```

O script não usa credenciais. Além dos brutos, requer o consolidado, o CSV escolar
anterior e o agregado nacional anterior em `backend/data`. Escreve apenas após
validação em `microdados-2025/reports/candidata_habilidades_2025/`: dois CSVs com
as contagens e os limites e `validacao.json` com comparações e hashes. O diretório
é ignorado pelo Git e precisa ser movido antes de repetir. Não publicar os arquivos
granulares. Esta rotina não substitui `update_enem_year.py` para ingestão do ranking.
