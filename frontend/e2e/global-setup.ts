import { execSync } from "node:child_process";
import { existsSync, readdirSync, rmSync } from "node:fs";
import path from "node:path";

/** Make sure the golden DPR exists; best-effort cleanup of earlier e2e runs' databases/storage. */
export default function globalSetup() {
  const backend = path.resolve(__dirname, "../../backend");
  const data = path.join(backend, "data");
  const current = process.env.E2E_RUN_ID ?? "";
  for (const name of existsSync(data) ? readdirSync(data) : []) {
    if (name.startsWith("e2e-") && !name.includes(current)) {
      try {
        rmSync(path.join(data, name), { recursive: true, force: true });
      } catch {
        // still open by a server from another run: leave it
      }
    }
  }
  const golden = path.resolve(__dirname, "../../eval/golden/out/defected/vol1_main_report.pdf");
  if (!existsSync(golden)) {
    execSync("uv run python ../eval/golden/build.py", { cwd: backend, stdio: "inherit" });
  }
}
