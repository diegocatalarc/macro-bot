// Prefija rutas internas con la base del sitio (GitHub Pages sirve el proyecto en /<repo>/).
// La base viene de astro.config.mjs (variable BASE_PATH en el workflow; "/" en local).
const BASE = import.meta.env.BASE_URL.replace(/\/$/, "");
export const url = (path) => `${BASE}${path.startsWith("/") ? path : `/${path}`}`;
