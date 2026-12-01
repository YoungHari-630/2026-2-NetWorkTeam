/* Centralized HTTP adapter for the APIs currently implemented by FastAPI. */
"use strict";
window.NetworkApi = Object.freeze({
  // Same-origin deployments work without configuration; the local static
  // server at :5500 uses the API on :8000. Override before this script loads.
  baseUrl: window.ROUTE_LAB_API_BASE_URL ||
    (/^(localhost|127\.0\.0\.1)$/.test(window.location.hostname)
      ? `${window.location.protocol}//${window.location.hostname}:8000`
      : window.location.origin),
  async request(path, options = {}, timeoutMessage = () => "Network request failed") {
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 5000);
    try {
      const response = await fetch(this.baseUrl + path, {
        ...options,
        signal: controller.signal,
        headers: {
          ...(options.body ? { "Content-Type": "application/json" } : {}),
          ...options.headers,
        },
      });
      let body;
      try { body = await response.json(); } catch { body = {}; }
      if (!response.ok) {
        const error = new Error(typeof body.detail === "string" ? body.detail : body.detail?.message || `HTTP ${response.status}`);
        error.status = response.status;
        error.category = body.detail?.category;
        throw error;
      }
      return body;
    } catch (error) {
      if (error.name === "AbortError") throw new Error(timeoutMessage());
      throw error;
    } finally {
      window.clearTimeout(timeoutId);
    }
  },
});
