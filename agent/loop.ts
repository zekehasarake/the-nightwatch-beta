// A brake for going round in circles: the model sometimes thinks the same long thought again and again, checking what is already done.
// Measured on real runs: such steps share 95 to 100 % of their words, with hundreds of words each; steps that alike in good work are short.
const ALIKE = 0.95, WORDS = 250;
// It also copies its last thought word for word while the steps go on (60 of 64 steps in one real run), so it no longer thinks at all.
// It copies what it sees: from the first copy on, the thoughts so far are left out of what the model is sent. The log keeps them.
const COPY_WORDS = 40; // below that, a thought is only its fixed opening line
// Or it words the thought anew each time but does the same: nearly the same command, with the same result, as one of its last steps.
// Measured on 27 real runs: at most 1 such step in a row in good work, 11 in the one that was stuck.
const SAME_CALL = 0.7, CALL_WORDS = 8, BACK = 4;
const TELL = 3, REFUSE = 6, END = 10; // steps in a row

const words = (text: string) => text.toLowerCase().match(/\w+/g) ?? [];
const alike = (a: Set<string>, b: Set<string>, limit = ALIKE) => {
  const shared = [...a].filter((w) => b.has(w)).length;
  return shared / (a.size + b.size - shared) >= limit;
};

export default function (pi: any) {
  let before = new Set<string>();
  let thought = new Set<string>();
  let hideUntil = 0; // time of the last copied thought
  let same = 0;
  let again = 0;
  let done: { call: Set<string>; result: string }[] = [];

  pi.on("message_end", (event: any) => {
    const m = event.message;
    if (m?.role !== "assistant" || !Array.isArray(m.content)) return;
    const text = m.content.map((c: any) => (c.type === "thinking" ? c.thinking : c.type === "toolCall" ? JSON.stringify(c.arguments) : "")).join(" ");
    const all = words(text);
    const now = new Set<string>(all);
    same = all.length >= WORDS && alike(now, before) ? same + 1 : 0;
    before = now;
    const own = words(m.content.map((c: any) => (c.type === "thinking" ? c.thinking : "")).join(" "));
    const thinks = new Set<string>(own);
    if (own.length >= COPY_WORDS && alike(thinks, thought)) hideUntil = m.timestamp;
    thought = thinks;
  });

  pi.on("context", (event: any) => {
    if (!hideUntil) return;
    return { messages: event.messages.map((m: any) => (m.role === "assistant" && m.timestamp <= hideUntil && Array.isArray(m.content)
      ? { ...m, content: m.content.filter((c: any) => c.type !== "thinking") } : m)) };
  });

  pi.on("tool_call", () => {
    const n = Math.max(same, again);
    if (n >= REFUSE) return { block: true, reason: "Refused by your program: you have repeated yourself " + n + " times. No more steps: say in one line what is done and what is open, and stop." };
  });

  pi.on("turn_end", (event: any, ctx: any) => {
    if (!event.toolResults?.length) return;
    const calls = (event.message?.content ?? []).filter((c: any) => c.type === "toolCall").map((c: any) => c.arguments);
    const call = new Set<string>(words(JSON.stringify(calls)));
    const result = event.toolResults.flatMap((r: any) => r.content ?? []).map((c: any) => c.text ?? "").join(" ");
    // a refused step repeats too, whatever it was
    again = again >= REFUSE || (call.size >= CALL_WORDS && done.some((d) => d.result === result && alike(call, d.call, SAME_CALL))) ? again + 1 : 0;
    done = [...done, { call, result }].slice(-BACK);
    const n = Math.max(same, again);
    if (n >= END) return ctx.abort(); // what is committed stays, the coordinator goes on from there
    if (n !== TELL) return;
    return { entries: [...event.entries, { type: "custom_message", customType: "loop", display: true,
      content: "(From your program, not from the user.) Your last steps were the same thought again and again. If the job is done and committed, say so in one line now and use no tool. If not, do the next thing that is still open, not another check of what you already know." }] };
  });
}
