import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const polishModel = createRequire(import.meta.url).resolve(
  "@tesseract.js-data/pol/4.0.0_best_int/pol.traineddata.gz",
);

export default defineConfig({
  plugins: [
    react(),
    {
      name: "local-ocr-language",
      configureServer(server) {
        server.middlewares.use(
          "/ocr/pol.traineddata.gz",
          (_request, response) => {
            response.setHeader("Content-Type", "application/octet-stream");
            response.end(readFileSync(polishModel));
          },
        );
      },
      generateBundle() {
        this.emitFile({
          type: "asset",
          fileName: "ocr/pol.traineddata.gz",
          source: readFileSync(polishModel),
        });
      },
    },
  ],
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
