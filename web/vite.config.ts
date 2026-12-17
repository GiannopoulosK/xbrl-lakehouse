import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The browser only ever calls this server: /api goes on to the FastAPI backend
// (make api), so no cross-origin setup is needed.
const api = process.env.API_URL ?? "http://localhost:8010";
const proxy = {
  "/api": { target: api, rewrite: (path: string) => path.replace(/^\/api/, "") },
};

export default defineConfig({
  plugins: [react()],
  server: { port: 5180, strictPort: true, proxy },
  preview: { port: 5180, strictPort: true, proxy },
  test: { environment: "jsdom", restoreMocks: true },
});
