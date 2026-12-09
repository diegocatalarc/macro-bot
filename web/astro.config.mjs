// Documentación: https://docs.astro.build/ (v7). Salida estática; i18n con prefijo en ambos idiomas.
import { defineConfig } from "astro/config";

// En GitHub Pages el sitio vive en https://<usuario>.github.io/<repo>/: el workflow define SITE_URL y BASE_PATH.
export default defineConfig({
  site: process.env.SITE_URL || undefined,
  base: process.env.BASE_PATH || "/",
  output: "static",
  i18n: {
    locales: ["es", "en"],
    defaultLocale: "es",
    routing: { prefixDefaultLocale: true },
  },
  build: { format: "directory" },
  compressHTML: true,
});
