# Fontes do Ranking ENEM — ciclo 2025 → 2026

Inspeção de 21/12/2026. Imagem da API `ac3db958`; cópia local `8df4ef8`.
As mudanças abaixo são candidatas para o backend, não um deploy. A análise de
produção usou apenas leituras de arquivos e contagens agregadas do Supabase.

| Funcionalidade | Fonte em produção na inspeção | Verificação / ação |
|---|---|---|
| Vitrine, ranking, comparativo e histórico | Supabase `enem_results`, RPC `get_uf_stats` | 23.167 registros de 2025; 27 UFs. Em 2024, 22.718 linhas no banco e 22.720 no consolidado. Investigar a diferença antes de substituir o histórico. Contagens iguais não provam identidade. |
| Habilidades nacionais (`/api/schools/skills/all` e `/worst`) | `habilidades_2024.csv` | Adicionar ao Git o agregado de 2025, 120 pares área/habilidade. Manter a edição de 2024. |
| Habilidades da escola (`/api/schools/{codigo_inep}/skills`) | Supabase `school_skills`: 305.227 linhas de 2024, zero de 2025 | Usar uma edição por resposta e a média nacional dessa mesma edição. Um pedido explícito sem linhas retorna 404. Sem referência nacional para o ano encontrado, retornar 503, sem trocar a edição. |
| Diagnóstico e recomendações | Consolidado até 2025, TRI/GLiNER, médias nacionais de 2024 | Os motores selecionam o CSV nacional mais recente. A imagem candidata disponibiliza 2025. |
| Predições | Consolidado até 2025, TRI/GLiNER, CSV nacional, seis `prediction_*.joblib` | Mesmos hashes de modelos local/remoto. Metadados: base 2025, previsão 2026. Os artefatos e o relatório antigos não contêm `data_provenance`: não é possível certificar as fontes do treino retroativamente. |
| Clusters | Consolidado até 2025 e `clustering_model.joblib` | Hash do artefato igual, não implica treino em 2025. |
| GLiNER, redação e Oráculo | `conteudos_tri_gliner.csv`, `redacao_2025_analysis.json`, `predictions_2026.json` | Conteúdo idêntico local/remoto. A rota de redação é específica de 2025. |

## Importação escolar pendente — não publicar por inferência

O CSV granular local possui 2.791.936 linhas e 23.469 escolas, sem repetição da
chave escola/ano/área/habilidade. Em relação ao consolidado local de 2025, há
23.070 escolas em comum, 399 só no granular e 97 só no ranking. O extrator
local usa presença nas quatro provas para o corte; a agregação do ranking também
exige redação válida e positiva. Isso não explica por si só todas as diferenças.
Reconciliar os códigos e as regras com o banco antes de aprovar uma importação.
Não usar o CSV como fallback da API. Censo e competências por escola são
insumos de preparação, não dependências obrigatórias dessa imagem.

## Conferência de uma versão candidata

No diretório `enem-analytics/backend`, executar:

```bash
python -m data.release
python scripts/retrain_prediction_models.py --validate-sources-only
python -m pytest tests -q
```

`data/release.json` fixa os hashes dos arquivos de execução, não a proveniência
de treinamento. O Dockerfile executa a primeira verificação depois do `COPY`.
Para uma atualização deliberada, gerar `python -m data.release --candidate`
para **outro arquivo**, comparar com o manifesto aprovado e revisar as origens
antes de substituí-lo. Não regenerar o manifesto automaticamente no build.
As verificações da imagem não acessam o Supabase. Conferir separadamente as
contagens por ano das duas tabelas e validar o ano devolvido pelas rotas.

Antes de publicar, integrar apenas as mudanças de backend sobre a `main` atual,
confirmar que os arquivos novos constam no Git e testar um checkout limpo.
O push em `main` aciona o Coolify. Não enviar os CSVs por escola, arquivos de
staging, chaves ou arquivos `.env`.
