import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { chromium } from "playwright-core";

const baseUrl = process.env.CITEFLOW_WEB_URL ?? "http://127.0.0.1:5173";
const executablePath =
  process.env.EDGE_PATH ?? "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const artifacts = resolve(process.cwd(), "..", "artifacts");
await mkdir(artifacts, { recursive: true });

const browser = await chromium.launch({ executablePath, headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, locale: "zh-CN" });
const consoleErrors = [];
page.on("console", (message) => {
  if (message.type() === "error") consoleErrors.push(message.text());
});

await page.goto(baseUrl, { waitUntil: "networkidle" });
await page.locator("h1").waitFor();

const input = page.locator("textarea");
await input.fill("订单 A1001 的耳机可以无理由退货吗？");
await page.getByRole("button", { name: "发送" }).click();
await page.getByText("订单 A1001 显示商品").waitFor();
await page.getByRole("button", { name: "执行轨迹" }).click();
await page.getByText("lookup_order · read_only_tool").waitFor();
await page.screenshot({ path: resolve(artifacts, "cited-answer-trace.png"), fullPage: true });

await input.fill("请帮我转人工客服处理。");
await page.getByRole("button", { name: "发送" }).click();
await page.getByRole("button", { name: "确认创建工单" }).click();
await page.getByText("已创建工单").waitFor();
await page.getByText("请帮我转人工客服处理。", { exact: true }).waitFor();
await page.getByRole("button", { name: /工单/ }).click();
await page.getByRole("heading", { name: "人工工单" }).waitFor();
await page.screenshot({ path: resolve(artifacts, "confirmed-ticket.png"), fullPage: true });

const answerCount = await page.locator(".assistant-card").count();
const ticketCount = await page.locator(".ticket-list article").count();
await browser.close();

if (answerCount !== 2 || ticketCount < 1 || consoleErrors.length) {
  throw new Error(
    JSON.stringify({ answerCount, ticketCount, consoleErrors }, null, 2),
  );
}
console.log(
  JSON.stringify({
    status: "ok",
    answerCount,
    ticketCount,
    screenshots: ["cited-answer-trace.png", "confirmed-ticket.png"],
  }),
);
