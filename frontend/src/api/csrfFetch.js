let pendingToken = null;

function getToken() {
  // Share a token request if multiple actions begin simultaneously.
  if (!pendingToken) {
    pendingToken = window
      .fetch("/api/csrf-token", {
        credentials: "same-origin",
        cache: "no-store",
      })
      .then(async (response) => {
        const data = await response.json();

        if (!response.ok || typeof data.csrf_token !== "string") {
          throw new Error("Unable to obtain a security token.");
        }

        return data.csrf_token;
      })
      .finally(() => {
        pendingToken = null;
      });
  }

  return pendingToken;
}

export async function csrfFetch(path, options = {}) {
  const url = new URL(path, window.location.origin);
  const method = (options.method ?? "GET").toUpperCase();

  if (
    url.origin !== window.location.origin ||
    !url.pathname.startsWith("/api/")
  ) {
    throw new Error(
      "This request helper only supports this application's API.",
    );
  }

  const headers = new Headers(options.headers);

  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const token = await getToken();
    headers.set("X-CSRF-Token", token);
  }

  return window.fetch(url, {
    ...options,
    headers,
    credentials: "same-origin",
  });
}
