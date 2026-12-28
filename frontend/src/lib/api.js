const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;

if (!BACKEND_URL) {
  throw new Error("REACT_APP_BACKEND_URL is not set");
}

async function get(path, signal) {
  const response = await fetch(`${BACKEND_URL}/api${path}`, { signal, cache: "no-store" });
  if (!response.ok) {
    throw new Error("Request failed");
  }
  return response.json();
}

export const getHealth = (signal) => get("/health", signal);

export const getCurrentShift = (signal) => get("/shifts/current", signal);
