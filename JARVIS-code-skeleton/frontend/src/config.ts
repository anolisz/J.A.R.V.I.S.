/** Where the backend listens. Override with VITE_BACKEND_URL (e.g. in frontend/.env.local). */
export const BACKEND_URL = (import.meta.env.VITE_BACKEND_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

/** Used until /api/health reports the real limit. */
export const DEFAULT_MAX_MESSAGE_CHARS = 6000;
