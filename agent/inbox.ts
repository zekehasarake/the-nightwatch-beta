// Hands the user's waiting messages (data/inbox/*.txt) to the agent during a run, after its current step.
// What arrives when no step follows stays in the folder: the coordinator takes it after the run.
import { existsSync, readdirSync, readFileSync, renameSync } from "node:fs";
import { join } from "node:path";

const box = join(process.env.QWEN_DATA || "", "inbox");

export default function (pi: any) {
  pi.on("tool_execution_end", () => {
    if (!process.env.QWEN_DATA || !existsSync(box)) return;
    for (const name of readdirSync(box).filter((x) => x.endsWith(".txt")).sort()) {
      const path = join(box, name);
      const text = readFileSync(path, "utf-8").trim();
      renameSync(path, path.slice(0, -3) + "done"); // first, so that it is never told twice
      pi.sendUserMessage("The user wrote: " + text + "\n(Answer them now in one or two plain sentences and do what they ask, then carry on with your work.)", { deliverAs: "steer" });
    }
  });
}
