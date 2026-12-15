import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development Vite proxies the API and the card images to the Python
// server on 8000, so there is only one origin to think about.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/media": "http://127.0.0.1:8000",
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});
