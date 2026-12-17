export const REQUIRED_CSV_COLUMNS = ['post_type', 'topic', 'likes', 'comments', 'date'];

export function validateCsvClient(text) {
  const trimmed = (text || '').trim();
  if (!trimmed) {
    return 'Paste CSV content before importing. Required columns: post_type, topic, likes, comments, date.';
  }
  const lines = trimmed.split(/\r?\n/).filter((line) => line.trim() !== '');
  if (lines.length < 2) {
    return 'Include a header row and at least one data row.';
  }
  const headers = lines[0].split(',').map((h) => h.trim());
  const missing = REQUIRED_CSV_COLUMNS.filter((col) => !headers.includes(col));
  if (missing.length > 0) {
    return `Missing required column(s): ${missing.join(', ')}.`;
  }
  return null;
}
