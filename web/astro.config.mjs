// Documentación: https://docs.astro.build/ (v7). Salida estática; i18n con prefijo en ambos idiomas.
import { defineConfig } from "astro/config";

export default defineConfig({
  output: "static",
  i18n: {
    locales: ["es", "en"],
    defaultLocale: "es",
    routing: { prefixDefaultLocale: true },
  },
  build: { format: "directory" },
  compressHTML: true,
});
