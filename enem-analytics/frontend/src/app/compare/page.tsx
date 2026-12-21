'use client';
import { SkillComparison } from '@/components/skills/SkillComparison';

import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { formatTriScore } from '@/lib/utils';
import {
  Search,
  TrendingUp,
  TrendingDown,
  Trophy,
  BarChart3,
  LineChart,
  Download,
  Loader2,
  Sparkles,
  GraduationCap,
  AlertCircle
} from 'lucide-react';
import {
  RadarComparison,
  CompetitiveAnalysis,
  RankingComparison,
  SimilarSchoolsSuggestions,
  QuickWinsComparison,
  SuccessStoriesComparison,
  TRIAnalysisComparison,
} from '@/components/compare';
import { buildPhase1ReportData, collectProjectionRows, collectRedacaoRows, collectSkills } from '@/components/compare/report/useReportData';
import { generateReportPdf } from '@/components/compare/report/generateReportPdf';
import { buildRecommendations } from '@/components/compare/report/reportMetrics';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  BarChart,
  Bar,
} from 'recharts';

// XTRI Color Palette
const COLORS = {
  purple: '#9333ea',
  purpleLight: '#a855f7',
  purpleDark: '#7c22ce',
  blue: '#3b82f6',
  blueLight: '#60a5fa',
  green: '#22c55e',
  greenLight: '#4ade80',
  amber: '#f59e0b',
  amberLight: '#fbbf24',
  gray: {
    50: '#f9fafb',
    100: '#f3f4f6',
    200: '#e5e7eb',
    300: '#d1d5db',
    400: '#9ca3af',
    500: '#6b7280',
    600: '#4b5563',
    700: '#374151',
    800: '#1f2937',
    900: '#111827',
  }
};


export default function ComparePage() {
  const [search1, setSearch1] = useState('');
  const [search2, setSearch2] = useState('');
  const [school1, setSchool1] = useState<string | null>(null);
  const [school2, setSchool2] = useState<string | null>(null);
  const [school1Name, setSchool1Name] = useState('');
  const [school2Name, setSchool2Name] = useState('');
  const [isPdfExporting, setIsPdfExporting] = useState(false);
  const [pdfExportSuccess, setPdfExportSuccess] = useState(false);
  const [pdfProgress, setPdfProgress] = useState('');

  // Anonymous display labels for privacy in comparisons
  const displayLabel1 = 'Escola 1';
  const displayLabel2 = 'Escola 2';
  const canSearch1 = search1.trim().length >= 2;
  const canSearch2 = search2.trim().length >= 2;

  // Search queries
  const { data: results1, isLoading: searching1 } = useQuery({
    queryKey: ['search', search1],
    queryFn: () => api.searchSchools(search1, 10),
    enabled: canSearch1,
  });

  const { data: results2, isLoading: searching2 } = useQuery({
    queryKey: ['search', search2],
    queryFn: () => api.searchSchools(search2, 10),
    enabled: canSearch2,
  });

  // Comparison data
  const { data: comparison, isLoading: comparing, isError: compareError, error: compareErrorMsg } = useQuery({
    queryKey: ['compare', school1, school2],
    queryFn: () => api.compareSchools(school1!, school2!),
    enabled: !!school1 && !!school2,
  });

  const { data: rawDiagnosis, isLoading: loadingDiagnosis, isError: diagnosisError, error: diagnosisErrorMsg } = useQuery({
    queryKey: ['diagnosis-compare', school1, school2],
    queryFn: () => api.compareDiagnosis(school1!, school2!),
    enabled: !!school1 && !!school2,
  });

  const { data: history1 } = useQuery({
    queryKey: ['history', school1],
    queryFn: () => api.getSchoolHistory(school1!),
    enabled: !!school1,
  });

  const { data: history2 } = useQuery({
    queryKey: ['history', school2],
    queryFn: () => api.getSchoolHistory(school2!),
    enabled: !!school2,
  });

  const commonYear = comparison?.common_years?.length ? Math.max(...comparison.common_years) : undefined;
  const diagnosisComparison = rawDiagnosis && commonYear && rawDiagnosis.school_1.info.ano === commonYear && rawDiagnosis.school_2.info.ano === commonYear ? rawDiagnosis : undefined;
  const isLoading = comparing || loadingDiagnosis;

  // Helpers
  const getLatestScore = (history: typeof history1) => {
    if (!history?.history || history.history.length === 0) return null;
    return history.history.find(row => row.ano === commonYear)?.nota_media ?? null;
  };

  const getLatestRanking = (history: typeof history1) => {
    if (!history?.history || history.history.length === 0) return null;
    return history.history.find(row => row.ano === commonYear)?.ranking_brasil ?? null;
  };

  const getLatestRankingUF = (history: typeof history1) => {
    if (!history?.history || history.history.length === 0) return null;
    return history.history.find(row => row.ano === commonYear)?.ranking_uf ?? null;
  };

  const calculateTrend = (history: typeof history1) => {
    if (!history?.history || history.history.length < 2) return null;
    const validYears = history.history.filter(h => h.nota_media !== null && comparison?.common_years.includes(h.ano));
    if (validYears.length < 2) return null;
    const firstScore = validYears[0].nota_media!;
    const lastScore = validYears[validYears.length - 1].nota_media!;
    return lastScore - firstScore;
  };

  const handleSelectSchool1 = (codigo: string, nome: string) => {
    setSchool1(codigo);
    setSchool1Name(nome);
    setSearch1(nome);
  };

  const handleSelectSchool2 = (codigo: string, nome: string) => {
    setSchool2(codigo);
    setSchool2Name(nome);
    setSearch2(nome);
  };

  const handleExportPdf = async () => {
    if (!school1 || !school2 || !diagnosisComparison) {
      alert('Selecione duas escolas e aguarde o diagnóstico carregar.');
      return;
    }
    // Abre a aba de impressão DENTRO do gesto do clique (antes de qualquer await)
    // para não ser bloqueada — necessário no Safari, onde print via iframe não funciona.
    const printWindow = window.open('', '_blank');
    if (printWindow) {
      printWindow.document.write(
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Gerando relatório…</title></head>' +
        '<body style="font-family:-apple-system,Helvetica,Arial,sans-serif;color:#334155;padding:48px;font-size:15px">Gerando relatório, aguarde…</body></html>'
      );
    }
    setIsPdfExporting(true);
    setPdfProgress('');
    try {
      const reportData = buildPhase1ReportData({
        diagnosis: diagnosisComparison,
        history1, history2, comparison,
        nameA: school1Name, nameB: school2Name,           // NOMES REAIS
        ufA: comparison?.escola1?.uf, ufB: comparison?.escola2?.uf,
      });

      // Fetch all advanced data concurrently — graceful: failure does not block PDF
      try {
        setPdfProgress('Coletando análises (projeções, redação, habilidades)…');
        const areaCodes = diagnosisComparison.area_comparison.map(a => a.area);
        const [projection, redacao, skills] = await Promise.all([
          collectProjectionRows(school1, school2, areaCodes),
          collectRedacaoRows(school1, school2),
          collectSkills(school1, school2, reportData.baseYear),
        ]);
        if (projection.length) reportData.projection = projection;
        if (redacao.length) reportData.redacaoCompetencias = redacao;
        reportData.skills = skills;
      } catch (e) {
        // Seções avançadas falharam — registra e sinaliza (não silenciar); o PDF
        // imprime um aviso de que essas seções foram omitidas.
        console.warn('Falha ao coletar seções avançadas do relatório:', e);
        reportData.advancedSectionsFailed = true;
      } finally {
        setPdfProgress('');
      }

      // Recomendações derivam do diagnóstico (sempre presente) — computa FORA do try
      // para não serem suprimidas por uma falha nas seções avançadas.
      reportData.recommendations = buildRecommendations(reportData);

      await generateReportPdf(reportData, printWindow);
      setPdfExportSuccess(true);
      setTimeout(() => setPdfExportSuccess(false), 2000);
    } catch (e) {
      if (printWindow && !printWindow.closed) printWindow.close();
      console.error('Erro ao exportar PDF:', e);
      alert('Erro ao gerar o relatório. Tente novamente.');
    } finally {
      setIsPdfExporting(false);
      setPdfProgress('');
    }
  };

  // Prepare chart data with anonymous labels
  const evolutionData = comparison?.comparison?.map(year => ({
    ano: year.ano,
    [displayLabel1]: year.escola1?.nota_media ?? null,
    [displayLabel2]: year.escola2?.nota_media ?? null,
  })) || [];

  const areaData = diagnosisComparison?.area_comparison?.map(area => ({
    name: area.area_name,
    escola1: area.school_1_score,
    escola2: area.school_2_score,
    diff: area.difference,
  })) || [];

  const school1Score = getLatestScore(history1);
  const school2Score = getLatestScore(history2);
  return (
    <div className="min-h-screen">
      <div className="x-page">
        {/* Header */}
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-gray-900">
            Comparar Escolas
          </h1>
          <p className="text-gray-500 mt-1">
            Analise o desempenho comparativo entre duas instituições no ENEM
          </p>
        </div>

        {/* School Selection Cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-8">
          {/* School 1 Card */}
          <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6 hover:shadow-md transition-shadow">
            <div className="flex items-center gap-3 mb-4">
              <div className="w-10 h-10 rounded-xl flex items-center justify-center" style={{ backgroundColor: `${COLORS.blue}15` }}>
                <GraduationCap className="w-5 h-5" style={{ color: COLORS.blue }} />
              </div>
              <h3 className="font-semibold text-gray-800">Escola 1</h3>
            </div>
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-gray-400" />
              <input
                type="text"
                placeholder="Digite para buscar..."
                aria-label="Buscar escola 1" value={search1}
                onChange={(e) => {
                  setSearch1(e.target.value);
                  if (school1) setSchool1(null);
                }}
                className="w-full pl-10 pr-4 py-3 bg-gray-50 border-0 rounded-xl text-gray-900 placeholder:text-gray-400 caret-blue-600 focus:ring-2 focus:bg-white outline-none transition-all"
                style={{ '--tw-ring-color': COLORS.blue } as React.CSSProperties}
              />
            </div>
            {search1.trim().length === 1 && !school1 && (
              <div className="mt-2 p-3 text-center text-gray-500 text-sm">Digite pelo menos 2 caracteres para buscar.</div>
            )}
            {searching1 && canSearch1 && !school1 && (
              <div className="mt-2 p-3 text-center text-gray-500 text-sm">Buscando...</div>
            )}
            {results1 && results1.length > 0 && canSearch1 && !school1 && !searching1 && (
              <div className="mt-2 rounded-xl overflow-hidden max-h-64 overflow-y-auto border border-gray-100">
                {results1.map((s) => (
                  <button
                    key={s.codigo_inep}
                    onClick={() => handleSelectSchool1(s.codigo_inep, s.nome_escola)}
                    className="w-full px-4 py-3 text-left hover:bg-blue-50 border-b border-gray-50 last:border-b-0 transition-colors"
                  >
                    <p className="font-medium text-gray-900 truncate">{s.nome_escola}</p>
                    <p className="text-sm text-gray-500">{s.uf} - {s.codigo_inep}</p>
                  </button>
                ))}
              </div>
            )}
            {school1 && (
              <div className="mt-3 p-4 rounded-xl border-2" style={{ borderColor: COLORS.blue, backgroundColor: `${COLORS.blue}08` }}>
                <p className="font-semibold" style={{ color: COLORS.blue }}>{school1Name}</p>
                <button
                  onClick={() => { setSchool1(null); setSchool1Name(''); setSearch1(''); }}
                  className="text-sm mt-1 hover:underline"
                  style={{ color: COLORS.blue }}
                >
                  Alterar
                </button>
              </div>
            )}
          </div>

          {/* School 2 Card */}
          <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6 hover:shadow-md transition-shadow">
            <div className="flex items-center gap-3 mb-4">
              <div className="w-10 h-10 rounded-xl flex items-center justify-center" style={{ backgroundColor: `${COLORS.green}15` }}>
                <GraduationCap className="w-5 h-5" style={{ color: COLORS.green }} />
              </div>
              <h3 className="font-semibold text-gray-800">Escola 2</h3>
            </div>
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-gray-400" />
              <input
                type="text"
                placeholder="Digite para buscar..."
                aria-label="Buscar escola 2" value={search2}
                onChange={(e) => {
                  setSearch2(e.target.value);
                  if (school2) setSchool2(null);
                }}
                className="w-full pl-10 pr-4 py-3 bg-gray-50 border-0 rounded-xl text-gray-900 placeholder:text-gray-400 caret-emerald-600 focus:ring-2 focus:bg-white outline-none transition-all"
                style={{ '--tw-ring-color': COLORS.green } as React.CSSProperties}
              />
            </div>
            {search2.trim().length === 1 && !school2 && (
              <div className="mt-2 p-3 text-center text-gray-500 text-sm">Digite pelo menos 2 caracteres para buscar.</div>
            )}
            {searching2 && canSearch2 && !school2 && (
              <div className="mt-2 p-3 text-center text-gray-500 text-sm">Buscando...</div>
            )}
            {results2 && results2.length > 0 && canSearch2 && !school2 && !searching2 && (
              <div className="mt-2 rounded-xl overflow-hidden max-h-64 overflow-y-auto border border-gray-100">
                {results2.map((s) => (
                  <button
                    key={s.codigo_inep}
                    onClick={() => handleSelectSchool2(s.codigo_inep, s.nome_escola)}
                    className="w-full px-4 py-3 text-left hover:bg-green-50 border-b border-gray-50 last:border-b-0 transition-colors"
                  >
                    <p className="font-medium text-gray-900 truncate">{s.nome_escola}</p>
                    <p className="text-sm text-gray-500">{s.uf} - {s.codigo_inep}</p>
                  </button>
                ))}
              </div>
            )}
            {school2 && (
              <div className="mt-3 p-4 rounded-xl border-2" style={{ borderColor: COLORS.green, backgroundColor: `${COLORS.green}08` }}>
                <p className="font-semibold" style={{ color: COLORS.green }}>{school2Name}</p>
                <button
                  onClick={() => { setSchool2(null); setSchool2Name(''); setSearch2(''); }}
                  className="text-sm mt-1 hover:underline"
                  style={{ color: COLORS.green }}
                >
                  Alterar
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Suggestions when school1 selected */}
        {school1 && !school2 && (
          <SimilarSchoolsSuggestions
            schoolCode={school1}
            schoolName={school1Name}
            onSelectSchool={handleSelectSchool2}
          />
        )}

        {/* Loading State */}
        {isLoading && (
          <div className="flex items-center justify-center py-20">
            <div className="animate-spin rounded-full h-10 w-10 border-b-2" style={{ borderColor: COLORS.purple }}></div>
          </div>
        )}

        {/* Error State */}
        {(compareError || diagnosisError) && !isLoading && (
          <div className="bg-red-50 border border-red-200 rounded-2xl p-6 text-center">
            <AlertCircle className="w-10 h-10 text-red-400 mx-auto mb-3" />
            <p className="text-red-700 font-medium">Erro ao carregar comparação</p>
            <p className="text-red-500 text-sm mt-1">
              {(compareErrorMsg as Error)?.message || (diagnosisErrorMsg as Error)?.message || 'Verifique se ambas as escolas possuem dados disponíveis'}
            </p>
          </div>
        )}

        {/* Comparison Results - Show when at least comparison succeeds */}
        {comparison && !isLoading && !compareError && (
          <div className="space-y-6">

            {/* Warning when diagnosis data failed but comparison succeeded */}
            {diagnosisError && !diagnosisComparison && (
              <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 flex items-center gap-3">
                <AlertCircle className="w-5 h-5 text-amber-500 flex-shrink-0" />
                <p className="text-amber-700 text-sm">
                  Algumas análises avançadas não estão disponíveis para estas escolas. Exibindo dados básicos de comparação.
                </p>
              </div>
            )}

            <h2 className="text-lg font-semibold">{commonYear ? `Última edição em comum · ENEM ${commonYear}` : 'Sem edição em comum'}</h2>
            {/* KPI Cards Row */}
            <div className="grid grid-cols-1 min-[450px]:grid-cols-2 xl:grid-cols-4 gap-4">
              {/* School 1 Score */}
              <div className="bg-white rounded-2xl p-5 shadow-sm border border-gray-100">
                <div className="flex items-center gap-3">
                  <div className="w-12 h-12 rounded-xl flex items-center justify-center" style={{ background: `linear-gradient(135deg, ${COLORS.blue} 0%, ${COLORS.blueLight} 100%)` }}>
                    <TrendingUp className="w-6 h-6 text-white" />
                  </div>
                  <div>
                    <p className="text-2xl font-bold text-gray-900">{formatTriScore(school1Score)}</p>
                    <p className="text-sm text-gray-500">Média Escola 1</p>
                  </div>
                </div>
              </div>

              {/* School 2 Score */}
              <div className="bg-white rounded-2xl p-5 shadow-sm border border-gray-100">
                <div className="flex items-center gap-3">
                  <div className="w-12 h-12 rounded-xl flex items-center justify-center" style={{ background: `linear-gradient(135deg, ${COLORS.green} 0%, ${COLORS.greenLight} 100%)` }}>
                    <TrendingUp className="w-6 h-6 text-white" />
                  </div>
                  <div>
                    <p className="text-2xl font-bold text-gray-900">{formatTriScore(school2Score)}</p>
                    <p className="text-sm text-gray-500">Média Escola 2</p>
                  </div>
                </div>
              </div>

              {/* Ranking School 1 */}
              <div className="bg-white rounded-2xl p-5 shadow-sm border border-gray-100">
                <div className="flex items-center gap-3">
                  <div className="w-12 h-12 rounded-xl flex items-center justify-center" style={{ background: `linear-gradient(135deg, ${COLORS.purple} 0%, ${COLORS.purpleLight} 100%)` }}>
                    <Trophy className="w-6 h-6 text-white" />
                  </div>
                  <div>
                    <p className="text-2xl font-bold text-gray-900">#{getLatestRanking(history1) || '-'}</p>
                    <p className="text-sm text-gray-500">Ranking E1</p>
                  </div>
                </div>
              </div>

              {/* Ranking School 2 */}
              <div className="bg-white rounded-2xl p-5 shadow-sm border border-gray-100">
                <div className="flex items-center gap-3">
                  <div className="w-12 h-12 rounded-xl flex items-center justify-center" style={{ background: `linear-gradient(135deg, ${COLORS.amber} 0%, ${COLORS.amberLight} 100%)` }}>
                    <Trophy className="w-6 h-6 text-white" />
                  </div>
                  <div>
                    <p className="text-2xl font-bold text-gray-900">#{getLatestRanking(history2) || '-'}</p>
                    <p className="text-sm text-gray-500">Ranking E2</p>
                  </div>
                </div>
              </div>
            </div>

            {/* Export PDF Button */}
            <div className="flex flex-col items-end gap-3">
              <div className="flex items-center gap-3">
                <button
                  onClick={handleExportPdf}
                  disabled={isPdfExporting || !diagnosisComparison || school1===school2}
                  className="flex items-center gap-2 px-4 py-2 rounded-xl text-white transition-colors disabled:cursor-not-allowed disabled:opacity-60"
                  style={{ backgroundColor: COLORS.purple }}
                >
                  {isPdfExporting ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <Download className="w-4 h-4" />
                  )}
                  {isPdfExporting
                    ? (pdfProgress || 'Gerando PDF...')
                    : pdfExportSuccess
                      ? 'PDF pronto'
                      : 'Exportar Relatório PDF'}
                </button>
              </div>
{!diagnosisComparison && (
                <p className="text-xs text-gray-500">
                  {loadingDiagnosis ? 'Aguardando diagnóstico para habilitar o relatório completo.' : 'Diagnóstico ainda não disponível para exportação.'}
                </p>
              )}
            </div>

            {commonYear && school1 && school2 && school1 !== school2 ? <SkillComparison a={school1} b={school2} year={commonYear}/> : <p>Selecione escolas distintas com uma edição em comum.</p>}
            {rawDiagnosis && !diagnosisComparison && <p>As edições do diagnóstico não coincidem. Relatório e análise por área indisponíveis.</p>}
            {/* Main Charts Row */}
            <div className="min-w-0">

              {/* Evolution Chart - Takes 2 columns */}
              <div className="min-w-0 rounded-2xl border border-gray-100 bg-white p-6 shadow-sm lg:col-span-2">
                <div className="flex items-center justify-between mb-6">
                  <div className="flex items-center gap-3">
                    <div className="px-4 py-2 bg-gray-100 rounded-lg flex items-center gap-2">
                      <LineChart className="w-4 h-4 text-gray-600" />
                      <span className="text-sm font-medium text-gray-700">Evolução Histórica</span>
                    </div>
                  </div>
                </div>

                <div className="h-72 min-h-[18rem] w-full min-w-0">
                  <ResponsiveContainer width="100%" height={288} minWidth={0}>
                    <AreaChart data={evolutionData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                      <defs>
                        <linearGradient id="colorSchool1" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor={COLORS.blue} stopOpacity={0.3}/>
                          <stop offset="95%" stopColor={COLORS.blue} stopOpacity={0}/>
                        </linearGradient>
                        <linearGradient id="colorSchool2" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor={COLORS.green} stopOpacity={0.3}/>
                          <stop offset="95%" stopColor={COLORS.green} stopOpacity={0}/>
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                      <XAxis dataKey="ano" stroke="#9ca3af" fontSize={12} />
                      <YAxis stroke="#9ca3af" fontSize={12} domain={['dataMin - 20', 'dataMax + 20']} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: 'white',
                          border: 'none',
                          borderRadius: '12px',
                          boxShadow: '0 4px 20px rgba(0,0,0,0.1)'
                        }}
                      />
                      <Area
                        type="monotone"
                        dataKey={displayLabel1}
                        stroke={COLORS.blue}
                        strokeWidth={3}
                        fillOpacity={1}
                        fill="url(#colorSchool1)"
                      />
                      <Area
                        type="monotone"
                        dataKey={displayLabel2}
                        stroke={COLORS.green}
                        strokeWidth={3}
                        fillOpacity={1}
                        fill="url(#colorSchool2)"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>

                {/* Legend */}
                <div className="flex items-center justify-center gap-6 mt-4">
                  <div className="flex items-center gap-2">
                    <div className="w-3 h-3 rounded-full" style={{ backgroundColor: COLORS.blue }}></div>
                    <span className="text-sm text-gray-600">{displayLabel1}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="w-3 h-3 rounded-full" style={{ backgroundColor: COLORS.green }}></div>
                    <span className="text-sm text-gray-600">{displayLabel2}</span>
                  </div>
                </div>
              </div>

            </div>

            {/* Second Row - Performance by Area & Bar Chart (requires diagnosis data) */}
            {diagnosisComparison && areaData.length > 0 && (
            <div className="grid min-w-0 grid-cols-1 gap-6 lg:grid-cols-3">

              {/* Performance by Area - Progress Bars */}
              <div className="min-w-0 rounded-2xl border border-gray-100 bg-white p-6 shadow-sm">
                <div className="flex items-center justify-between mb-6">
                  <h3 className="font-semibold text-gray-800">Desempenho por Área</h3>
                </div>

                <div className="space-y-5">
                  {areaData.map((area) => (
                    <div key={area.name}>
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-sm font-medium text-gray-700">{area.name}</span>
                        <div className="flex items-center gap-3">
                          <span className="text-sm font-semibold" style={{ color: COLORS.blue }}>{formatTriScore(area.escola1)}</span>
                          <span className="text-gray-300">|</span>
                          <span className="text-sm font-semibold" style={{ color: COLORS.green }}>{formatTriScore(area.escola2)}</span>
                        </div>
                      </div>
                      <div className="flex gap-1 h-2">
                        <div
                          className="rounded-l-full transition-all duration-500"
                          style={{
                            width: `${(area.escola1 / 1000) * 100}%`,
                            backgroundColor: COLORS.blue
                          }}
                        ></div>
                        <div
                          className="rounded-r-full transition-all duration-500"
                          style={{
                            width: `${(area.escola2 / 1000) * 100}%`,
                            backgroundColor: COLORS.green
                          }}
                        ></div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Vertical Bar Chart - Score Comparison */}
              <div className="min-w-0 rounded-2xl border border-gray-100 bg-white p-6 shadow-sm lg:col-span-2">
                <div className="flex items-center justify-between mb-6">
                  <div className="flex items-center gap-3">
                    <div className="px-4 py-2 bg-gray-100 rounded-lg flex items-center gap-2">
                      <BarChart3 className="w-4 h-4 text-gray-600" />
                      <span className="text-sm font-medium text-gray-700">Comparativo por Área</span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs px-2 py-1 rounded-full" style={{ backgroundColor: `${COLORS.blue}15`, color: COLORS.blue }}>
                      {displayLabel1}
                    </span>
                    <span className="text-xs px-2 py-1 rounded-full" style={{ backgroundColor: `${COLORS.green}15`, color: COLORS.green }}>
                      {displayLabel2}
                    </span>
                  </div>
                </div>

                <div className="h-72 min-h-[18rem] w-full min-w-0">
                  <ResponsiveContainer width="100%" height={288} minWidth={0}>
                    <BarChart data={areaData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" vertical={false} />
                      <XAxis dataKey="name" stroke="#9ca3af" fontSize={11} />
                      <YAxis stroke="#9ca3af" fontSize={12} domain={[0, 1000]} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: 'white',
                          border: 'none',
                          borderRadius: '12px',
                          boxShadow: '0 4px 20px rgba(0,0,0,0.1)'
                        }}
                      />
                      <Bar dataKey="escola1" name={displayLabel1} fill={COLORS.blue} radius={[4, 4, 0, 0]} />
                      <Bar dataKey="escola2" name={displayLabel2} fill={COLORS.green} radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
            )}

            {/* Trend Indicators Row */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* School 1 Trend */}
              <div className="bg-white rounded-2xl p-6 shadow-sm border border-gray-100">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-gray-500 mb-1">Tendência {displayLabel1}</p>
                    <div className="flex items-center gap-2">
                      {calculateTrend(history1) !== null && (
                        <>
                          {calculateTrend(history1)! >= 0 ? (
                            <TrendingUp className="w-6 h-6" style={{ color: COLORS.green }} />
                          ) : (
                            <TrendingDown className="w-6 h-6" style={{ color: '#ef4444' }} />
                          )}
                          <span className="text-2xl font-bold text-gray-900">
                            {calculateTrend(history1)! >= 0 ? '+' : ''}{calculateTrend(history1)!.toFixed(1)}
                          </span>
                          <span className="text-gray-500">pts</span>
                        </>
                      )}
                    </div>
                  </div>
                  <div className="w-16 h-16 rounded-2xl flex items-center justify-center" style={{ backgroundColor: `${COLORS.blue}10` }}>
                    <Sparkles className="w-8 h-8" style={{ color: COLORS.blue }} />
                  </div>
                </div>
              </div>

              {/* School 2 Trend */}
              <div className="bg-white rounded-2xl p-6 shadow-sm border border-gray-100">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-gray-500 mb-1">Tendência {displayLabel2}</p>
                    <div className="flex items-center gap-2">
                      {calculateTrend(history2) !== null && (
                        <>
                          {calculateTrend(history2)! >= 0 ? (
                            <TrendingUp className="w-6 h-6" style={{ color: COLORS.green }} />
                          ) : (
                            <TrendingDown className="w-6 h-6" style={{ color: '#ef4444' }} />
                          )}
                          <span className="text-2xl font-bold text-gray-900">
                            {calculateTrend(history2)! >= 0 ? '+' : ''}{calculateTrend(history2)!.toFixed(1)}
                          </span>
                          <span className="text-gray-500">pts</span>
                        </>
                      )}
                    </div>
                  </div>
                  <div className="w-16 h-16 rounded-2xl flex items-center justify-center" style={{ backgroundColor: `${COLORS.green}10` }}>
                    <Sparkles className="w-8 h-8" style={{ color: COLORS.green }} />
                  </div>
                </div>
              </div>
            </div>

            {/* Radar Comparison (requires diagnosis data) */}
            {diagnosisComparison && (
              <RadarComparison
                school1Name={displayLabel1}
                school2Name={displayLabel2}
                diagnosisComparison={diagnosisComparison}
              />
            )}

            {/* Ranking Comparison */}
            <RankingComparison
              school1={{
                codigo_inep: school1 || '',
                nome_escola: displayLabel1,
                uf: comparison?.escola1?.uf,
                ranking: {
                  brasil: getLatestRanking(history1),
                  estado: getLatestRankingUF(history1),
                },
              }}
              school2={{
                codigo_inep: school2 || '',
                nome_escola: displayLabel2,
                uf: comparison?.escola2?.uf,
                ranking: {
                  brasil: getLatestRanking(history2),
                  estado: getLatestRankingUF(history2),
                },
              }}
            />

            {/* Competitive Analysis (requires diagnosis data) */}
            {diagnosisComparison && (
              <CompetitiveAnalysis
                diagnosisComparison={diagnosisComparison}
                school1Name={displayLabel1}
                school2Name={displayLabel2}
                perspectiveSchool={1}
              />
            )}

            {/* Quick Wins Comparison */}
            <QuickWinsComparison
              school1Code={school1!}
              school2Code={school2!}
              school1Name={displayLabel1}
              school2Name={displayLabel2}
            />

            {/* Success Stories Comparison */}
            <SuccessStoriesComparison
              school1Code={school1!}
              school2Code={school2!}
              school1Name={displayLabel1}
              school2Name={displayLabel2}
            />

            {/* TRI Analysis Comparison */}
            <TRIAnalysisComparison
              school1Code={school1!}
              school2Code={school2!}
              school1Name={displayLabel1}
              school2Name={displayLabel2}
            />

          </div>
        )}

        {/* Empty State */}
        {!school1 && !school2 && (
          <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-16 text-center">
            <div className="w-20 h-20 rounded-2xl mx-auto mb-6 flex items-center justify-center" style={{ background: `linear-gradient(135deg, ${COLORS.purple}20 0%, ${COLORS.blue}20 100%)` }}>
              <BarChart3 className="h-10 w-10" style={{ color: COLORS.purple }} />
            </div>
            <h3 className="text-xl font-semibold text-gray-900 mb-2">Selecione duas escolas para comparar</h3>
            <p className="text-gray-500 max-w-md mx-auto">
              Busque e selecione as escolas nos campos acima para visualizar a comparação detalhada de desempenho no ENEM
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
