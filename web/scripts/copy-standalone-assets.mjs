import { cp, mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const standalone = resolve(root, ".next", "standalone");
const staticOutput = resolve(standalone, ".next", "static");
const publicOutput = resolve(standalone, "public");

await mkdir(resolve(standalone, ".next"), { recursive: true });
await cp(resolve(root, ".next", "static"), staticOutput, { recursive: true, force: true });
await cp(resolve(root, "public"), publicOutput, { recursive: true, force: true });

console.log("Copied Next.js static and public assets into the standalone preview output.");
