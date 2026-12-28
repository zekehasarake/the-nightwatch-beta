// Asks app/guard.py before every tool call. Only a clear yes lets the step run: Pi refuses a step whose handler throws,
// so a missing Python, a crash, a timeout or an answer that is not JSON all end in a refusal.
import { execFileSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const guard = join(dirname(dirname(fileURLToPath(import.meta.url))), "app", "guard.py");

export default function (pi: any) {
  pi.on("tool_call", (event: any) => {
    const said = execFileSync(process.env.QWEN_PYTHON || "python", ["-I", guard], {
      input: JSON.stringify({ tool: event.toolName, input: event.input }),
      encoding: "utf-8",
      timeout: 20000,
      windowsHide: true,
    });
    const answer = JSON.parse(said);
    if (answer.allow !== true) return { block: true, reason: answer.reason || "Refused by the guard." };
  });
}
