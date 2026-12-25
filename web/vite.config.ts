import { resolve } from "node:path";
import { defineConfig } from "vite";

export default defineConfig({
  server: {
    host: "127.0.0.1",
    port: 4180,
    strictPort: true,
    proxy: {
      "/api": "http://127.0.0.1:8010",
      "/operator": "http://127.0.0.1:8010",
      "/healthz": "http://127.0.0.1:8010",
    },
  },
  preview: {
    host: "127.0.0.1",
    port: 4180,
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rollupOptions: {
      input: {
        index: resolve(__dirname, "index.html"),
        "operator-ui": resolve(__dirname, "operator-ui.html"),
      },
    },
  },
});
