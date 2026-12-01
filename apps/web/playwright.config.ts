import { defineConfig } from "@playwright/test";
import path from "node:path";

// E2E tests run against the REAL FastAPI backend on the fake LLM (0 paid calls), with its own
// throwaway databases, plus the Vite dev server. PW_CHANNEL: msedge locally, chromium in CI.
const root = path.resolve(process.cwd(), "../..");  // run from apps/web
const py = process.env.PY ?? path.join(root, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
const e2eData = path.join(root, "data/processed/e2e");

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 120_000,
  workers: 1, // one shared API server: parallel graph runs slow it down and cause flaky timeouts
  reporter: [["list"], ["html", { open: "never" }]],
  use: { baseURL: "http://localhost:5173", channel: process.env.PW_CHANNEL ?? "msedge" },
  webServer: [
    {
      command: `"${py}" -m uvicorn apps.api.main:app --port 8000`,
      cwd: root,
      url: "http://localhost:8000/api/health",
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
      env: {
        GIGBID_LLM: "fake",
        GIGBID_APP_DB: path.join(e2eData, "app.sqlite"),
        GIGBID_CHECKPOINTS: path.join(e2eData, "ckpt.sqlite"),
        GIGBID_STORE: path.join(e2eData, "memory.sqlite"),
        GIGSIM_DB: path.join(e2eData, "gigsim.sqlite"),
        GIGBID_AUDIT_LOG: path.join(e2eData, "audit.jsonl"),
        GIGBID_WEB_DIST: path.join(e2eData, "no-dist"),
        GIGSIM_BASE_URL: "inproc",
      },
    },
    { command: "npm run dev", url: "http://localhost:5173", reuseExistingServer: !process.env.CI },
  ],
});
