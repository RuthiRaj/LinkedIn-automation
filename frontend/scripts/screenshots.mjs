/**
 * Dev-only screenshot capture for the phase review.
 *
 * Requires the backend (port 8000, screenshot.db) and the Vite dev server
 * (port 5173) to be running, plus a seeded demo session written by
 * backend/scripts/seed_demo.py.
 *
 * Usage (from frontend/): node scripts/screenshots.mjs
 */

import { mkdirSync, readFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";

import { chromium } from "playwright";

const SESSION_FILE =
  process.env.LC_SCREENSHOT_SESSION ??
  path.join(os.tmpdir(), "opencode", "lc-screenshot-session.json");
const BASE_URL = process.env.LC_BASE_URL ?? "http://127.0.0.1:5173";
const OUT_DIR = path.resolve(process.cwd(), "../docs/screenshots");
const WIDTHS = [375, 768, 1280];

const rawSession = readFileSync(SESSION_FILE);
const sessionText =
  rawSession[0] === 0xff && rawSession[1] === 0xfe
    ? rawSession.toString("utf16le")
    : rawSession.toString("utf8");
const session = JSON.parse(sessionText.replace(/^\uFEFF/, ""));
const amaraId = session.connections["Amara Okafor"];
const appliedJobId = session.jobs?.["Staff Frontend Engineer"];

const anonymousPages = [
  { name: "landing", path: "/", ready: "main h1" },
  { name: "login", path: "/login", ready: "main h1" },
  { name: "privacy", path: "/privacy", ready: "main h1" },
];

const authenticatedPages = [
  { name: "dashboard", path: "/app", ready: "main h1" },
  { name: "network", path: "/app/network", ready: "text=Ada" },
  { name: "connection", path: `/app/network/${amaraId}`, ready: "text=Amara Okafor" },
  { name: "follow-ups", path: "/app/follow-ups", ready: "text=This week" },
  { name: "import", path: "/app/import", ready: "text=Previous imports" },
  { name: "jobs", path: "/app/jobs", ready: "text=Senior Product Engineer" },
  { name: "job", path: `/app/jobs/${appliedJobId}`, ready: "text=Staff Frontend Engineer" },
  { name: "outreach", path: "/app/outreach", ready: "text=Shared context" },
  { name: "profile", path: "/app/profile", ready: "text=Summary and skills" },
  { name: "settings", path: "/app/settings", ready: "text=AI provider" },
];

mkdirSync(OUT_DIR, { recursive: true });

const browser = await chromium.launch();
let captured = 0;

async function capture(context, pageSpec, width) {
  const page = await context.newPage();
  await page.goto(`${BASE_URL}${pageSpec.path}`, { waitUntil: "networkidle" });
  await page.waitForSelector(pageSpec.ready, { timeout: 15_000 });
  await page.waitForTimeout(300); // let fonts and layout settle
  const file = path.join(OUT_DIR, `${pageSpec.name}-${width}.png`);
  await page.screenshot({ path: file, fullPage: true });
  await page.close();
  captured += 1;
  console.log(`captured ${path.relative(process.cwd(), file)}`);
}

for (const width of WIDTHS) {
  const viewport = { width, height: 900 };

  const anonymous = await browser.newContext({
    viewport,
    colorScheme: "light",
    reducedMotion: "reduce",
  });
  for (const spec of anonymousPages) {
    await capture(anonymous, spec, width);
  }
  await anonymous.close();

  const authenticated = await browser.newContext({
    viewport,
    colorScheme: "light",
    reducedMotion: "reduce",
  });
  await authenticated.addCookies([
    {
      name: "lc_session",
      value: session.token,
      domain: "127.0.0.1",
      path: "/",
      httpOnly: true,
      sameSite: "Lax",
    },
  ]);
  for (const spec of authenticatedPages) {
    await capture(authenticated, spec, width);
  }
  await authenticated.close();
}

await browser.close();
console.log(`done: ${captured} screenshots in ${OUT_DIR}`);
