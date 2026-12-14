import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
const money = (n) => (n == null ? "Unavailable" : "$" + n.toFixed(6));
const number = (n) => n.toLocaleString();
function Wave({ live }) {
  return (
    <div className={"wave " + (live ? "live" : "")} aria-hidden>
      {Array.from({ length: 53 }, (_, i) => (
        <i
          key={i}
          style={{
            height:
              6 +
              Math.sin((i * Math.PI) / 52) ** 2 *
                (25 + 65 * Math.cos(i * 0.48) ** 2),
            animationDelay: -i * 0.11 + "s",
          }}
        />
      ))}
    </div>
  );
}

function Usage({ data }) {
  const [length, setLength] = useState(7);
  const [end, setEnd] = useState(new Date().toISOString().slice(0, 10));
  const days = Array.from({ length }, (_, i) => {
    const day = new Date(Date.parse(end) - (length - i - 1) * 86400000)
      .toISOString()
      .slice(0, 10);
    return (
      data.daily.find((d) => d.day === day) || {
        day,
        input_token: 0,
        output_token: 0,
      }
    );
  });
  const max = Math.max(
    1,
    ...days.flatMap((d) => [d.input_token, d.output_token]),
  );
  const t = data.totals;
  return (
    <section>
      <small>ACCOUNT · ALL TIME</small>
      <h1>Token usage</h1>
      <div className="metrics">
        {[
          ["Input", number(t.input_token)],
          ["Output", number(t.output_token)],
          ["Cached input", number(t.cache_token)],
          ["Est. API cost", t.unpriced ? "Incomplete" : money(t.cost_usd)],
        ].map(([label, value]) => (
          <article key={label}>
            {label}
            <strong>{value}</strong>
          </article>
        ))}
      </div>
      <p>
        Cached tokens are included in input.{" "}
        {t.unpriced > 0 && (
          <>
            {t.unpriced} replies without pricing or usage. Known cost{" "}
            {money(t.cost_usd)}.{" "}
          </>
        )}
        {t.missing > 0 && <>{t.missing} replies missing token counts.</>}
      </p>
      <article>
        <div className="row">
          <h2>Daily tokens</h2>
          <select
            aria-label="Period"
            onChange={(e) => setLength(+e.target.value)}
          >
            <option value="7">7 days</option>
            <option value="30">30 days</option>
          </select>
          <label>
            Ending{" "}
            <input
              type="date"
              value={end}
              onChange={(e) => {
                if (e.target.value) setEnd(e.target.value);
              }}
            />
          </label>
        </div>
        <p>
          <b>● Input</b>　<span>● Output</span>　UTC
        </p>
        <div className="scroll">
          <div className="plot">
            {days.map((d) => (
              <div key={d.day} className="day">
                <div className="bars">
                  {["input_token", "output_token"].map((k) => (
                    <div
                      key={k}
                      title={d.day + " " + k + " " + d[k]}
                      style={{ height: (d[k] / max) * 162 }}
                    >
                      <em>{number(d[k])}</em>
                    </div>
                  ))}
                </div>
                {d.day.slice(5)}
              </div>
            ))}
          </div>
        </div>
      </article>
    </section>
  );
}

function App() {
  const [token, setToken] = useState(sessionStorage.token || "");
  const [signup, setSignup] = useState(false);
  const [data, setData] = useState(null);
  const [page, setPage] = useState("Assistant");
  const [mode, setMode] = useState("answer");
  const [history, setHistory] = useState([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [live, setLive] = useState(false);
  const mic = useRef();
  const latest = useRef();
  function reset() {
    sessionStorage.removeItem("token");
    setData(null);
    setToken("");
    setHistory([]);
    setMessage("");
    setPage("Assistant");
  }
  async function api(path, body, method = body ? "POST" : "GET") {
    const headers = token ? { Authorization: "Bearer " + token } : {};
    if (body && !(body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(body);
    }
    const res = await fetch("/api/" + path, { method, headers, body });
    if (res.status === 204) return;
    const result = await res.json();
    if (!res.ok) {
      if (res.status === 401 && token) reset();
      throw Error(result.detail || "Request failed");
    }
    return result;
  }
  async function run(fn) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function refresh() {
    const info = await api("usage");
    setData(info);
    setHistory(info.has_resume ? await api("history?mode=" + mode) : []);
  }
  useEffect(() => {
    if (token) run(refresh);
  }, [token, mode, page]);
  useEffect(() => {
    latest.current?.scrollIntoView({ block: "nearest" });
  }, [history]);
  function submit(text) {
    run(async () => {
      try {
        await api("chat", { mode, message: text || undefined });
        setMessage("");
      } finally {
        await refresh();
      }
    });
  }
  function listen() {
    if (live) return mic.current.stop();
    const rec = (mic.current = new Speech());
    rec.interimResults = true;
    rec.lang = "en-IN";
    setError("");
    setLive(true);
    rec.onresult = (e) => {
      const words = Array.from(e.results, (r) => r[0].transcript).join(" ");
      setMessage(words);
      if (e.results[e.results.length - 1].isFinal) submit(words);
    };
    rec.onerror = (e) =>
      setError("Microphone: " + e.error + ". You can type instead.");
    rec.onend = () => setLive(false);
    rec.start();
  }
  const locked = busy || live;
  return (
    <main>
      <header>
        <h2>◖)))　Cadence</h2>
        {data && (
          <>
            <nav>
              {["Assistant", "Usage"].map((p) => (
                <button
                  key={p}
                  className={page === p ? "active" : ""}
                  disabled={locked}
                  onClick={() => setPage(p)}
                >
                  {p}
                </button>
              ))}
            </nav>
            <button
              disabled={locked}
              onClick={() =>
                run(async () => {
                  await api("logout", null, "DELETE");
                  reset();
                })
              }
            >
              {data.username} · Sign out
            </button>
          </>
        )}
      </header>
      {error && <aside role="alert">{error}</aside>}
      {!token ? (
        <form
          className="login"
          onSubmit={(e) => {
            e.preventDefault();
            const body = Object.fromEntries(new FormData(e.target));
            run(async () => {
              const r = await api(signup ? "register" : "login", body);
              setToken((sessionStorage.token = r.token));
            });
          }}
        >
          <Wave />
          <small>INTERVIEW ASSISTANT</small>
          <h1>{signup ? "Create account" : "Welcome back"}</h1>
          <label>
            Username
            <input
              name="username"
              autoComplete="username"
              pattern="[A-Za-z0-9_.\-]{3,40}"
              required
              placeholder="3–40 letters, numbers, dots, _ or -"
            />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete={signup ? "new-password" : "current-password"}
              minLength="10"
              maxLength="128"
              required
              placeholder="At least 10 characters"
            />
          </label>
          <button disabled={busy} className="primary">
            {signup ? "Create account" : "Sign in"} →
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setSignup(!signup);
              setError("");
            }}
          >
            {signup
              ? "Already registered? Sign in"
              : "New here? Create account"}
          </button>
        </form>
      ) : !data ? (
        <button disabled={busy} onClick={() => run(refresh)}>
          {busy ? "Loading…" : "Retry"}
        </button>
      ) : page === "Usage" ? (
        <Usage data={data} />
      ) : (
        <>
          <div className="row">
            <h1>Interview assistant</h1>
            <button disabled={locked} onClick={() => setPage("Usage")}>
              {number(data.totals.input_token)} in ·{" "}
              {number(data.totals.output_token)} out ·{" "}
              {data.totals.unpriced
                ? "Cost incomplete"
                : money(data.totals.cost_usd)}{" "}
              ↗
            </button>
          </div>
          {!data.has_resume ? (
            <article className="intro">
              <Wave />
              <h2>Add your résumé to begin</h2>
              <p>
                Get answers grounded in your experience or practice with an AI
                interviewer.
              </p>
              <label className="primary">
                {busy ? "Indexing…" : "Choose résumé"}
                <input
                  hidden
                  type="file"
                  accept=".pdf,.docx,.txt"
                  disabled={busy}
                  onChange={(e) => {
                    const body = new FormData();
                    body.append("file", e.target.files[0]);
                    e.target.value = "";
                    run(async () => {
                      await api("resumes", body);
                      await refresh();
                    });
                  }}
                />
              </label>
              <p>PDF, DOCX or TXT · Up to 5 MB</p>
            </article>
          ) : (
            <article>
              <div className="row">
                <nav>
                  {["answer", "practice"].map((m) => (
                    <button
                      key={m}
                      disabled={locked}
                      className={mode === m ? "active" : ""}
                      onClick={() => {
                        setMode(m);
                        setMessage("");
                        setHistory([]);
                      }}
                    >
                      {m === "answer" ? "Live answers" : "Practice"}
                    </button>
                  ))}
                </nav>
                <button
                  disabled={locked}
                  onClick={() => {
                    if (
                      confirm(
                        "Delete résumé and both conversations? Usage totals will remain.",
                      )
                    )
                      run(async () => {
                        await api("session", null, "DELETE");
                        setMessage("");
                        await refresh();
                      });
                  }}
                >
                  Remove résumé
                </button>
              </div>
              <Wave live={live || busy} />
              <center>
                {live
                  ? "Listening…"
                  : busy
                    ? "Working…"
                    : mode === "answer"
                      ? "Ask an interview question"
                      : "Practice your response"}
              </center>
              <div className="thread">
                {history.map((h, i) => (
                  <div key={i} ref={i === history.length - 1 ? latest : null}>
                    <p>{h.input}</p>
                    <b>Cadence</b>
                    <div>{h.response}</div>
                  </div>
                ))}
              </div>
              {mode === "practice" && !history.length ? (
                <button
                  disabled={locked}
                  className="primary"
                  onClick={() => submit()}
                >
                  Start interview →
                </button>
              ) : (
                <form
                  className="row compose"
                  onSubmit={(e) => {
                    e.preventDefault();
                    submit(message.trim());
                  }}
                >
                  {Speech && (
                    <button
                      type="button"
                      className="active"
                      disabled={busy && !live}
                      onClick={listen}
                    >
                      {live ? "Stop" : "◉ Mic"}
                    </button>
                  )}
                  <input
                    disabled={locked}
                    value={message}
                    maxLength="2000"
                    onChange={(e) => setMessage(e.target.value)}
                    placeholder={
                      mode === "answer" ? "Type a question…" : "Your answer…"
                    }
                    aria-label="Message"
                  />
                  <button
                    className="primary"
                    disabled={locked || !message.trim()}
                  >
                    Send ↑
                  </button>
                </form>
              )}
              <p>
                {Speech
                  ? "Mic sends each final transcript automatically. Your browser may process audio online."
                  : "Speech recognition unavailable in this browser. Use text input."}
              </p>
            </article>
          )}
        </>
      )}
    </main>
  );
}
createRoot(document.getElementById("root")).render(<App />);
