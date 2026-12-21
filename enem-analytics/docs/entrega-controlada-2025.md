# Entrega controlada — habilidades 2025 e previsões 2026

21/12/2026. Branch local `melhorias/enem-2025`, a partir de `ac3db958` (versão do backend em execução). **Sem autorização de publicação, sem escrita no banco real e sem alteração da versão pública.** A candidata de habilidades e os modelos preditivos são lotes independentes. O pacote Git inclui **só** o novo agregado nacional, não inclui indicadores escolares, credenciais, microdados ou novos joblibs. Não publicar os arquivos diretamente a partir da cópia de trabalho na `main`.

## 1.9.7 — Pré-publicação

- Auditoria REST na rede da API: as 23.167 chaves INEP de 2025 coincidem, sem diferenças em participantes. 1.377 nomes diferentes (1.348 mesmo após normalização); não presumir que são apenas diferenças de grafia. A carga busca o nome no banco de destino por código e ano. A tabela `school_skills` tinha 305.227 registros de 2024 e zero de 2025. A RPC de anos não estava exposta ao cliente. Isso não equivale a ler o catálogo SQL.
- PostgreSQL 17 descartável, sem rede; 305.227 linhas sintéticas de 2024, mesma candidata real de 2025 da etapa anterior. Promoção com conferência e recibo em 136,71 s: 2.712.233 linhas, 22.874 escolas. O recibo errado bloqueou a exclusão; o correto retirou a carga em 45,77 s incluindo nova conferência. A execução sem autorização fez rollback após o staging em 17,02 s, sem inserir linhas definitivas. Os tempos não estimam latência ou limites do Supabase.
- `python -m scripts.skills.package DIRETORIO_NOVO_PRIVADO` em `backend/` gera as fontes e os SQLs de controle. Conferir `sha256sum -c SHA256SUMS` a partir do pacote antes de qualquer operação. Não usar o diretório `data/` como fonte de indicadores escolares. O script `import.sql` sem confirmação não promove a carga. A simulação padrão confere staging, chaves e participantes; a transação com promoção inclui ainda a validação de referências, volume, ano vazio, RLS e integridade da tabela definitiva. `undo.sql` exige o recibo emitido por uma carga confirmada, inclusive IDs, datas e demais campos. Conservar o log de confirmação e o backup fora da aplicação. Não reenviar a carga automaticamente se a conexão cair durante o commit.
- **Pré-condições ainda externas:** acesso PostgreSQL de sessão com TLS e autorização de manutenção; rodar `scripts/skills/preflight.sql`, conferir sequência, permissões e DDL, capacidade de armazenamento e retenção de WAL, backup real e recuperação verificada. Garantir ausência de outros escritores. Revisão pedagógica de CN H25, MT H21/H22 e LC H8 e da política de itens abandonados. Revisar divergências nominais. Não substituir o processo oficial de ingestão anual do ranking, que continua sendo `update_enem_year.py`.
- Somente após aprovação: coordenar a API compatível, migração 013 e a carga em janela de manutenção. Validar 2024 antes e depois; testar autenticação de administrador e perfil de escola, indicadores sem comparação e respostas sem dados. Verificar `/health`, `/ready` e logs antes de liberar tráfego. Na reversão retirar primeiro o lote conferido, não misturar versão antiga da API com as novas linhas. Não redefinir a sequência após rollback. O histórico real não foi copiado para o laboratório.

## 1.10 e 4 — Entrega e monitoramento

O push de `main` aciona Coolify. A entrega ficou em commits locais; não houve push ou deploy. O Git HTTPS local não disponibilizou credencial de escrita. A imagem verifica `data/release.json` no build; o contêiner usa `/health` para liveness. `/ready` confere o manifesto e busca uma linha da edição esperada no Supabase, com prazo total de 4 s, cache positivo de 15 s e negativo de 3 s. Logs de falhas e requisições acima de 2 s usam a rota parametrizada, não o código da escola. Configurar monitor externo e alertas após a publicação. As sondas não certificam a carga de habilidades: as contagens continuam obrigatórias.

Na imagem isolada, com bootstrap Supabase simulado, `/health` = 200 e `/ready` = 503 sem acesso ao banco. No ambiente local o bootstrap real falhou com `ConnectError`. Em processo independente na rede da API, usando a edição 2025 já conferida separadamente, as duas sondas retornaram 200. Não é um teste de ponta a ponta da nova API em produção.

## 2 e 3 — Validação temporal

Treino e inferência usam as mesmas 81 entradas. Cada par usa uma edição de origem observada e o ano imediatamente seguinte como alvo. Estatísticas históricas não usam observações futuras; o ranking do alvo é usado apenas para segmentar o relatório. Os seis modelos foram ajustados com todos os anos disponíveis somente após a validação. O relatório distingue as janelas amostradas de backtest da checagem integral abaixo. Uma execução separada na imagem do backend carregou os seis modelos e gerou previsões finitas e serializáveis para 60 escolas (360 resultados).

`python -m scripts.validate_prediction_holdout` compara a previsão apresentada à nota anterior nas mesmas escolas com histórico elegível, treinando apenas com alvos anteriores a 2025. RMSE em pontos, menor é melhor:

| Alvo | Escolas | Última nota | Modelo bruto | Apresentado |
|---|---:|---:|---:|---:|
| CN | 19.705 | 20,11 | 16,86 | 17,03 |
| CH | 19.705 | 21,55 | 17,08 | 17,85 |
| LC | 19.703 | 19,13 | 18,79 | 18,28 |
| MT | 19.705 | 29,43 | 28,94 | 28,78 |
| Redação | 19.705 | 58,10 | 61,90 | 61,98 |
| Média | 19.705 | 20,22 | 19,72 | 19,54 |

Os três critérios anteriores foram atendidos. A checagem adicional retornou **código 2** por Redação. Agora `--require-gates` e `--promote-to` exigem também que cada modelo supere a persistência. Nenhum dos seis foi integrado à branch de entrega. Não otimizar repetidamente pelo resultado de 2025: testar novas hipóteses em janelas anteriores e confirmar a generalização com nova edição independente. Os números não medem o erro real em 2026.

## 5 a 7 — Desempenho, separação de módulos e indicadores

O seletor de edições lê as chaves da escola autorizada, não amostra 5.000 registros globais nem depende da RPC ausente. Os módulos `skill_store`, `skill_report`, `observed_skills`, `health` e `temporal_features` separam acesso, políticas, resposta, monitoramento e cálculo. O diagnóstico observado dispensa extrapolação da nota da área. Menos de dez participantes implica supressão, e um item único ou referência em revisão não permite comparação. A diferença de percentual é descritiva, não comprova domínio, não recebe prioridade automática nem mede proficiência TRI. Os históricos comparam a escola apenas à sua própria edição. Ainda não há validação pedagógica ou estudo longitudinal de estabilidade dos indicadores.

Validações: 176 testes Python, dois avisos de dependências, 97 testes Vitest, build Next.js na revisão remota com parâmetros de teste e 145 requisições simuladas contra os dados do ensaio. Não houve alterações visuais. O validador de qualidade de Redação é independente dos testes de software.

No banco de ensaio com 3.017.460 linhas, o SQL do seletor de anos por escola teve mediana de **0,261 ms**, p95 **0,378 ms** e máximo **0,658 ms** em 200 escolas, sem índice adicional. São tempos do executor SQL, sem rede, autenticação ou serialização. A consulta atende a outro escopo que o antigo `DISTINCT` global; não usar a razão entre os tempos como ganho de velocidade da aplicação.
