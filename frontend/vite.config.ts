import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 4300,
    strictPort: true,
    // The API runs beside the dev server, so the browser sees one origin and needs no CORS.
    proxy: { "/api": "http://127.0.0.1:8000" },
    // Questions, rules and samples are shared with the Python version.
    fs: { allow: [".", "../shared"] },
  },
  preview: { host: "127.0.0.1", port: 4300, strictPort: true },
  test: { environment: "jsdom", maxWorkers: 4, testTimeout: 20_000 },
});
