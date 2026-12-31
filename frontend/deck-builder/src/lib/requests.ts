/* JSON requests to the app. The CSRF token is added by csrf.js, which wraps window.fetch
 * for every same-origin write (docs/dev/security.md). */

/** The message to show for a failed answer: the server's own text, else the fallback.
 *  The server never puts exception text in it (docs/dev/security.md). */
export function failureMessage(body: unknown, fallback: string): string {
    if (body !== null && typeof body === 'object' && 'message' in body) {
        const message = (body as { message: unknown }).message;
        if (typeof message === 'string' && message.trim() !== '') return message;
    }
    return fallback;
}

/** A request that failed; `message` is safe to show. */
export class RequestFailed extends Error {}

/** POST a JSON body and return the JSON answer; throws RequestFailed on any failure. */
export async function postJson<T>(
    url: string,
    body: unknown,
    signal: AbortSignal,
    fallback: string,
): Promise<T> {
    let response: Response;
    try {
        response = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
            body: JSON.stringify(body),
            signal,
        });
    } catch (error) {
        if (signal.aborted) throw error;
        throw new RequestFailed(fallback);
    }
    const answer: unknown = await response.json().catch(() => null);
    const failed =
        !response.ok ||
        answer === null ||
        (typeof answer === 'object' && 'success' in answer && answer.success === false);
    if (failed) throw new RequestFailed(failureMessage(answer, fallback));
    return answer as T;
}

/** GET a JSON answer; throws RequestFailed on any failure (an abort is rethrown as is). */
export async function getJson<T>(url: string, signal: AbortSignal, fallback: string): Promise<T> {
    let response: Response;
    try {
        response = await fetch(url, { headers: { Accept: 'application/json' }, signal });
    } catch (error) {
        if (signal.aborted) throw error;
        throw new RequestFailed(fallback);
    }
    const answer: unknown = await response.json().catch(() => null);
    if (!response.ok || answer === null) throw new RequestFailed(failureMessage(answer, fallback));
    return answer as T;
}
