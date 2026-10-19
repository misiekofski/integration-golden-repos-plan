// k6 script proving the p95 SLO.
//
// Doc 02 asks for "a k6 script proving the p95 SLO". The number here, the number in
// infra/variables.tf (`p95_latency_ms`), and the number in the latency alert are
// deliberately the same number. If they drift, one of them is lying, and the one
// people will believe is the alert.
//
//   k6 run load/orders.js \
//     -e BASE_URL=https://func-ordersapi-dev.azurewebsites.net \
//     -e TOKEN="$(curl -s -X POST localhost:8080/token | jq -r .access_token)"
//
// Run it against a deployed environment, never against production without saying so
// first. The write path creates real orders.

import http from 'k6/http';
import { check, group } from 'k6';
import { Trend, Rate } from 'k6/metrics';
import { randomSeed } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';
const TOKEN = __ENV.TOKEN || '';

// The SLO. Keep in step with infra/variables.tf:p95_latency_ms.
const P95_BUDGET_MS = Number(__ENV.P95_BUDGET_MS || 500);

const readLatency = new Trend('read_latency', true);
const writeLatency = new Trend('write_latency', true);
const correlationIdPresent = new Rate('correlation_id_present');

export const options = {
  scenarios: {
    // Reads dominate in every API of this shape, so the load profile should too.
    // A 50/50 read/write test measures a system nobody operates.
    browse: {
      executor: 'ramping-vus',
      exec: 'browse',
      startVUs: 1,
      stages: [
        { duration: '30s', target: 20 },
        { duration: '1m', target: 20 },
        { duration: '30s', target: 0 },
      ],
      gracefulRampDown: '10s',
    },
    write: {
      executor: 'constant-vus',
      exec: 'placeOrder',
      vus: 3,
      duration: '2m',
      startTime: '10s',
    },
  },

  thresholds: {
    // `abortOnFail` on the error rate: if the service is broken there is no point
    // spending two minutes measuring how slowly it is broken.
    http_req_failed: [{ threshold: 'rate<0.01', abortOnFail: true, delayAbortEval: '20s' }],

    // The SLO itself, split by operation class. A single aggregate p95 lets a fast
    // read path hide a slow write path.
    read_latency: [`p(95)<${P95_BUDGET_MS}`],
    write_latency: [`p(95)<${P95_BUDGET_MS * 2}`],

    // Every response must be traceable. This is as much a part of the contract as
    // the status code, and it is cheap to assert.
    correlation_id_present: ['rate>0.99'],

    'http_req_duration{expected_response:true}': [`p(99)<${P95_BUDGET_MS * 4}`],
  },
};

function headers(extra) {
  return Object.assign(
    {
      'Content-Type': 'application/json',
      Authorization: TOKEN ? `Bearer ${TOKEN}` : undefined,
      // Tagging the load test's own traffic means it can be excluded from the
      // dashboards afterwards, instead of being mistaken for a traffic spike.
      'X-Correlation-Id': `k6-${__VU}-${__ITER}`,
    },
    extra || {},
  );
}

function recordCorrelation(response) {
  correlationIdPresent.add(response.headers['X-Correlation-Id'] !== undefined);
}

export function setup() {
  randomSeed(20261001);

  const health = http.get(`${BASE_URL}/health`);
  if (health.status !== 200) {
    throw new Error(`${BASE_URL} is not healthy (status ${health.status}); aborting.`);
  }

  // One customer and one product for the whole run. Creating them per iteration
  // would measure customer creation, which is not what this test is about.
  const stamp = Date.now();
  const customer = http.post(
    `${BASE_URL}/v1/customers`,
    JSON.stringify({ email: `k6-${stamp}@example.com`, displayName: `k6 ${stamp}` }),
    { headers: headers() },
  );
  const product = http.post(
    `${BASE_URL}/v1/products`,
    JSON.stringify({ sku: `K6-${stamp}`, name: 'Load test widget', unitPrice: '19.99' }),
    { headers: headers() },
  );

  if (customer.status !== 201 || product.status !== 201) {
    throw new Error(
      `setup failed: customer=${customer.status} product=${product.status}. ` +
        'Check the token has Orders.Write.',
    );
  }

  return { customerId: customer.json('id'), productId: product.json('id') };
}

export function browse(data) {
  group('read path', () => {
    const list = http.get(`${BASE_URL}/v1/orders?limit=25`, { headers: headers() });
    readLatency.add(list.timings.duration);
    recordCorrelation(list);

    check(list, {
      'list returns 200': (r) => r.status === 200,
      'list returns the shared envelope': (r) => r.json('pageInfo') !== undefined,
    });

    // Follow the cursor rather than requesting page one repeatedly: deep paging is
    // where offset pagination falls over, and the whole point of the cursor is that
    // it does not.
    const next = list.json('pageInfo.nextCursor');
    if (next) {
      const page2 = http.get(
        `${BASE_URL}/v1/orders?limit=25&cursor=${encodeURIComponent(next)}`,
        { headers: headers() },
      );
      readLatency.add(page2.timings.duration);
      check(page2, { 'cursor page returns 200': (r) => r.status === 200 });
    }

    const products = http.get(`${BASE_URL}/v1/products?active=true&limit=25`, {
      headers: headers(),
    });
    readLatency.add(products.timings.duration);
    check(products, { 'products return 200': (r) => r.status === 200 });
  });
}

export function placeOrder(data) {
  group('write path', () => {
    const created = http.post(
      `${BASE_URL}/v1/orders`,
      JSON.stringify({ customerId: data.customerId }),
      { headers: headers() },
    );
    writeLatency.add(created.timings.duration);
    recordCorrelation(created);

    if (!check(created, { 'order created': (r) => r.status === 201 })) {
      return;
    }

    const orderId = created.json('id');

    const line = http.post(
      `${BASE_URL}/v1/orders/${orderId}/lines`,
      JSON.stringify({ productId: data.productId, quantity: 2 }),
      { headers: headers() },
    );
    writeLatency.add(line.timings.duration);
    check(line, { 'line added': (r) => r.status === 201 });

    const placed = http.put(
      `${BASE_URL}/v1/orders/${orderId}/status`,
      JSON.stringify({ status: 'PLACED' }),
      { headers: headers() },
    );
    writeLatency.add(placed.timings.duration);
    check(placed, { 'order placed': (r) => r.status === 200 });

    // The asynchronous path, under load: it must return 202 immediately rather than
    // waiting for the export. If this ever starts taking as long as the export, the
    // 202 has stopped meaning anything.
    const exported = http.post(
      `${BASE_URL}/v1/orders/${orderId}/exports`,
      JSON.stringify({ format: 'csv' }),
      { headers: headers() },
    );
    check(exported, {
      'export accepted with 202': (r) => r.status === 202,
      'export returns a status URL': (r) => r.headers['Location'] !== undefined,
      'export returns quickly': (r) => r.timings.duration < P95_BUDGET_MS,
    });
  });
}

export function handleSummary(data) {
  const p95Read = data.metrics.read_latency ? data.metrics.read_latency.values['p(95)'] : 0;
  const p95Write = data.metrics.write_latency ? data.metrics.write_latency.values['p(95)'] : 0;

  const verdict = p95Read < P95_BUDGET_MS ? 'MET' : 'MISSED';

  return {
    stdout: [
      '',
      `SLO (p95 read < ${P95_BUDGET_MS}ms): ${verdict}`,
      `  read  p95 = ${p95Read.toFixed(1)}ms`,
      `  write p95 = ${p95Write.toFixed(1)}ms`,
      '',
      'Keep this budget in step with infra/variables.tf:p95_latency_ms and the',
      'latency alert in infra/monitoring.tf. Three numbers, one SLO.',
      '',
    ].join('\n'),
    'load/summary.json': JSON.stringify(data, null, 2),
  };
}
