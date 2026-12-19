// tvl-work1 - dedicated Worker for https://work1.trillionverselabs.com/
// Serves the static prototype from R2 bucket tvl-backups, prefix _site/work1.
// No auth at the Worker level: Cloudflare Access gates the hostname.
// This Worker only serves the allowed static paths.

const PREFIX = "_site/work1";
const ALLOWED = new Set(["/", "/index.html", "/instruct", "/instruct.html", "/gate.js", "/last_run.json", "/robots.txt"]);

const baseHeaders = () => {
  const h = new Headers();
  h.set("X-Robots-Tag", "noindex, nofollow");
  h.set("X-Content-Type-Options", "nosniff");
  h.set("Referrer-Policy", "no-referrer");
  h.set("X-Frame-Options", "DENY");
  h.set("Permissions-Policy", "interest-cohort=()");
  return h;
};

const send = (body, status, type, cache) => {
  const h = baseHeaders();
  h.set("Content-Type", type || "text/plain; charset=utf-8");
  h.set("Cache-Control", cache || "no-store");
  return new Response(body, { status: status, headers: h });
};

const contentType = (key) => key.endsWith(".json")
  ? "application/json; charset=utf-8"
  : key.endsWith(".js")
    ? "application/javascript; charset=utf-8"
    : key.endsWith(".css")
      ? "text/css; charset=utf-8"
      : "text/html; charset=utf-8";

async function page(p) {
  const key = p === "/" ? PREFIX + "/index.html" : PREFIX + p;
  const obj = await SITE.get(key);
  if (!obj) return send("not found", 404, "text/plain; charset=utf-8");
  const body = await obj.arrayBuffer();
  const h = baseHeaders();
  h.set("Content-Type", contentType(key));
  h.set("Cache-Control", "public, max-age=60");
  h.set("Content-Security-Policy",
    "default-src 'none'; style-src 'unsafe-inline'; script-src 'self' 'unsafe-inline'; " +
    "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'");
  return new Response(body, { status: 200, headers: h });
}

async function handle(req) {
  const url = new URL(req.url);
  const p = decodeURIComponent(url.pathname);
  const path = p === "/instruct" ? "/instruct.html" : p;
  if (req.method !== "GET" && req.method !== "HEAD") {
    return send("method not allowed", 405, "text/plain; charset=utf-8");
  }
  if (p === "/robots.txt") {
    return send("User-agent: *\nDisallow: /\n", 200, "text/plain; charset=utf-8", "public, max-age=300");
  }
  if (!ALLOWED.has(path)) return send("not found", 404, "text/plain; charset=utf-8");
  if (req.method === "HEAD") {
    const r = await page(path);
    return new Response(null, { status: r.status, headers: r.headers });
  }
  return page(path);
}

addEventListener("fetch", (event) => {
  event.respondWith(handle(event.request));
});
