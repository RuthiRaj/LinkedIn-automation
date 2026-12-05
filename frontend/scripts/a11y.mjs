/**
 * Dev-only axe-core accessibility check for the review screens.
 *
 * Same preconditions as screenshots.mjs: backend on :8000 with the seeded
 * demo tenant, Vite on :5173. Reports WCAG 2.2 A/AA violations; exits 1 when
 * any serious or critical issue is found.
 */

import { AxeBuilder } from "@axe-core/playwright";
import { readFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";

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

const anonymousPages = ["/", "/login", "/privacy"];
const authenticatedPages = [
  "/app",
  "/app/network",
  `/app/network/${session.connections["Amara Okafor"]}`,
  "/app/follow-ups",
  "/app/import",
];

const browser = await chromium.launch();
const violations = [];

async function scan(context, url, width) {
  const page = await context.newPage();
  await page.goto(`${BASE_URL}${url}`, { waitUntil: "networkidle" });
  await page.waitForTimeout(250);
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  for (const violation of results.violations) {
    violations.push({ url, width, ...violation });
    console.log(
      `${url} @${width}: [${violation.impact}] ${violation.id} — ${violation.help} (${violation.nodes.length} node(s))`,
    );
    for (const node of violation.nodes) {
      console.log(`  target: ${JSON.stringify(node.target)}`);
      console.log(`  ${node.failureSummary?.replace(/\n/g, "\n  ")}`);
    }
  }
  await page.close();
}

for (const width of [375, 1280]) {
  const anon = await browser.newContext({ viewport: { width, height: 900 } });
  for (const url of anonymousPages) {
    await scan(anon, url, width);
  }
  await anon.close();

  const auth = await browser.newContext({ viewport: { width, height: 900 } });
  await auth.addCookies([
    {
      name: "lc_session",
      value: session.token,
      domain: "127.0.0.1",
      path: "/",
      httpOnly: true,
      sameSite: "Lax",
    },
  ]);
  for (const url of authenticatedPages) {
    await scan(auth, url, width);
  }
  await auth.close();
}

await browser.close();

const blocking = violations.filter(
  (violation) => violation.impact === "serious" || violation.impact === "critical",
);
console.log(`\n${violations.length} violation(s), ${blocking.length} serious/critical.`);
process.exit(blocking.length > 0 ? 1 : 0);
