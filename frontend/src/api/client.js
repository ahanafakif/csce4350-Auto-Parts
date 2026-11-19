// Small fetch wrapper: always returns { ok, status, data } and never throws.
import { csrfFetch as fetch } from "./csrfFetch";
export async function api(path, options = {}) {
  try {
    const response = await fetch(path, {
      ...options,
      headers: options.body
        ? { "Content-Type": "application/json", ...options.headers }
        : options.headers,
      body: options.body ? JSON.stringify(options.body) : undefined,
    });
    let data = null;
    try {
      data = await response.json();
    } catch {
      // empty or non-JSON body
    }
    return { ok: response.ok, status: response.status, data };
  } catch {
    return {
      ok: false,
      status: 0,
      data: { error: "Unable to connect to the server." },
    };
  }
}

export const errorText = (result, fallback) => result?.data?.error || fallback;
