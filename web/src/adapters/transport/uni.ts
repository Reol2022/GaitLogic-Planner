import type { Transport, HttpResponse } from './types';

export function createUniTransport(): Transport {
  return { request(options) {
    let task: { abort(): void } | null = null;
    let rejectPending: (error: unknown) => void = () => {};
    let finished = false;
    const promise = new Promise<HttpResponse>((resolve, reject) => {
      rejectPending = reject;
      // PATCH is part of the server contract. Preserve it on the wire and never retry a write as POST.
      const request = uni.request as (options: Omit<UniApp.RequestOptions, 'method'> & {method: string}) => UniApp.RequestTask
      task = request({ url: options.url, method: options.method, data: options.data as UniApp.RequestOptions['data'],
        header: options.headers, timeout: options.timeout, sslVerify: true,
        success(result: { statusCode: number; data: unknown; header?: Record<string, unknown> }) {
          finished = true; resolve({ status: result.statusCode, data: result.data, headers: result.header });
        },
        fail(error: { errCode?: number; errMsg?: string }) {
          finished = true;
          // Never propagate upstream diagnostic strings, URLs, payloads or credentials.
          reject(new Error(error.errCode === 5 || (error.errMsg || '').toLowerCase().includes('timeout') ? 'TIMEOUT' : 'NETWORK'));
        },
        complete() { task = null; },
      });
    });
    return { promise, cancel() { if (!finished) { finished = true; task?.abort(); rejectPending(new Error('CANCELLED')); } } };
  } };
}
