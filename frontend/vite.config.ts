import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        configure(proxy) {
          proxy.on("proxyReq", (request) => {
            request.removeHeader("x-forwarded-proto");
            request.removeHeader("x-forwarded-for");
            request.removeHeader("x-forwarded-host");
            request.removeHeader("forwarded");
          });
        },
      },
    },
  },
});
