import { defineConfig } from "vite";

// In dev, proxy API calls to the FastAPI server (uvicorn on :8000).
export default defineConfig({
  server: { proxy: { "/v1": "http://127.0.0.1:8000" } },
  build: { sourcemap: false, target: "es2022" },
  test: { environment: "jsdom" },
});
