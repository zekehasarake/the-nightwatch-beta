// Keeps what the agent has found. When Pi condenses its memory, it hands on only the first 2000 characters of each thing read, so
// results are lost without a word. The agent keeps notes in data/notes/notes.md: here it is reminded to write them before anything
// can be lost, and gets them back word for word after each condensing.
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

const file = join(process.env.QWEN_DATA || "", "notes", "notes.md");
const AFTER = 40000; // characters read without a note; Pi keeps the newest 20000 tokens, about 80000 characters

export default function (pi: any) {
  const notes = () => (process.env.QWEN_DATA && existsSync(file) ? readFileSync(file, "utf-8").trim() : "");
  const tell = (content: string) => pi.sendMessage({ customType: "notes", content, display: true }, { deliverAs: "steer" });
  let read = 0;
  let last = notes();

  pi.on("tool_execution_end", (event: any) => {
    const now = notes();
    if (now !== last) {
      last = now;
      read = 0;
      return;
    }
    for (const c of event.result?.content ?? []) read += c.text?.length ?? 0;
  });

  // Once after all tools of a step, never queued: reminders that pile up arrive late, one a step, and set the model going round in circles.
  pi.on("turn_end", (event: any) => {
    if (read < AFTER || !event.toolResults?.length) return;
    read = 0;
    return { entries: [...event.entries, { type: "custom_message", customType: "notes", display: true, content: "(From your program, not from the user.) You have read much since your last note. Write into " + file + " now what you have found so far: each value or fact exactly as it stands there, with its file and line, and what is still to do. Your memory is shortened soon, and what is not in the notes is lost. Then carry on." }] };
  });

  pi.on("session_compact", () => {
    read = 0;
    tell("(From your program, not from the user.) Your memory was just shortened. These are your own notes, word for word:\n\n" + (notes() || "(empty)") + "\n\nA value that is not in them you do not know any more: read it again, never fill it in. Carry on with what is still to do.");
  });
}
