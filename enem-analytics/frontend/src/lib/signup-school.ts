export const MAX_SCHOOL_QUERY = 200;

export function normalizeSchoolQuery(
  value: string | null,
): string {
  if (!value) return '';

  return Array.from(
    value
      .replace(/[\u0000-\u001f\u007f]/g, ' ')
      .replace(/\s+/g, ' ')
      .trim(),
  )
    .slice(0, MAX_SCHOOL_QUERY)
    .join('')
    .trim();
}
