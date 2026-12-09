// Emit Vercel's Build Output API v3 without installing the Python backend.
import { mkdir, copyFile, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const rawBackend = process.env.BACKEND_URL;
if (!rawBackend) throw new Error("Set BACKEND_URL to your Render HTTPS origin in Vercel, then redeploy.");
const backend = new URL(rawBackend);
if (backend.protocol !== "https:" || backend.username || backend.password ||
    backend.pathname !== "/" || backend.search || backend.hash) {
  throw new Error("BACKEND_URL must be an HTTPS origin, such as https://rollcall-backend.onrender.com.");
}
const websocket = `wss://${backend.host}`;
const output = resolve(root, ".vercel/output");
await mkdir(resolve(output, "static/static"), { recursive: true });
for (const file of ["app.js", "styles.css"]) {
  await copyFile(resolve(root, "app/static", file), resolve(output, "static/static", file));
}
await copyFile(resolve(root, "app/static/index.html"), resolve(output, "static/index.html"));
const headers = {
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "Permissions-Policy": "camera=(self), microphone=()",
  "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; " +
    "img-src 'self' blob: data:; media-src 'self' blob:; " +
    `connect-src 'self' ${websocket}; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`,
};
await writeFile(resolve(output, "config.json"), JSON.stringify({
  version: 3,
  routes: [
    { src: "/(.*)", headers, continue: true },
    { src: "/api/(.*)", dest: `${backend.origin}/api/$1` },
    { handle: "filesystem" },
  ],
}, null, 2) + "\n");
console.log(`Frontend built. API: ${backend.origin}; camera: ${websocket}`);
