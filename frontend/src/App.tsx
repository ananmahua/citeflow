import { FormEvent, useEffect, useRef, useState } from "react";

type Citation = {
  chunk_id: string;
  document_id: string;
  title: string;
  snippet: string;
  score: number;
};

type TraceStep = {
  node: string;
  operation: string;
  detail: string;
  duration_ms: number;
};

type ProposedAction = {
  type: "create_ticket";
  reason: string;
};

type ChatResponse = {
  question?: string;
  session_id: string;
  answer: string;
  intent: string;
  order_id: string | null;
  citations: Citation[];
  proposed_action: ProposedAction | null;
  ticket_id: string | null;
  trace: TraceStep[];
  cached: boolean;
  latency_ms: number;
};

type Ticket = {
  id: string;
  session_id: string;
  question: string;
  intent: string;
  order_id: string | null;
  status: string;
  created_at: string;
};

type DocumentChunk = {
  chunk_id: string;
  document_id: string;
  title: string;
  category: string;
  text: string;
};

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";
const EXAMPLES = [
  "订单 A1001 的耳机可以无理由退货吗？",
  "订单 A1002 刻字款能无理由退款吗？",
  "快递显示签收，但我没有收到怎么办？",
  "请帮我转人工客服处理。",
];

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...options?.headers },
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `请求失败（${response.status}）`);
  }
  return response.json() as Promise<T>;
}

function App() {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatResponse[]>([]);
  const [documents, setDocuments] = useState<DocumentChunk[]>([]);
  const [chunks, setChunks] = useState<DocumentChunk[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [activeResponse, setActiveResponse] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"evidence" | "trace" | "tickets">("evidence");
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    void Promise.all([
      api<DocumentChunk[]>("/api/documents"),
      api<Ticket[]>("/api/tickets"),
    ])
      .then(([allChunks, currentTickets]) => {
        setChunks(allChunks);
        setTickets(currentTickets);
        const unique = allChunks.filter(
          (chunk, index, list) =>
            list.findIndex((item) => item.document_id === chunk.document_id) === index,
        );
        setDocuments(unique);
      })
      .catch((reason: unknown) => setError(`无法连接后端：${String(reason)}`));
  }, []);

  async function submitQuestion(event?: FormEvent, override?: string) {
    event?.preventDefault();
    const value = (override ?? question).trim();
    if (!value || loading) return;
    setQuestion(value);
    setLoading(true);
    setError("");
    try {
      const result = await api<ChatResponse>("/api/chat", {
        method: "POST",
        body: JSON.stringify({ question: value, session_id: "browser-demo" }),
      });
      setMessages((current) => [...current, { ...result, question: value }]);
      setActiveResponse(messages.length);
      setTab("evidence");
      setQuestion("");
    } catch (reason: unknown) {
      setError(`请求失败：${reason instanceof Error ? reason.message : String(reason)}`);
    } finally {
      setLoading(false);
    }
  }

  async function runExample(value: string) {
    setQuestion(value);
    await submitQuestion(undefined, value);
  }

  async function confirmTicket(index: number, response: ChatResponse) {
    setLoading(true);
    setError("");
    try {
      const userQuestion = response.question ?? "";
      const result = await api<ChatResponse>("/api/chat", {
        method: "POST",
        body: JSON.stringify({
          question: userQuestion,
          session_id: response.session_id,
          confirm_create_ticket: true,
        }),
      });
      setMessages((current) =>
        current.map((item, itemIndex) =>
          itemIndex === index ? { ...result, question: response.question } : item,
        ),
      );
      setActiveResponse(index);
      setTab("trace");
      setTickets(await api<Ticket[]>("/api/tickets"));
    } catch (reason: unknown) {
      setError(`工单创建失败：${reason instanceof Error ? reason.message : String(reason)}`);
    } finally {
      setLoading(false);
    }
  }

  const selected = activeResponse === null ? messages.at(-1) : messages[activeResponse];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">C</div>
          <div>
            <strong>CiteFlow</strong>
            <span>可溯源知识助手</span>
          </div>
        </div>

        <section className="side-section">
          <p className="eyebrow">知识范围</p>
          <div className="document-list">
            {documents.map((document) => (
              <div className="document-item" key={document.document_id}>
                <span className="document-dot" />
                <div>
                  <strong>{document.title.split(" · ")[0]}</strong>
                  <small>
                    {chunks.filter((chunk) => chunk.document_id === document.document_id).length} 个片段
                  </small>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="side-section examples">
          <p className="eyebrow">试试这些问题</p>
          {EXAMPLES.map((example) => (
            <button key={example} onClick={() => void runExample(example)} disabled={loading}>
              {example}
              <span>↗</span>
            </button>
          ))}
        </section>

        <div className="demo-note">
          <span>DEMO DATA</span>
          政策和订单均为合成数据，仅用于展示工程流程。
        </div>
      </aside>

      <main className="workspace">
        <header>
          <div>
            <p className="eyebrow">客服工作台 / 会话 #browser-demo</p>
            <h1>让每个回答，都有据可查。</h1>
          </div>
          <div className="status-pill">
            <i />
            本地演示
          </div>
        </header>

        <div className="content-grid">
          <section className="conversation">
            <div className="messages">
              {messages.length === 0 && (
                <div className="welcome">
                  <span className="welcome-icon">⌁</span>
                  <h2>从一个售后问题开始</h2>
                  <p>
                    助手会在政策知识库中检索，再按需查询订单。没有把握时，它只提出工单建议，不会替你提交。
                  </p>
                  <div className="capabilities">
                    <span>混合检索</span>
                    <span>引用溯源</span>
                    <span>只读工具</span>
                    <span>确认后写入</span>
                  </div>
                </div>
              )}

              {messages.map((message, index) => (
                <div
                  className={`exchange ${activeResponse === index ? "active" : ""}`}
                  key={`${index}-${message.latency_ms}`}
                >
                  <div className="user-bubble">
                    <span>你</span>
                    <p>{message.question}</p>
                  </div>
                  <article className="assistant-card" onClick={() => setActiveResponse(index)}>
                    <div className="assistant-heading">
                      <div>
                        <span className="assistant-avatar">C</span>
                        <strong>CiteFlow 助手</strong>
                      </div>
                      <small>
                        {message.cached ? "缓存命中" : `${message.latency_ms.toFixed(1)} ms`}
                      </small>
                    </div>
                    <p className="answer">{message.answer}</p>
                    <div className="answer-meta">
                      <span>意图 · {message.intent}</span>
                      {message.order_id && <span>订单 · {message.order_id}</span>}
                      <span>引用 · {message.citations.length}</span>
                    </div>
                    {message.proposed_action && !message.ticket_id && (
                      <div className="confirmation">
                        <div>
                          <strong>需要人工继续处理</strong>
                          <p>{message.proposed_action.reason}</p>
                        </div>
                        <button
                          onClick={(event) => {
                            event.stopPropagation();
                            void confirmTicket(index, message);
                          }}
                          disabled={loading}
                        >
                          确认创建工单
                        </button>
                      </div>
                    )}
                    {message.ticket_id && (
                      <div className="ticket-created">
                        已创建工单 <code>{message.ticket_id}</code>
                      </div>
                    )}
                  </article>
                </div>
              ))}
              {loading && (
                <div className="thinking">
                  <i />
                  <i />
                  <i />
                  正在理解、检索并核对依据
                </div>
              )}
            </div>

            <form className="composer" onSubmit={(event) => void submitQuestion(event)}>
              {error && <div className="error-banner">{error}</div>}
              <textarea
                ref={inputRef}
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    void submitQuestion();
                  }
                }}
                placeholder="描述你的售后问题；需要查询订单时请附上订单号…"
                rows={2}
                maxLength={1000}
              />
              <div className="composer-footer">
                <span>Enter 发送 · Shift + Enter 换行</span>
                <button type="submit" disabled={loading || !question.trim()}>
                  发送
                  <b>↑</b>
                </button>
              </div>
            </form>
          </section>

          <aside className="inspector">
            <div className="inspector-tabs" role="tablist">
              <button
                className={tab === "evidence" ? "selected" : ""}
                onClick={() => setTab("evidence")}
              >
                引用来源
              </button>
              <button className={tab === "trace" ? "selected" : ""} onClick={() => setTab("trace")}>
                执行轨迹
              </button>
              <button
                className={tab === "tickets" ? "selected" : ""}
                onClick={() => setTab("tickets")}
              >
                工单 {tickets.length}
              </button>
            </div>

            {tab === "evidence" && (
              <div className="inspector-body">
                <div className="inspector-title">
                  <div>
                    <p className="eyebrow">EVIDENCE</p>
                    <h2>回答依据</h2>
                  </div>
                  <span>{selected?.citations.length ?? 0}</span>
                </div>
                {selected?.citations.length ? (
                  selected.citations.map((citation, index) => (
                    <article className="citation-card" key={citation.chunk_id}>
                      <div>
                        <span>{index + 1}</span>
                        <small>{citation.document_id.toUpperCase()}</small>
                        <em>{citation.score.toFixed(4)}</em>
                      </div>
                      <h3>{citation.title}</h3>
                      <p>{citation.snippet}</p>
                      <code>{citation.chunk_id}</code>
                    </article>
                  ))
                ) : (
                  <div className="empty-inspector">
                    <span>◎</span>
                    <strong>暂无引用</strong>
                    <p>提交问题后，这里会展示实际参与回答的知识片段和融合分数。</p>
                  </div>
                )}
              </div>
            )}

            {tab === "trace" && (
              <div className="inspector-body">
                <div className="inspector-title">
                  <div>
                    <p className="eyebrow">LANGGRAPH TRACE</p>
                    <h2>执行轨迹</h2>
                  </div>
                  <span>{selected?.trace.length ?? 0}</span>
                </div>
                {selected?.trace.length ? (
                  <div className="trace-list">
                    {selected.trace.map((step, index) => (
                      <article key={`${step.node}-${index}`}>
                        <div className="trace-marker">
                          <span>{String(index + 1).padStart(2, "0")}</span>
                          <i />
                        </div>
                        <div>
                          <small>
                            {step.node} · {step.operation}
                          </small>
                          <p>{step.detail}</p>
                          <em>{step.duration_ms.toFixed(2)} ms</em>
                        </div>
                      </article>
                    ))}
                  </div>
                ) : (
                  <div className="empty-inspector">
                    <span>⌘</span>
                    <strong>等待一次查询</strong>
                    <p>轨迹会显示检索、只读订单工具和需要确认的写操作。</p>
                  </div>
                )}
              </div>
            )}

            {tab === "tickets" && (
              <div className="inspector-body">
                <div className="inspector-title">
                  <div>
                    <p className="eyebrow">CONFIRMED ACTIONS</p>
                    <h2>人工工单</h2>
                  </div>
                  <span>{tickets.length}</span>
                </div>
                {tickets.length ? (
                  <div className="ticket-list">
                    {tickets.map((ticket) => (
                      <article key={ticket.id}>
                        <div>
                          <strong>{ticket.question}</strong>
                          <span>{ticket.status}</span>
                        </div>
                        <p>
                          {ticket.order_id ?? "无订单号"} · {ticket.intent}
                        </p>
                        <code>{ticket.id}</code>
                      </article>
                    ))}
                  </div>
                ) : (
                  <div className="empty-inspector">
                    <span>◇</span>
                    <strong>还没有工单</strong>
                    <p>只有你点击“确认创建工单”后，记录才会出现在这里。</p>
                  </div>
                )}
              </div>
            )}
          </aside>
        </div>
      </main>
    </div>
  );
}

export default App;
