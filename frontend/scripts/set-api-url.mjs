import { readFileSync, writeFileSync } from 'node:fs';

const apiBaseUrl = (process.env.API_BASE_URL || '').trim().replace(/\/+$/, '');
if (!apiBaseUrl) {
  console.log('API_BASE_URL not set; keeping default relative /api/v1.');
  process.exit(0);
}

const targetPath = 'src/environments/environment.prod.ts';
const content = readFileSync(targetPath, 'utf8');
const updated = content.replace("apiBaseUrl: '/api/v1'", `apiBaseUrl: ${JSON.stringify(apiBaseUrl)}`);

if (updated === content) {
  console.warn(`WARN: Did not find apiBaseUrl placeholder in ${targetPath}`);
} else {
  writeFileSync(targetPath, updated, 'utf8');
  console.log(`Configured production apiBaseUrl: ${apiBaseUrl}`);
}
