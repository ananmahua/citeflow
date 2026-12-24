import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright-core";

const executablePath =
  process.env.EDGE_PATH ?? "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const pagePath = resolve(process.cwd(), "..", "learning-hub", "index.html");
const artifacts = resolve(process.cwd(), "..", "artifacts");
const browser = await chromium.launch({ executablePath, headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, locale: "zh-CN" });

await page.goto(pathToFileURL(pagePath).href, { waitUntil: "load" });
await page.locator("h1").first().waitFor();
await page.screenshot({ path: resolve(artifacts, "learning-hub-top.png") });
await page.screenshot({ path: resolve(artifacts, "learning-hub.png"), fullPage: true });

const title = await page.title();
await browser.close();
console.log(JSON.stringify({ status: "ok", title }));
