import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// In development the API runs on :8000; these paths are proxied so the app and
// the API share an origin (no CORS, same as production behind nginx).
const proxied = ["/api", "/evaluate", "/health", "/rag", "/teacher-documents", "/ocr", "/dataset"];

export default defineConfig(({ mode }) => {
  // 127.0.0.1, not "localhost": uvicorn binds IPv4 by default, and "localhost" may resolve to
  // ::1 where another local service can be listening on the same port.
  const api = loadEnv(mode, ".", "VITE_").VITE_API_PROXY || "http://127.0.0.1:8000";
  return {
    plugins: [react(), tailwindcss()],
    server: {
      port: 5173,
      proxy: Object.fromEntries(proxied.map((path) => [path, { target: api, changeOrigin: true }])),
    },
  };
});
