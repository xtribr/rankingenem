# Ensaio local da candidata ENEM 2025

O cálculo usa os módulos Python da branch `melhorias/enem-2025` (a396091), ainda não publicados em produção. Use um checkout isolado com esse backend e a versão atual do frontend, sem `.env`, com `pnpm install --frozen-lockfile`, Docker, a imagem Python da API e a imagem oficial `mcr.microsoft.com/playwright:v1.59.1-noble` já disponíveis. A versão do Playwright deve coincidir com o lockfile. O build precisa dos recursos de fontes do Next; **não publique este build**. Os contêineres de cálculo e navegação não têm rede.

```sh
NEXT_PUBLIC_API_URL=http://127.0.0.1:18000 NEXT_PUBLIC_SUPABASE_URL=http://127.0.0.1:15432 NEXT_PUBLIC_SUPABASE_ANON_KEY=local-only pnpm build
LAB_API_IMAGE=nome-da-imagem-local LAB_DATA=../../microdados-2025/reports/candidata_habilidades_2025 bash tests/visual/run.sh
```

O extrator lê o ranking local, as referências nacionais e as quatro áreas de habilidades em blocos. Calcula os relatórios das duas primeiras escolas da amostra com histórico suficiente usando o backend. Um servidor HTTP de leitura responde no loopback do contêiner com os dados locais; sessão, perfis, buscas e filtros do servidor são simulados. Serviços não carregados, como projeções, respondem 404. O teste verifica os painéis de indicadores e o PDF comparativo, não valida autenticação real, RLS, os modelos preditivos nem aplicativos nativos. As capturas são de uso interno e ficam em um diretório temporário privado; não as envie ao repositório.
