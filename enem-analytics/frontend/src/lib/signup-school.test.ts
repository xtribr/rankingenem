import { describe, expect, it } from 'vitest';

import { MAX_SCHOOL_QUERY, normalizeSchoolQuery } from './signup-school';

describe('normalizeSchoolQuery', () => {
  it.each([null, '', '   '])('retorna vazio para %s', (value) => {
    expect(normalizeSchoolQuery(value)).toBe('');
  });

  it('preserva nome simples e acentuado', () => {
    expect(normalizeSchoolQuery('  Colégio São José  ')).toBe('Colégio São José');
  });

  it('colapsa espaços repetidos', () => {
    expect(normalizeSchoolQuery('Escola    Estadual\t\tCentral')).toBe('Escola Estadual Central');
  });

  it('troca caracteres de controle por espaço', () => {
    expect(normalizeSchoolQuery('Escola\u0000Teste\u007f')).toBe('Escola Teste');
  });

  it('preserva código INEP numérico', () => {
    expect(normalizeSchoolQuery('31350664')).toBe('31350664');
  });

  it('limita a 200 caracteres Unicode sem quebrar acentos', () => {
    const value = 'á'.repeat(250);
    const normalized = normalizeSchoolQuery(value);
    expect(Array.from(normalized)).toHaveLength(MAX_SCHOOL_QUERY);
    expect(normalized).toBe('á'.repeat(200));
  });

  it('trata marcação HTML como texto', () => {
    expect(normalizeSchoolQuery('<script>alert(1)</script>')).toBe('<script>alert(1)</script>');
  });

  it('lida com URLSearchParams incluindo espaços, +, %, & e parâmetros repetidos', () => {
    const params = new URLSearchParams(
      'escola=Escola+Teste%20A%26B%2520&escola=Outra%20Escola',
    );
    const first = normalizeSchoolQuery(params.get('escola'));
    expect(first).toBe('Escola Teste A&B%20');
    expect(params.get('escola')).toBe('Escola Teste A&B%20');
  });

  it('não realiza dupla decodificação', () => {
    const params = new URLSearchParams('escola=%2520Escola%2520');
    expect(normalizeSchoolQuery(params.get('escola'))).toBe('%20Escola%20');
  });
});
