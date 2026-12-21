import { describe, expect, it } from 'vitest';
import {
  comparable,
  evidenceLabel,
  pairedSkills,
  pct,
  pp,
  schoolRows,
  visible,
  type Skill,
  type SkillReport,
} from './skill-evidence';

const sample: Skill = {
  area: 'MT',
  skill_num: 2,
  descricao: 'Exemplo',
  performance: 50,
  evidence: 'eligible',
  n_participantes: 10,
  n_itens: 2,
  n_avaliacoes: 20,
  n_acertos: 10,
  limite_inf_95: 5,
  limite_sup_95: 95,
  national_avg: 40,
  diff: 10,
};
const report = (codigo_inep: string, row = sample): SkillReport => ({
  codigo_inep,
  ano: 2025,
  total_skills: 1,
  worst_overall: [row],
  by_area: { MT: [row] },
});

describe('Publicação dos indicadores', () => {
  it('distingue ausência de zero e normaliza pontos percentuais', () => {
    expect([pct(null), pct(0), pp(-0.0001), pp(1.2)]).toEqual(['—', '0,0%', '0,0 p.p.', '+1,2 p.p.']);
  });
  it.each([
    { n_participantes: 9 },
    { n_acertos: 22 },
    { limite_inf_95: 51 },
    { limite_sup_95: undefined },
    { performance: 49 },
    { evidence: 'suppressed' as const },
  ])('não publica uma linha inválida %o', (change) => {
    expect(schoolRows(report('a', { ...sample, ...change }))).toHaveLength(0);
  });
  it('preserva a série anterior sem fabricar contagens', () => {
    const row = { ...sample, evidence: undefined, n_participantes: undefined };
    expect(evidenceLabel(row, 2024)).toBe('Histórico');
    expect(visible(row, 2024)).toBe(true);
    expect(visible(row, 2025)).toBe(false);
  });
  it('não confunde valores descritivos com comparáveis', () => {
    const only = { ...sample, n_itens: 1, n_avaliacoes: 10, n_acertos: 5 };
    expect(visible(only, 2025)).toBe(true);
    expect(comparable(only, 2025)).toBe(false);
    expect(comparable({ ...sample, evidence: 'pending_review' }, 2025, true)).toBe(false);
    const rows = schoolRows({ ...report('a'), by_area: {}, descriptive_only: [sample] });
    expect(rows[0].diff).toBeNull();
  });
  it('calcula escola A menos escola B e não duplica worst_overall', () => {
    const pairs = pairedSkills(
      report('a'),
      report('b', { ...sample, n_acertos: 12, performance: 60, diff: 20 }),
    );
    expect(pairs.map((x) => x.diff)).toEqual([-10]);
  });
  it('recusa referências, escolas ou edições incompatíveis', () => {
    const a = report('a'),
      b = report('b');
    expect(pairedSkills(a, a)).toEqual([]);
    expect(pairedSkills(a, { ...b, ano: 2024 })).toEqual([]);
    expect(pairedSkills(a, report('b', { ...sample, national_avg: 45, diff: 5 }))).toEqual([]);
  });
});
