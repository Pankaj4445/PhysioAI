import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwind()],
  server: {
    proxy: { "/api": process.env.PHYSIO_API_PROXY ?? "http://127.0.0.1:8002" },
  },
  build: {
    rollupOptions: {
      output: { manualChunks: { charts: ["recharts"] } },
    },
  },
});
