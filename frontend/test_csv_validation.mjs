import assert from 'node:assert/strict';
import { validateCsvClient } from './src/csv.js';

assert.match(validateCsvClient(''), /Paste CSV content/);
assert.match(validateCsvClient('   \n  '), /Paste CSV content/);
assert.match(validateCsvClient('post_type,topic,likes,comments,date'), /at least one data row/);
assert.match(validateCsvClient('post_type,topic\nreel,cake'), /Missing required column\(s\): likes, comments, date/);
assert.equal(
  validateCsvClient('post_type,topic,likes,comments,date\nreel,weekend cake offer,45,12,2026-12-16'),
  null
);

console.log('frontend csv validation tests passed');
