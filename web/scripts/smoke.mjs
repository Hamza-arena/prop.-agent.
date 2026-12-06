const apiBase = process.env.PROPAGENT_API_URL ?? "http://127.0.0.1:8000";
const webBase = process.env.PROPAGENT_WEB_URL ?? "http://127.0.0.1:3000";

async function requireResponse(url, label) {
  const response = await fetch(url, { signal: AbortSignal.timeout(5000) });
  if (!response.ok) {
    throw new Error(`${label} returned HTTP ${response.status}`);
  }
  return response;
}

const healthResponse = await requireResponse(`${apiBase}/health`, "API health");
const health = await healthResponse.json();
if (health.status !== "ok" || !healthResponse.headers.get("x-trace-id")) {
  throw new Error("API health response or trace header is invalid");
}

const readinessResponse = await requireResponse(`${apiBase}/ready`, "API readiness");
const readiness = await readinessResponse.json();
if (readiness.status !== "ready" || readiness.database !== true) {
  throw new Error("API is live but database readiness is not healthy");
}

const pageResponse = await requireResponse(webBase, "web preview");
const page = await pageResponse.text();
for (const expected of ["Your property workspace", "Illustrative", "Not loaded"]) {
  if (!page.includes(expected)) {
    throw new Error(`Preview page is missing the expected safe-state copy: ${expected}`);
  }
}

const stylesheetPath = /href="([^"]+\.css)"/.exec(page)?.[1];
if (!stylesheetPath) throw new Error("Preview HTML has no stylesheet link");
const stylesheet = await requireResponse(new URL(stylesheetPath, webBase), "preview stylesheet");
if (!(await stylesheet.text()).includes(".brand-mark svg")) {
  throw new Error("Preview stylesheet is missing the brand icon sizing rule");
}

const scriptPaths = [...page.matchAll(/src="([^\"]+\.js)"/g)].map((match) => match[1]);
if (scriptPaths.length === 0) throw new Error("Preview HTML has no client scripts");
await Promise.all(
  scriptPaths.map((path) => requireResponse(new URL(path, webBase), "preview client script")),
);

console.log("Preview smoke passed: API, database readiness, trace ID, empty-state UI, CSS, and client assets.");
