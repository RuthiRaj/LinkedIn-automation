/**
 * Dev-only accessibility gate for the phase review.
 *
 * Runs axe-core against every user-facing page at the seeded demo session and
 * fails when any rule with "serious" or "critical" impact is violated.
 *
 * Requires the backend (port 8000, screenshot.db) and the Vite dev server
 * (port 5173) to be running, plus the session file written by
 * backend/scripts/seed_demo.py.
 *
 * Usage (from frontend/): node scripts/axe-check.mjs
 */

import { readFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { chromium } from "playwright";

const SESSION_FILE =
  process.env.LC_SCREENSHOT_SESSION ??
  path.join(os.tmpdir(), "opencode", "lc-screenshot-session.json");
const BASE_URL = process.env.LC_BASE_URL ?? "http://127.0.0.1:5173";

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

const BLOCKING = new Set(["serious", "critical"]);
const failures = [];

async function check(context, pageSpec) {
  const page = await context.newPage();
  await page.goto(`${BASE_URL}${pageSpec.path}`, { waitUntil: "networkidle" });
  await page.waitForSelector(pageSpec.ready, { timeout: 15_000 });

  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();

  const blocking = results.violations.filter((violation) =>
    BLOCKING.has(violation.impact ?? ""),
  );

  if (blocking.length === 0) {
    console.log(`axe ok  ${pageSpec.name} (${results.violations.length} minor)`);
  } else {
    failures.push({ page: pageSpec.name, violations: blocking });
    console.log(`axe FAIL ${pageSpec.name}: ${blocking.length} blocking violation(s)`);
  }

  await page.close();
}

const browser = await chromium.launch();
try {
  const anonymous = await browser.newContext({
    viewport: { width: 1280, height: 900 },
    colorScheme: "light",
    reducedMotion: "reduce",
  });
  for (const spec of anonymousPages) {
    await check(anonymous, spec);
  }
  await anonymous.close();

  const authenticated = await browser.newContext({
    viewport: { width: 1280, height: 900 },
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
    await check(authenticated, spec);
  }
  await authenticated.close();
} finally {
  await browser.close();
}

if (failures.length > 0) {
  for (const failure of failures) {
    for (const violation of failure.violations) {
      console.error(`\n[${failure.page}] ${violation.id} (${violation.impact}): ${violation.help}`);
      for (const node of violation.nodes) {
        console.error(`  - ${node.target.join(" ")}`);
      }
    }
  }
  console.error(`\n${failures.length} page(s) have serious/critical axe violations.`);
  process.exit(1);
}

console.log("\nNo serious or critical axe violations.");
