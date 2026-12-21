'use client';

import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useParams } from 'next/navigation';
import SchoolHeader from '@/components/schools/SchoolHeader';
import { SchoolEvidence, DiagnosisEvidence } from '@/components/skills/SchoolEvidence';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import PublicSchoolSummary from '@/components/schools/PublicSchoolSummary';
import { getNextEnemYear } from '@/lib/enem-cycle';
import { formatTriScore } from '@/lib/utils';
import Link from 'next/link';
import { BookOpen, AlertTriangle, CheckCircle, Lightbulb, Brain, Target, Users, Sparkles, ChevronRight, Activity, LayoutDashboard, History, Microscope } from 'lucide-react';
import { BrainXInsights } from '@/components/gliner/GLiNERInsights';
import TRIAnalysis from '@/components/predictions/TRIAnalysis';
import { Tabs, TabPanel, type TabDefinition } from '@/components/ui/tabs';
import { Skeleton, StatCardSkeleton } from '@/components/ui/skeleton';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  LabelList,
} from 'recharts';

const SCHOOL_DETAIL_TABS: TabDefinition[] = [
  { id: 'overview', label: 'Geral', icon: LayoutDashboard },
  { id: 'habilidades', label: 'Habilidades', icon: BookOpen },
  { id: 'historico', label: 'Histórico', icon: History },
  { id: 'analise', label: 'Análise', icon: Brain },
  { id: 'tri', label: 'TRI', icon: Microscope },
  { id: 'insights', label: 'Conceitos', icon: Sparkles },
];

function getInitialTab(): string {
  if (typeof window === 'undefined') return 'overview';
  const initial = window.location.hash.replace('#', '');
  return SCHOOL_DETAIL_TABS.some((tab) => tab.id === initial) ? initial : 'overview';
}

export default function SchoolDetailPage() {
  const { isAuthenticated, isLoading: authLoading, isAdmin, user } = useAuth();
  const params = useParams();
  const codigoInep = params.codigo_inep as string;

  // Deslogado: resumo público (posição/TRI/áreas + CTA de cadastro).
  // Logado (própria escola ou admin): dashboard profundo completo.
  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-sky-400 border-t-transparent" />
      </div>
    );
  }

  if (!isAuthenticated || (!isAdmin && user?.codigo_inep !== codigoInep)) {
    return <PublicSchoolSummary codigoInep={codigoInep} />;
  }

  return <SchoolDeepDashboard />;
}

function SchoolDeepDashboard() {
  const params = useParams();
  const codigo_inep = params.codigo_inep as string;

  const { data: school, isLoading: schoolLoading } = useQuery({
    queryKey: ['school', codigo_inep],
    queryFn: () => api.getSchool(codigo_inep),
  });

  const { data: history } = useQuery({
    queryKey: ['schoolHistory', codigo_inep],
    queryFn: () => api.getSchoolHistory(codigo_inep),
  });

  // ML Analytics queries
  const { data: predictions, isFetching: predictionsBusy, refetch: reloadPredictions } = useQuery({
    queryKey: ['predictions', codigo_inep],
    queryFn: () => api.getPredictions(codigo_inep),
    enabled: !!school,
  });

  const { data: diagnosis, isFetching: diagnosisBusy, refetch: reloadDiagnosis } = useQuery({
    queryKey: ['diagnosis', codigo_inep],
    queryFn: () => api.getDiagnosis(codigo_inep),
    enabled: !!school,
  });

  const { data: cluster, isFetching: clusterBusy, refetch: reloadCluster } = useQuery({
    queryKey: ['cluster', codigo_inep],
    queryFn: () => api.getSchoolCluster(codigo_inep),
    enabled: !!school,
  });

  const { data: recommendations, isFetching: recommendationsBusy, refetch: reloadRecommendations } = useQuery({
    queryKey: ['recommendations', codigo_inep],
    queryFn: () => api.getRecommendations(codigo_inep),
    enabled: !!school,
  });

  // Selected areas for chart - state for interactive selection (must be before early returns)
  const [selectedAreas, setSelectedAreas] = useState<string[]>(['Média']);

  const [activeTab, setActiveTab] = useState<string>(getInitialTab);

  const handleTabChange = (id: string) => {
    setActiveTab(id);
    if (typeof window !== 'undefined') {
      window.history.replaceState(null, '', `#${id}`);
    }
  };

  if (schoolLoading) {
    return (
      <div className="p-6 space-y-6 max-w-[1600px] mx-auto">
        <Skeleton className="h-40 rounded-3xl" />
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <StatCardSkeleton key={i} />
          ))}
        </div>
        <Skeleton className="h-96 rounded-2xl" />
      </div>
    );
  }

  if (!school) {
    return (
      <div className="text-center py-12">
        <p className="text-gray-500">Escola não encontrada</p>
        <Link href="/schools" className="text-sky-500 hover:text-blue-800 mt-4 inline-block">
          ← Voltar para lista de escolas
        </Link>
      </div>
    );
  }

  const latestScore = school.historico[school.historico.length - 1];

  const predictionTargetYear = predictions?.target_year ?? getNextEnemYear(school.historico.map((item) => item.ano));

  // Area configuration with colors
  const areaConfig: Record<string, { color: string; dataKey: string }> = {
    'Média': { color: '#057BAA', dataKey: 'Média' },
    'Redação': { color: '#b34d01', dataKey: 'Redação' },
    'Matemática': { color: '#f97316', dataKey: 'Matemática' },
    'Linguagens': { color: '#ec4899', dataKey: 'Linguagens' },
    'Humanas': { color: '#8b5cf6', dataKey: 'Humanas' },
    'Natureza': { color: '#22c55e', dataKey: 'Natureza' },
  };

  // Toggle area selection
  const toggleArea = (areaName: string) => {
    setSelectedAreas((prev) => {
      if (prev.includes(areaName)) {
        // Don't remove if it's the last one
        if (prev.length === 1) return prev;
        return prev.filter((a) => a !== areaName);
      }
      return [...prev, areaName];
    });
  };

  // Line chart data with all areas
  const lineChartData = school.historico.map((h) => ({
    ano: h.ano,
    Média: h.nota_media,
    Redação: h.nota_redacao,
    Matemática: h.nota_mt,
    Linguagens: h.nota_lc,
    Humanas: h.nota_ch,
    Natureza: h.nota_cn,
  }));

  const mediaPresentation = predictions?.areas?.media;
  const openSkills = () => {
    handleTabChange('habilidades');
    document.getElementById('tab-habilidades')?.focus();
    document.getElementById('tab-habilidades')?.scrollIntoView({block:'nearest',inline:'center'});
  };
  return (
    <div className="x-page space-y-5">
      <SchoolHeader school={school} open={openSkills}/>
      <Tabs tabs={SCHOOL_DETAIL_TABS} active={activeTab} onChange={handleTabChange} />
      <TabPanel id="habilidades" active={activeTab}>
        <SchoolEvidence code={codigo_inep} latest={latestScore?.ano}/>
      </TabPanel>

      <TabPanel id="overview" active={activeTab}>
      <div className="space-y-6">
      {/* Main Chart Section */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-4 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 mb-6">
          <h2 className="text-lg font-semibold text-gray-900">Evolução das Notas</h2>
          <span className="text-sm text-slate-600">Pontos por edição</span>
        </div>
        <div className="mb-4 grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3 xl:grid-cols-6">
          {Object.entries(areaConfig).map(([name,config])=>{
            const active = selectedAreas.includes(name);
            const value = lineChartData.at(-1)?.[name as keyof typeof lineChartData[number]];
            return <button key={name} aria-pressed={active} onClick={()=>toggleArea(name)} className="flex flex-col items-start gap-1 rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-50 aria-pressed:bg-sky-50 aria-pressed:text-sky-900">
              <span className="flex items-center gap-2"><span className="size-2 rounded-full border-2" style={{borderColor:config.color,background:active?config.color:'transparent'}}/>{name}</span>
              <strong className="text-xl tabular-nums">{formatTriScore(value)}</strong>
            </button>;
          })}
        </div>
        <ResponsiveContainer width="100%" height={300} minWidth={0}>
          <LineChart data={lineChartData} margin={{ top: 30, right: 30, left: 0, bottom: 10 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
            <XAxis
              dataKey="ano"
              axisLine={false}
              tickLine={false}
              tick={{ fill: '#94a3b8', fontSize: 12, fontWeight: 500 }}
              dy={10}
            />
            <YAxis
              domain={['auto', 'auto']}
              axisLine={false}
              tickLine={false}
              tick={{ fill: '#94a3b8', fontSize: 12 }}
              width={45}
              tickFormatter={(value) => typeof value === 'number' ? formatTriScore(value) : value}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: 'white',
                border: 'none',
                borderRadius: '12px',
                boxShadow: '0 10px 40px rgba(0,0,0,0.12)',
                padding: '12px 16px',
              }}
              formatter={(value) => [typeof value === 'number' ? value.toFixed(1) : value, '']}
              labelStyle={{ fontWeight: 600, marginBottom: 4 }}
            />
            {selectedAreas.map((area) => (
              <Line
                key={area}
                type="monotone"
                dataKey={areaConfig[area]?.dataKey || area}
                stroke={areaConfig[area]?.color || '#3b82f6'}
                strokeWidth={3}
                dot={{ r: 5, fill: areaConfig[area]?.color || '#3b82f6', strokeWidth: 3, stroke: 'white' }}
                activeDot={{ r: 7, strokeWidth: 3 }}
              >
                {selectedAreas.length === 1 && lineChartData.length < 6 && <LabelList
                  dataKey={areaConfig[area]?.dataKey || area}
                  position="top"
                  offset={12}
                  fill="#64748b"
                  fontSize={11}
                  fontWeight={600}
                  formatter={(value) => typeof value === 'number' ? formatTriScore(value) : value}
                />}
              </Line>
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>

      <p className="text-sm text-slate-600">Selecione as áreas para visualizar a série. Os valores acima são de {latestScore?.ano}. A composição das turmas pode variar entre edições.</p>
      </div>
      </TabPanel>

      <TabPanel id="historico" active={activeTab}>
      {/* History Table */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden">
        <div className="px-6 py-5 border-b border-gray-100 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-gray-900">Histórico Completo</h2>
          <span className="text-sm text-gray-500 font-medium">{school.historico.length} anos</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50/80">
              <tr>
                <th className="px-6 py-4 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Ano</th>
                <th className="px-6 py-4 text-center text-xs font-semibold text-gray-500 uppercase tracking-wider">Ranking</th>
                <th className="px-6 py-4 text-right text-xs font-semibold text-gray-500 uppercase tracking-wider">Média</th>
                <th className="px-6 py-4 text-right text-xs font-semibold text-gray-500 uppercase tracking-wider">CN</th>
                <th className="px-6 py-4 text-right text-xs font-semibold text-gray-500 uppercase tracking-wider">CH</th>
                <th className="px-6 py-4 text-right text-xs font-semibold text-gray-500 uppercase tracking-wider">LC</th>
                <th className="px-6 py-4 text-right text-xs font-semibold text-gray-500 uppercase tracking-wider">MT</th>
                <th className="px-6 py-4 text-right text-xs font-semibold text-gray-500 uppercase tracking-wider">RED</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {history?.history.map((h, idx) => {
                const isLatest = idx === (history.history.length - 1);
                return (
                  <tr key={h.ano} className={`hover:bg-gray-50 transition-colors ${isLatest ? 'bg-sky-50/50' : ''}`}>
                    <td className="px-6 py-4 whitespace-nowrap font-semibold text-gray-900">{h.ano}</td>
                    <td className="px-6 py-4 whitespace-nowrap text-center">
                      <span className={`inline-flex items-center px-3 py-1.5 rounded-lg text-xs font-semibold ${
                        isLatest ? 'bg-purple-100 text-purple-700' : 'bg-gray-100 text-gray-600'
                      }`}>
                        #{h.ranking_brasil}
                      </span>
                    </td>
                    <td className={`px-6 py-4 whitespace-nowrap text-right font-bold ${isLatest ? 'text-sky-500' : 'text-gray-900'}`}>
                      {formatTriScore(h.nota_media)}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-right text-gray-600 font-medium">{formatTriScore(h.nota_cn)}</td>
                    <td className="px-6 py-4 whitespace-nowrap text-right text-gray-600 font-medium">{formatTriScore(h.nota_ch)}</td>
                    <td className="px-6 py-4 whitespace-nowrap text-right text-gray-600 font-medium">{formatTriScore(h.nota_lc)}</td>
                    <td className="px-6 py-4 whitespace-nowrap text-right text-gray-600 font-medium">{formatTriScore(h.nota_mt)}</td>
                    <td className="px-6 py-4 whitespace-nowrap text-right text-gray-600 font-medium">{formatTriScore(h.nota_redacao)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
      </TabPanel>

      <TabPanel id="analise" active={activeTab}>
      <DiagnosisEvidence latest={latestScore?.ano} code={codigo_inep} diagnosis={diagnosis} open={openSkills}/>
      <div className="bg-white rounded-2xl shadow-sm border border-indigo-100 overflow-hidden">
        <div className="px-6 py-5 border-b border-indigo-100/50 bg-white/60 backdrop-blur-sm">
          <div className="flex items-center gap-4">
            <div className="h-12 w-12 rounded-xl bg-sky-800 flex items-center justify-center shadow-lg">
              <Brain className="h-6 w-6 text-white" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-gray-900">Análise Inteligente</h2>
              <p className="text-sm text-gray-500">Predições, diagnóstico e recomendações baseadas em ML</p>
            </div>
          </div>
        </div>

        <div className="p-4 sm:p-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-5">

            {/* Prediction Card */}
            <div className="bg-white rounded-xl p-5 shadow-sm border border-gray-100 hover:shadow-md transition-shadow">
              <div className="flex items-center gap-3 mb-4">
                <div className="h-10 w-10 rounded-lg bg-sky-100 flex items-center justify-center">
                  <Target className="h-5 w-5 text-sky-500" />
                </div>
                <h3 className="text-sm font-semibold text-gray-900">
                  Predição {predictionTargetYear || 'próximo ciclo'}
                </h3>
              </div>
              {predictions ? (
                <div className="space-y-3">
                  <div className="text-3xl font-bold text-sky-500">
                    {mediaPresentation?.display_score?.toFixed(1) || predictions.scores.media?.toFixed(1) || 'N/A'}
                  </div>
                  <p className="text-xs text-gray-500 font-medium">
                    {mediaPresentation?.display_mode === 'range'
                      ? `Faixa recomendada para ${predictionTargetYear || 'o próximo ciclo'}`
                      : 'Média estimada'}
                  </p>
                  {mediaPresentation?.display_mode === 'range' ? (
                    <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2">
                      <p className="text-xs font-semibold text-amber-700">
                        {mediaPresentation.badge_text || 'Projeção conservadora'}
                      </p>
                      <p className="mt-1 text-xs text-amber-700">
                        {formatTriScore(mediaPresentation.confidence_interval.low)} - {formatTriScore(mediaPresentation.confidence_interval.high)} pontos
                      </p>
                    </div>
                  ) : (
                    <p className={`text-xs font-medium ${
                      (mediaPresentation?.display_expected_change ?? 0) >= 0 ? 'text-emerald-600' : 'text-red-500'
                    }`}>
                      {(mediaPresentation?.display_expected_change ?? 0) >= 0 ? '+' : ''}
                      {(mediaPresentation?.display_expected_change ?? 0).toFixed(1)} pontos vs. {latestScore?.ano}
                    </p>
                  )}
                  <div className="space-y-1.5 mt-4 pt-3 border-t border-gray-100">
                    {['cn', 'ch', 'lc', 'mt', 'redacao'].map((area) => {
                      const presentation = predictions.areas?.[area];
                      const score = presentation?.display_score ?? predictions.scores[area];
                      if (score === undefined || score === null) return null;
                      return (
                        <div key={area} className="flex justify-between text-xs">
                          <span className="text-gray-500 uppercase font-medium">{area}</span>
                          <span className="font-bold text-gray-700">
                            {formatTriScore(Number(score))}
                            {presentation?.display_mode === 'range' ? ' faixa' : ''}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ) : (
                <div className="flex items-center justify-center h-28">
                  <AnalysisFallback busy={predictionsBusy} reload={reloadPredictions}/>
                </div>
              )}
            </div>

            {/* Diagnosis Card */}
            <div className="bg-white rounded-xl p-5 shadow-sm border border-gray-100 hover:shadow-md transition-shadow">
              <div className="flex items-center gap-3 mb-4">
                <div className="h-10 w-10 rounded-lg bg-purple-100 flex items-center justify-center">
                  <Activity className="h-5 w-5 text-purple-600" />
                </div>
                <h3 className="text-sm font-semibold text-gray-900">Saúde Geral</h3>
              </div>
              {diagnosis ? (
                <div className="space-y-3">
                  <div className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-bold ${
                    diagnosis.overall_health === 'excellent' ? 'bg-green-100 text-green-700' :
                    diagnosis.overall_health === 'good' ? 'bg-sky-100 text-blue-700' :
                    diagnosis.overall_health === 'needs_attention' ? 'bg-yellow-100 text-yellow-700' :
                    'bg-red-100 text-red-700'
                  }`}>
                    {diagnosis.overall_health === 'excellent' ? <CheckCircle className="h-4 w-4" /> :
                     diagnosis.overall_health === 'good' ? <CheckCircle className="h-4 w-4" /> :
                     <AlertTriangle className="h-4 w-4" />}
                    {diagnosis.overall_health === 'excellent' ? 'Excelente' :
                     diagnosis.overall_health === 'good' ? 'Bom' :
                     diagnosis.overall_health === 'needs_attention' ? 'Atenção' : 'Crítico'}
                  </div>
                  <div className="grid grid-cols-2 gap-3 mt-4">
                    <div className="text-center p-3 bg-green-50 rounded-xl">
                      <div className="text-2xl font-bold text-green-600">{diagnosis.health_summary.excellent_areas}</div>
                      <div className="text-xs text-gray-500 font-medium">Excelentes</div>
                    </div>
                    <div className="text-center p-3 bg-red-50 rounded-xl">
                      <div className="text-2xl font-bold text-red-600">{diagnosis.health_summary.critical_areas}</div>
                      <div className="text-xs text-gray-500 font-medium">Críticas</div>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="flex items-center justify-center h-28">
                  <AnalysisFallback busy={diagnosisBusy} reload={reloadDiagnosis}/>
                </div>
              )}
            </div>

            {/* Cluster/Persona Card */}
            <div className="bg-white rounded-xl p-5 shadow-sm border border-gray-100 hover:shadow-md transition-shadow">
              <div className="flex items-center gap-3 mb-4">
                <div className="h-10 w-10 rounded-lg bg-indigo-100 flex items-center justify-center">
                  <Users className="h-5 w-5 text-indigo-600" />
                </div>
                <h3 className="text-sm font-semibold text-gray-900">Perfil</h3>
              </div>
              {cluster ? (
                <div className="space-y-3">
                  <div
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-bold"
                    style={{ backgroundColor: `${cluster.persona.color}20`, color: cluster.persona.color }}
                  >
                    <Sparkles className="h-4 w-4" />
                    {cluster.persona.name}
                  </div>
                  <p className="text-xs text-gray-500 line-clamp-3 mt-3 leading-relaxed">
                    {cluster.persona.description}
                  </p>
                </div>
              ) : (
                <div className="flex items-center justify-center h-28">
                  <AnalysisFallback busy={clusterBusy} reload={reloadCluster}/>
                </div>
              )}
            </div>

            {/* Quick Recommendations Card */}
            <div className="bg-white rounded-xl p-5 shadow-sm border border-gray-100 hover:shadow-md transition-shadow">
              <div className="flex items-center gap-3 mb-4">
                <div className="h-10 w-10 rounded-lg bg-amber-100 flex items-center justify-center">
                  <Lightbulb className="h-5 w-5 text-amber-600" />
                </div>
                <h3 className="text-sm font-semibold text-gray-900">Ações sugeridas</h3>
              </div>
              {recommendations?.quick_wins ? (
                <div className="space-y-3">
                  {recommendations.quick_wins.slice(0, 2).map((qw, idx) => {
                    const topConcepts = qw.content_focus?.top_concepts
                      ?.slice(0, 2)
                      .map((c) => c.concept)
                      .join(', ');
                    return (
                      <div key={idx} className="flex items-start gap-2 text-xs">
                        <ChevronRight className="h-4 w-4 text-amber-500 mt-0.5 flex-shrink-0" />
                        <span className="text-gray-600 leading-relaxed">
                          <span className="font-bold text-gray-900">{qw.area_name}:</span> +{formatTriScore(qw.expected_gain)} pts
                          {topConcepts && (
                            <span className="block text-[10px] text-gray-500 mt-0.5">
                              foco: {topConcepts}
                            </span>
                          )}
                        </span>
                      </div>
                    );
                  })}
                  {recommendations.summary.quick_wins_count > 2 && (
                    <p className="text-xs text-amber-600 font-bold mt-3 pt-2 border-t border-gray-100">
                      +{recommendations.summary.quick_wins_count - 2} mais oportunidades
                    </p>
                  )}
                </div>
              ) : (
                <div className="flex items-center justify-center h-28">
                  <AnalysisFallback busy={recommendationsBusy} reload={reloadRecommendations}/>
                </div>
              )}
            </div>
          </div>

          {/* Priority Areas */}
          {diagnosis?.priority_areas && diagnosis.priority_areas.length > 0 && (
            <div className="mt-6 pt-6 border-t border-indigo-100/50">
              <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
                <AlertTriangle className="h-5 w-5 text-orange-500" />
                Áreas Prioritárias
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {diagnosis.priority_areas.slice(0, 3).map((area) => {
                  const contentGap = diagnosis.content_gaps?.[area.area];
                  return (
                    <div
                      key={area.area}
                      className={`p-4 rounded-xl border ${
                        area.status === 'critical' ? 'bg-red-50 border-red-200' :
                        area.status === 'needs_attention' ? 'bg-yellow-50 border-yellow-200' :
                        'bg-gray-50 border-gray-200'
                      }`}
                    >
                      <div className="flex justify-between items-start">
                        <div>
                          <p className="text-sm font-semibold text-gray-900">{area.area_name}</p>
                          <p className="text-xs text-gray-500 mt-1 font-medium">
                            Score: {formatTriScore(area.school_score)} | Nacional: {formatTriScore(area.national_avg)}
                          </p>
                        </div>
                        <span className={`text-xs font-bold px-2.5 py-1 rounded-lg ${
                          area.gap_to_national < -20 ? 'bg-red-100 text-red-700' :
                          area.gap_to_national < 0 ? 'bg-yellow-100 text-yellow-700' :
                          'bg-green-100 text-green-700'
                        }`}>
                          {area.gap_to_national >= 0 ? '+' : ''}{formatTriScore(area.gap_to_national)}
                        </span>
                      </div>
                      {contentGap && contentGap.top_concepts.length > 0 && (
                        <div className="mt-3 pt-3 border-t border-gray-200/60">
                          <p className="text-[10px] uppercase tracking-wide font-semibold text-gray-500 mb-1.5">
                            Foco provável de gargalo
                          </p>
                          <div className="flex flex-wrap gap-1">
                            {contentGap.top_concepts.slice(0, 4).map((c) => (
                              <span
                                key={c.concept}
                                className="px-2 py-0.5 bg-white/70 text-gray-700 text-[10px] rounded-md border border-gray-200 line-clamp-1"
                                title={`${c.count} itens TRI nesta faixa`}
                              >
                                {c.concept}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Link to full roadmap */}
          <div className="mt-6 pt-5 border-t border-indigo-100/50 flex justify-end">
            <Link
              href={`/schools/${codigo_inep}/roadmap`}
              className="inline-flex items-center gap-2 px-5 py-2.5 text-sm font-semibold text-white bg-gradient-to-r from-sky-400 to-orange-500 rounded-xl hover:from-sky-500 hover:to-orange-600 transition-all shadow-lg hover:shadow-xl"
            >
              Ver plano de melhoria completo
              <ChevronRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </div>
      </TabPanel>

      <TabPanel id="tri" active={activeTab}>
        {/* TRI Analysis Section */}
        <TRIAnalysis codigoInep={codigo_inep} schoolName={school?.nome_escola} />
      </TabPanel>

      <TabPanel id="insights" active={activeTab}>
        {/* BrainX Insights Section */}
        <BrainXInsights codigoInep={codigo_inep} />
      </TabPanel>
    </div>
  );
}

function AnalysisFallback({busy,reload}:{busy:boolean;reload:()=>void}) {
  return <div role="status" className="text-sm text-slate-600">
    {busy ? 'Carregando…' : <>Dados indisponíveis. <button type="button" className="min-h-11 text-sky-800 underline" onClick={()=>reload()}>Tentar novamente</button></>}
  </div>;
}
