#!/usr/bin/env node
/**
 * End-to-end check of a running OwlMate stack (local or staging).
 *
 *   GATEWAY_URL=http://localhost:8080 SUPABASE_JWT_SECRET=... node scripts/smoke-test.mjs
 *
 * Mints a test student session with SUPABASE_JWT_SECRET (HS256 dev setups only), then
 * browses questions, answers an MCQ, and reads progress back through the gateway.
 * Set DATA_SERVICE_URL too, to confirm the data service rejects calls without a service token.
 */
import { createHmac, randomUUID } from 'node:crypto';

const gateway = process.env.GATEWAY_URL ?? 'http://localhost:8080';
const secret = process.env.SUPABASE_JWT_SECRET;
const issuer = process.env.SUPABASE_URL ? `${process.env.SUPABASE_URL.replace(/\/$/, '')}/auth/v1` : undefined;
if (!secret) throw new Error('SUPABASE_JWT_SECRET is required to mint a test session');

const b64url = (o) => Buffer.from(JSON.stringify(o)).toString('base64url');
function devUserToken(sub, role) {
  const now = Math.floor(Date.now() / 1000);
  const body = `${b64url({ alg: 'HS256', typ: 'JWT' })}.${b64url({
    sub, aud: 'authenticated', iat: now, exp: now + 600, ...(issuer ? { iss: issuer } : {}), app_metadata: { role },
  })}`;
  return `${body}.${createHmac('sha256', secret).update(body).digest('base64url')}`;
}

let failures = 0;
function check(name, ok, detail = '') {
  console.log(`${ok ? '✓' : '✗'} ${name}${detail ? `  ${detail}` : ''}`);
  if (!ok) failures++;
}

async function call(method, path, { token, body } = {}) {
  const res = await fetch(`${gateway}${path}`, {
    method,
    headers: { 'content-type': 'application/json', ...(token ? { authorization: `Bearer ${token}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  return { status: res.status, body: await res.json().catch(() => null) };
}

const student = randomUUID();
const token = devUserToken(student, 'student');

const health = await call('GET', '/healthz');
check('gateway is up', health.status === 200);

const list = await call('GET', '/v1/questions?grade=6&subject=social-science&chapter=8');
const questions = list.body?.questions ?? [];
check('lists questions', list.status === 200 && questions.length > 0, `${questions.length} questions`);
check('list hides answers', questions.every((q) => !('correct_answer' in q) && !('marking_rubric' in q)));

const mcq = questions.find((q) => q.type === 'mcq');
const anon = await call('POST', '/v1/attempts', { body: { question_id: mcq.id, answer: 'A' } });
check('attempt without sign-in is rejected', anon.status === 401, `${anon.status}`);

const forged = await call('POST', '/v1/attempts', { token: `${token.slice(0, -4)}AAAA`, body: { question_id: mcq.id, answer: 'A' } });
check('forged session is rejected', forged.status === 401, `${forged.status}`);

const attempt = await call('POST', '/v1/attempts', { token, body: { question_id: mcq.id, answer: 'A' } });
check('student can answer an MCQ', attempt.status === 201, `${attempt.status} ${JSON.stringify(attempt.body)}`);

const progress = await call('GET', '/v1/me/progress', { token });
const row = progress.body?.mastery?.[0];
check('progress reflects the attempt', progress.status === 200 && row?.attempts_count === 1, JSON.stringify(row));

const other = await call('GET', `/v1/students/${randomUUID()}/progress`, { token });
check("student can't read another student's progress", other.status === 403, `${other.status}`);

const parent = await call('POST', '/v1/admin/questions/generate', { token, body: {} });
check('non-admin cannot generate questions', parent.status === 403, `${parent.status}`);

if (process.env.DATA_SERVICE_URL) {
  const direct = await fetch(`${process.env.DATA_SERVICE_URL}/internal/v1/questions?grade=6&subject=social-science`);
  check('data service rejects calls without a service token', direct.status === 401, `${direct.status}`);
}

console.log(failures ? `\n${failures} check(s) failed` : '\nAll checks passed');
process.exit(failures ? 1 : 0);
