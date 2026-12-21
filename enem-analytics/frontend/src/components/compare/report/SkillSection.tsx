import { fmt, pct, pp, skillId, type Skill } from '@/lib/skill-evidence';
import type { ReportData } from './types';

function measure(s: Skill, year: number) {
  return (
    <>
      <b>{pct(s.performance)}</b>
      {year >= 2025 && (
        <>
          <br />
          {fmt(s.n_participantes, 0)} participantes · {s.n_itens} itens
          <br />
          95%: {pct(s.limite_inf_95)} a {pct(s.limite_sup_95)}
        </>
      )}
    </>
  );
}

export function SkillSection({ data }: { data: ReportData }) {
  const { skills, baseYear } = data;
  return (
    <>
      <div className="sec">Habilidades observadas · ENEM {baseYear}</div>
      {!skills ? (
        <p>Consulta de habilidades indisponível nesta emissão.</p>
      ) : !skills.length ? (
        <p>Não há indicadores comparáveis nas duas escolas nesta edição.</p>
      ) : (
        <>
          <p>
            Maiores diferenças absolutas entre as escolas ({Math.min(6, skills.length)} de {skills.length}
            ). A − B em pontos percentuais. Brasil: escolas cobertas pelo ranking na mesma edição.
          </p>
          <table>
            <thead>
              <tr>
                <th>Habilidade</th>
                <th>Escola A</th>
                <th>Escola B</th>
                <th>Brasil</th>
                <th>A − B</th>
              </tr>
            </thead>
            <tbody>
              {skills.slice(0, 6).map(({ left, right, diff }) => (
                <tr key={skillId(left)}>
                  <td style={{ width: '34%' }}>
                    <b>{skillId(left)}</b> · {left.descricao}
                  </td>
                  <td>{measure(left, baseYear)}</td>
                  <td>{measure(right, baseYear)}</td>
                  <td>{pct(left.national_avg)}</td>
                  <td>{pp(diff)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted">
            {baseYear < 2025
              ? 'Série histórica sem contagens ou limites publicados.'
              : 'Apenas indicadores comparáveis com pelo menos dez participantes e dois itens em cada escola. Limites de 95% relativos ao percentual de acertos, não à nota TRI.'}{' '}
            Diferenças observadas não comprovam domínio ou deficiência.
          </p>
        </>
      )}
    </>
  );
}
