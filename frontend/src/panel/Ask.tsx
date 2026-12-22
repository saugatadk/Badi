import { type FormEvent, useEffect, useRef, useState } from "react";
import { messageOf } from "../api";
import { useOperator } from "../operator";
import { describeReport } from "../status";
import type { AgentReply, ReportRequest, ReportResult, Selection } from "../types";
import { Markdown } from "../ui/Markdown";
import { Queries } from "../ui/Queries";

const SUGGESTIONS = [
  "Trace hospital access for Syabrubesi",
  "What happens if Syabrubesi–Dhunche is blocked?",
  "Which roads are blocked?",
  "Who reported what about Syabrubesi–Dhunche?",
  "Recall recent events",
];

interface Exchange {
  id: number;
  prompt: string;
  reply?: AgentReply;
  error?: string;
}

interface AskProps {
  onSelect: (selection: Selection) => void;
  onChanged: () => void;
}

export function Ask({ onSelect, onChanged }: AskProps) {
  const { signedIn, signIn, send } = useOperator();
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [draft, setDraft] = useState("");
  const feed = useRef<HTMLDivElement>(null);
  const waiting = exchanges.some((exchange) => !exchange.reply && !exchange.error);

  useEffect(() => {
    if (exchanges.length > 0)
      feed.current?.lastElementChild?.scrollIntoView?.({ block: "start", behavior: "smooth" });
  }, [exchanges]);

  async function ask(prompt: string) {
    if (!signedIn) {
      setDraft(prompt);
      signIn();
      return;
    }
    const id = Date.now();
    const finish = (result: Partial<Exchange>) =>
      setExchanges((current) => current.map((item) => (item.id === id ? { ...item, ...result } : item)));
    setDraft("");
    setExchanges((current) => [...current, { id, prompt }]);
    try {
      finish({ reply: await send<AgentReply>("/api/agent/query", { prompt }) });
      onChanged();
    } catch (error) {
      finish({ error: messageOf(error) });
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const prompt = draft.trim();
    if (prompt && !waiting) void ask(prompt);
  }

  return (
    <div className="ask">
      <div className="feed" ref={feed} aria-live="polite">
        {exchanges.length === 0 && (
          <div className="ask-intro">
            <h2>Ask about the network</h2>
            <p>Answers come from the road graph and field reports, with the queries that produced them.</p>
            <ul>
              {SUGGESTIONS.map((suggestion) => (
                <li key={suggestion}>
                  <button type="button" onClick={() => ask(suggestion)}>
                    {suggestion}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {exchanges.map((exchange) => (
          <article key={exchange.id} className="exchange">
            <h3>{exchange.prompt}</h3>
            {exchange.reply && <Reply reply={exchange.reply} onSelect={onSelect} onChanged={onChanged} />}
            {exchange.error && <p className="error">{exchange.error}</p>}
            {!exchange.reply && !exchange.error && <p className="muted">Checking the graph…</p>}
          </article>
        ))}
      </div>
      <form className="ask-form" onSubmit={submit}>
        <input
          aria-label="Your question"
          placeholder="Ask about a road, village or route"
          maxLength={2000}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
        />
        <button type="submit" className="primary" disabled={!draft.trim() || waiting}>
          Ask
        </button>
      </form>
    </div>
  );
}

function Reply({ reply, onSelect, onChanged }: { reply: AgentReply } & AskProps) {
  const evidence = reply.supporting_evidence;
  const subject = subjectOf(evidence);
  const proposal = evidence.status === "confirmation_required" ? (evidence.proposal as ReportRequest) : null;

  return (
    <>
      <Markdown text={reply.answer} />
      {proposal && <ProposedReport proposal={proposal} onChanged={onChanged} />}
      {subject && (
        <button type="button" onClick={() => onSelect(subject)}>
          Show on map
        </button>
      )}
      {reply.cypher_executed && <Queries cypher={reply.cypher_executed} />}
    </>
  );
}

/** Nothing said in chat is recorded until the operator presses the button here. */
function ProposedReport({ proposal, onChanged }: { proposal: ReportRequest; onChanged: () => void }) {
  const { send } = useOperator();
  const [state, setState] = useState<"open" | "saving" | "dismissed" | "saved">("open");
  const [message, setMessage] = useState("");

  async function confirm() {
    setState("saving");
    setMessage("");
    try {
      const result = await send<ReportResult>("/api/observations", proposal);
      setState("saved");
      setMessage(describeReport(result));
      onChanged();
    } catch (error) {
      setState("open");
      setMessage(messageOf(error));
    }
  }

  if (state === "dismissed") return <p className="muted">Not recorded.</p>;
  return (
    <div className="proposal">
      {message && <p role="status">{message}</p>}
      {state !== "saved" && (
        <>
          <button type="button" className="primary" disabled={state === "saving"} onClick={confirm}>
            {state === "saving" ? "Recording…" : "Record this report"}
          </button>
          <button type="button" onClick={() => setState("dismissed")}>
            Discard
          </button>
        </>
      )}
    </div>
  );
}

/** What an answer is about, if it is about one road or one place. */
export function subjectOf(evidence: Record<string, unknown>): Selection | null {
  if (typeof evidence.road_id === "string") return { kind: "road", id: evidence.road_id };
  if (typeof evidence.settlement_id === "string") return { kind: "settlement", id: evidence.settlement_id };
  return null;
}
