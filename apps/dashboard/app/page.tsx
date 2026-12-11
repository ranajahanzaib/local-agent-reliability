"use client";
import {
  Activity,
  BarChart3,
  Boxes,
  ChevronDown,
  CircleHelp,
  Cpu,
  Database,
  Download,
  FileText,
  Gauge,
  GitCompareArrows,
  HardDrive,
  LayoutDashboard,
  Play,
  Search,
  Settings2,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  TriangleAlert,
} from "lucide-react";
import { Fragment, useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const API_ORIGIN =
  process.env.NEXT_PUBLIC_AGENTBENCH_API_URL || "http://127.0.0.1:8000";

type Config = {
  model: string;
  quant: string;
  runtime: string;
  size: number;
  success: number;
  tool: number;
  malformed: number;
  p95: number;
  memory: number;
  kind: string;
  count: number;
};
const baseline: Config[] = [
  {
    model: "Qwen3.5-4B",
    quant: "Q4_K_M",
    runtime: "llama.cpp",
    size: 2.7,
    success: 93.8,
    tool: 96.1,
    malformed: 1.4,
    p95: 842,
    memory: 4.2,
    kind: "synthetic",
    count: 480,
  },
  {
    model: "Qwen3.5-4B",
    quant: "Q8_0",
    runtime: "llama.cpp",
    size: 4.6,
    success: 95.2,
    tool: 97.4,
    malformed: 0.8,
    p95: 1060,
    memory: 6.1,
    kind: "synthetic",
    count: 480,
  },
  {
    model: "Qwen3.5-9B",
    quant: "Q4_K_M",
    runtime: "llama.cpp",
    size: 5.8,
    success: 96.7,
    tool: 98.2,
    malformed: 0.6,
    p95: 1280,
    memory: 7.5,
    kind: "synthetic",
    count: 480,
  },
  {
    model: "Qwen3.5-9B",
    quant: "Q8_0",
    runtime: "llama.cpp",
    size: 9.7,
    success: 97.4,
    tool: 98.9,
    malformed: 0.3,
    p95: 1730,
    memory: 11.8,
    kind: "synthetic",
    count: 480,
  },
  {
    model: "Gemma 4 E4B",
    quant: "Q4_K_M",
    runtime: "llama.cpp",
    size: 3.1,
    success: 91.4,
    tool: 94.8,
    malformed: 2.2,
    p95: 910,
    memory: 4.8,
    kind: "synthetic",
    count: 480,
  },
];
const curve = [
  { depth: "1 call", small: 98, mid: 99, large: 99 },
  { depth: "2 calls", small: 95, mid: 97, large: 98 },
  { depth: "3 calls", small: 87, mid: 94, large: 96 },
  { depth: "4 calls", small: 74, mid: 88, large: 93 },
  { depth: "5+ calls", small: 62, mid: 78, large: 87 },
];
const nav = [
  {
    group: "Workspace",
    items: [
      ["Overview", LayoutDashboard],
      ["Experiments", SlidersHorizontal],
      ["Live Runs", Activity],
      ["Leaderboard", BarChart3],
      ["Reliability Matrix", Boxes],
    ],
  },
  {
    group: "Analysis",
    items: [
      ["Minimum Safe Brain", ShieldCheck],
      ["Quantization Impact", GitCompareArrows],
      ["Runtime Comparison", Cpu],
      ["Complexity Cliff", TriangleAlert],
      ["Failure Explorer", Search],
      ["Performance", Gauge],
      ["Cost Analysis", BarChart3],
    ],
  },
  {
    group: "Resources",
    items: [
      ["Model Catalog", Boxes],
      ["Benchmark Suites", Database],
      ["Hardware", HardDrive],
      ["Policies", ShieldCheck],
      ["Reports", FileText],
    ],
  },
];
export default function Home() {
  const [page, setPage] = useState("Overview"),
    [rows] = useState<Config[]>(baseline),
    [demo, setDemo] = useState(true),
    [query, setQuery] = useState(""),
    [toast, setToast] = useState(""),
    [running, setRunning] = useState(false),
    [progress, setProgress] = useState(0),
    [metric, setMetric] = useState("Task success"),
    [policy, setPolicy] = useState(95),
    [selected, setSelected] = useState<string[]>([]);
  const notify = (s: string) => {
    setToast(s);
    setTimeout(() => setToast(""), 2800);
  };
  const activeRows = useMemo(() => (demo ? rows : []), [demo, rows]);
  const filtered = useMemo(
    () =>
      activeRows.filter((r) =>
        (r.model + " " + r.quant + " " + r.runtime)
          .toLowerCase()
          .includes(query.toLowerCase()),
      ),
    [activeRows, query],
  );
  const start = () => {
    if (running) return;
    setRunning(true);
    setProgress(0);
    let n = 0;
    const timer = setInterval(() => {
      n += 10;
      setProgress(n);
      if (n >= 100) {
        clearInterval(timer);
        setRunning(false);
        notify("Synthetic demo run completed — no model was invoked.");
      }
    }, 360);
  };
  const exportRows = () => {
    const blob = new Blob(
      [
        JSON.stringify(
          {
            data_classification: demo ? "synthetic_demo" : "measured",
            configurations: filtered,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    );
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "agentbench-results.json";
    a.click();
    URL.revokeObjectURL(a.href);
    notify("Exported current view as JSON");
  };
  const toggleSelected = (key: string) =>
    setSelected((s) =>
      s.includes(key) ? s.filter((x) => x !== key) : [...s, key],
    );
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brandmark">A</div>
          <div>
            <strong>AgentBench</strong>
            <small>LOCAL RELIABILITY LAB</small>
          </div>
        </div>
        <div className="workspace">
          <span>◈ &nbsp;My workspace</span>
          <ChevronDown size={13} />
        </div>
        <div>
          {nav.map((g) => (
            <div className="navgroup" key={g.group}>
              <div className="group-label">{g.group}</div>
              {g.items.map(([name, Icon]) => (
                <button
                  key={name as string}
                  className={"navbtn " + (page === name ? "active" : "")}
                  onClick={() => setPage(name as string)}
                >
                  <Icon size={15} />
                  {name as string}
                </button>
              ))}
            </div>
          ))}
        </div>
        <div className="sidebottom">
          <div className="navgroup">
            <div className="group-label">System</div>
            {[
              ["Settings", Settings2],
              ["Documentation", CircleHelp],
            ].map(([n, I]) => (
              <button
                key={n as string}
                className={"navbtn " + (page === n ? "active" : "")}
                onClick={() => setPage(n as string)}
              >
                <I size={15} />
                {n as string}
              </button>
            ))}
          </div>
          <div
            style={{ padding: "12px 10px 2px", fontSize: 10, color: "#697587" }}
          >
            v0.1.0 · Local only
          </div>
        </div>
      </aside>
      <main className="main">
        <header className="topbar">
          <div className="crumb">
            <span>Workspace</span>
            <span>/</span>
            <b>{page}</b>
          </div>
          <div className="topactions">
            <span className="pill hide-mobile">LOCAL PREVIEW</span>
            <span className={"pill " + (demo ? "demo" : "")}>
              {demo ? "● SYNTHETIC DEMO" : "○ MEASURED ONLY"}
            </span>
            <button
              className="pill"
              onClick={() => setDemo(!demo)}
              aria-label="Toggle demo data"
            >
              {demo ? "Demo on" : "Demo off"}
            </button>
          </div>
        </header>
        <div className="page">
          <div className="pagehead">
            <div>
              <div className="eyebrow">
                LOCAL INFERENCE / ENGINEERING CONSOLE
              </div>
              <h1>{page}</h1>
              <p>
                {page === "Overview"
                  ? "Find the smallest local model that meets your reliability bar."
                  : description(page)}
              </p>
            </div>
            <div className="actions">
              <button className="btn" onClick={exportRows}>
                <Download
                  size={13}
                  style={{ verticalAlign: "-2px", marginRight: 6 }}
                />
                Export
              </button>
              <button
                className="btn primary"
                onClick={() => setPage("Experiments")}
                disabled={running}
              >
                <Play
                  size={12}
                  fill="currentColor"
                  style={{ verticalAlign: "-2px", marginRight: 6 }}
                />
                {running ? "Running…" : "New experiment"}
              </button>
            </div>
          </div>
          {demo ? (
            <div className="notice">
              <Sparkles
                size={13}
                style={{ verticalAlign: "-2px", marginRight: 7 }}
              />
              <b>Synthetic demo data.</b> These deterministic fixture scores are
              for interface exploration only; they are not measurements and must
              not inform model selection.
            </div>
          ) : (
            <div className="notice">
              No measured benchmark runs are stored yet. Synthetic demo data is
              hidden.
            </div>
          )}
          {running && (
            <div className="card runprogress">
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <b style={{ fontSize: 11 }}>Synthetic smoke run</b>
                <span className="mono muted">{progress}%</span>
              </div>
              <div className="bar">
                <i style={{ width: progress + "%" }} />
              </div>
              <span className="muted" style={{ fontSize: 10 }}>
                Fixture task {Math.ceil(progress / 10)} of 10 · no runtime or
                model weights used
              </span>
            </div>
          )}
          {page === "Overview" ? (
            <>
              <div className="grid kpis">
                {[
                  [
                    "Configurations tested",
                    demo ? "5" : "0",
                    demo ? "synthetic fixtures" : "no measured runs",
                  ],
                  [
                    "Benchmark tasks",
                    demo ? "2,400" : "0",
                    demo ? "480 per configuration" : "no measured runs",
                  ],
                  [
                    "Best task success",
                    demo ? "97.4%" : "—",
                    demo ? "synthetic · 95% policy" : "no measured runs",
                  ],
                  [
                    "Smallest eligible",
                    demo ? "4B · Q8_0" : "—",
                    demo ? "illustrative policy result" : "no measured runs",
                  ],
                  [
                    "Lowest cost / success",
                    "—",
                    "energy pricing not configured",
                  ],
                ].map(([l, v, s]) => (
                  <div className="card kpi" key={l}>
                    <div className="kpi-label">{l}</div>
                    <div className="kpi-value">{v}</div>
                    <div className="kpi-sub">{s}</div>
                  </div>
                ))}
              </div>
              <div className="grid cols">
                <div className="card">
                  <div className="cardhead">
                    <h2>Reliability by task depth</h2>
                    <span>
                      {demo
                        ? "SYNTHETIC FIXTURE · % SUCCESS"
                        : "NO MEASURED RUNS"}
                    </span>
                  </div>
                  <div className="chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={demo ? curve : []}
                        margin={{ left: -18, right: 12, top: 8, bottom: 0 }}
                      >
                        <CartesianGrid
                          stroke="#252b37"
                          strokeDasharray="3 4"
                          vertical={false}
                        />
                        <XAxis
                          dataKey="depth"
                          tick={{ fill: "#7f8a9d", fontSize: 10 }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <YAxis
                          domain={[50, 100]}
                          tick={{ fill: "#7f8a9d", fontSize: 9 }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <Tooltip
                          contentStyle={{
                            background: "#171b25",
                            border: "1px solid #343b4a",
                            borderRadius: 6,
                            fontSize: 11,
                          }}
                        />
                        <Line
                          dataKey="small"
                          name="4B"
                          stroke="#f0bd69"
                          strokeWidth={2}
                          dot={false}
                        />
                        <Line
                          dataKey="mid"
                          name="9B"
                          stroke="#9da8ff"
                          strokeWidth={2}
                          dot={false}
                        />
                        <Line
                          dataKey="large"
                          name="Larger reference"
                          stroke="#55d5a0"
                          strokeWidth={2}
                          dot={false}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                  <details
                    style={{
                      padding: "0 16px 14px",
                      color: "#98a3b5",
                      fontSize: 10,
                    }}
                  >
                    <summary>View chart data table</summary>
                    <div className="tablewrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Task depth</th>
                            <th>4B</th>
                            <th>9B</th>
                            <th>Reference</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(demo ? curve : []).map((point) => (
                            <tr key={point.depth}>
                              <td>{point.depth}</td>
                              <td>{point.small}%</td>
                              <td>{point.mid}%</td>
                              <td>{point.large}%</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </details>
                </div>
                <div className="card">
                  <div className="cardhead">
                    <h2>Minimum Safe Brain</h2>
                    <span>
                      {demo ? "DEMO POLICY · ≥95%" : "NO MEASURED RUNS"}
                    </span>
                  </div>
                  <div style={{ padding: 18 }}>
                    {demo ? (
                      <>
                        <div className="winner">
                          <div className="winner-name">
                            Qwen3.5-4B <span className="badge">Q8_0</span>
                          </div>
                          <div className="winner-meta">
                            llama.cpp · 4.6 GB artifact · fixture only
                          </div>
                        </div>
                        <div className="winner-metrics">
                          <div>
                            <div className="mini-label">Task success</div>
                            <div className="mini-value green">95.2%</div>
                          </div>
                          <div>
                            <div className="mini-label">P95 latency</div>
                            <div className="mini-value">1,060 ms</div>
                          </div>
                          <div>
                            <div className="mini-label">Peak memory</div>
                            <div className="mini-value">6.1 GB</div>
                          </div>
                        </div>
                        <div className="footnote">
                          Verdict is illustrative. Confidence bounds, measured
                          hardware, and complete suite coverage are required for
                          a real policy decision.
                        </div>
                      </>
                    ) : (
                      <div className="empty">
                        No measured configuration has qualified under this
                        policy.
                      </div>
                    )}
                  </div>
                </div>
              </div>
              <div className="card">
                <div className="cardhead">
                  <h2>Recent configurations</h2>
                  <button
                    className="btn"
                    onClick={() => setPage("Leaderboard")}
                  >
                    View leaderboard →
                  </button>
                </div>
                <ConfigTable
                  rows={activeRows.slice(0, 4)}
                  selected={selected}
                  toggle={toggleSelected}
                />
              </div>
            </>
          ) : page === "Leaderboard" ? (
            <div className="card">
              <div className="cardhead">
                <h2>Configuration results</h2>
                <div className="toolbar">
                  <div style={{ position: "relative" }}>
                    <Search
                      size={13}
                      style={{
                        position: "absolute",
                        left: 9,
                        top: 9,
                        color: "#788498",
                      }}
                    />
                    <input
                      className="input"
                      style={{ paddingLeft: 28, width: 200 }}
                      placeholder="Filter models…"
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                    />
                  </div>
                </div>
              </div>
              <ConfigTable
                rows={filtered}
                selected={selected}
                toggle={toggleSelected}
              />
              <div className="footnote" style={{ padding: "0 15px 14px" }}>
                Showing {filtered.length} configurations · Results labeled
                synthetic are never presented as measured.
              </div>
            </div>
          ) : page === "Reliability Matrix" ? (
            <div className="card">
              <div className="cardhead">
                <h2>Reliability matrix</h2>
                <select
                  className="select"
                  value={metric}
                  onChange={(e) => setMetric(e.target.value)}
                >
                  {["Task success", "Tool accuracy", "Malformed calls"].map(
                    (x) => (
                      <option key={x}>{x}</option>
                    ),
                  )}
                </select>
              </div>
              <div className="matrix">
                <div className="eyebrow">MODEL / QUANT</div>
                {["Simple", "Parallel", "Multi-turn", "Irrelevance"].map(
                  (x) => (
                    <div key={x} className="eyebrow">
                      {x}
                    </div>
                  ),
                )}
                {activeRows.slice(0, 5).map((r, i) => (
                  <Fragment key={r.model + r.quant}>
                    <div key={r.model + r.quant}>
                      {r.model}
                      <div className="muted" style={{ marginTop: 4 }}>
                        {r.quant}
                      </div>
                    </div>
                    {[0, 1, 2, 3].map((_, j) => {
                      const val = Math.max(
                        50,
                        r.success - j * [2, 5, 12, 7][i % 4],
                      );
                      return (
                        <div
                          key={j}
                          className={
                            "heat " +
                            (val >= 95 ? "good" : val >= 85 ? "mid" : "bad")
                          }
                        >
                          {metric === "Malformed calls"
                            ? (r.malformed + j * 0.4).toFixed(1) + "%"
                            : val.toFixed(1) + "%"}
                        </div>
                      );
                    })}
                  </Fragment>
                ))}
              </div>
              <div className="footnote" style={{ padding: "0 16px 16px" }}>
                All cells are synthetic fixture outputs. Unsupported and
                untested states are distinct in real experiment records.
              </div>
            </div>
          ) : page === "Minimum Safe Brain" || page === "Policies" ? (
            <div className="grid cols">
              <div className="card">
                <div className="cardhead">
                  <h2>Reliability policy</h2>
                  <span>LOCAL DRAFT</span>
                </div>
                <div style={{ padding: 18, display: "grid", gap: 17 }}>
                  <label className="muted">
                    Minimum task success
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: 12,
                        marginTop: 8,
                      }}
                    >
                      <input
                        type="range"
                        min="50"
                        max="100"
                        value={policy}
                        onChange={(e) => setPolicy(Number(e.target.value))}
                        style={{ flex: 1, accentColor: "#aab3ff" }}
                      />
                      <span className="mono">{policy}%</span>
                    </div>
                  </label>
                  {[
                    ["Minimum evaluated tasks", "200"],
                    ["Maximum malformed-call rate", "1.0%"],
                    ["Maximum P95 latency", "2,000 ms"],
                    ["Maximum peak memory", "8 GB"],
                  ].map(([x, v]) => (
                    <div
                      className="listrow"
                      style={{ padding: "8px 0" }}
                      key={x}
                    >
                      <span className="muted">{x}</span>
                      <span className="mono">{v}</span>
                    </div>
                  ))}
                  <button
                    className="btn primary"
                    onClick={() => {
                      localStorage.setItem(
                        "agentbench-policy-minimum-task-success",
                        String(policy),
                      );
                      notify("Policy saved in this browser");
                    }}
                  >
                    Save policy
                  </button>
                </div>
              </div>
              <div className="card">
                <div className="cardhead">
                  <h2>Evaluation result</h2>
                  <span>DEMO INPUT</span>
                </div>
                <div style={{ padding: 18 }}>
                  <div className="eyebrow">
                    SMALLEST FIXTURE CONFIGURATION ABOVE {policy}%
                  </div>
                  {activeRows
                    .filter((r) => r.success >= policy)
                    .sort((a, b) => a.size - b.size)
                    .slice(0, 1)
                    .map((r) => (
                      <div
                        className="winner"
                        style={{ marginTop: 16 }}
                        key={r.model + r.quant}
                      >
                        <div className="winner-name">
                          {r.model} · {r.quant}
                        </div>
                        <div className="winner-meta">
                          {r.success}% success · {r.count} fixture tasks
                        </div>
                      </div>
                    ))}
                  {activeRows.filter((r) => r.success >= policy).length ===
                    0 && (
                    <div className="empty">
                      No fixture configuration meets this threshold.
                    </div>
                  )}
                  <div className="footnote">
                    A real verdict requires complete coverage and confidence
                    bounds for every configured threshold.
                  </div>
                </div>
              </div>
            </div>
          ) : page === "Experiments" ? (
            <Experiment rows={activeRows} start={start} />
          ) : page === "Hardware" ? (
            <Hardware />
          ) : page === "Model Catalog" ? (
            <Catalog />
          ) : page === "Benchmark Suites" ? (
            <Suites />
          ) : page === "Live Runs" ? (
            <div className="card">
              <div className="cardhead">
                <h2>Run monitor</h2>
                <span>{running ? "RUNNING" : "IDLE"}</span>
              </div>
              {running ? (
                <div className="runprogress">
                  <div>{progress}% complete · synthetic fixture suite</div>
                  <div className="bar">
                    <i style={{ width: progress + "%" }} />
                  </div>
                  <button
                    className="btn"
                    onClick={() => {
                      setRunning(false);
                      notify("Demo run cancelled");
                    }}
                  >
                    Cancel run
                  </button>
                </div>
              ) : (
                <div className="empty">
                  No active runs. Start a synthetic smoke run to explore the
                  live monitor.
                </div>
              )}
            </div>
          ) : page === "Failure Explorer" ? (
            <div className="card">
              <div className="cardhead">
                <h2>Failure explorer</h2>
                <span>{demo ? "FIXTURE TRACES" : "NO MEASURED RUNS"}</span>
              </div>
              {demo ? (
                [
                  [
                    "MALFORMED_JSON",
                    "Unexpected token at position 18",
                    "Qwen3.5-4B · Q4_K_M",
                    "medium",
                  ],
                  [
                    "WRONG_TOOL",
                    "Selected search_catalog instead of lookup_product",
                    "Gemma 4 E4B · Q4_K_M",
                    "high",
                  ],
                  [
                    "MISSING_REQUIRED_ARGUMENT",
                    "Missing required field: product_id",
                    "Qwen3.5-4B · Q4_K_M",
                    "medium",
                  ],
                ].map(([c, m, d, s]) => (
                  <div className="listrow" key={c}>
                    <div>
                      <strong className="mono" style={{ color: "#f08b98" }}>
                        {c}
                      </strong>
                      <small>{m}</small>
                      <small>{d}</small>
                    </div>
                    <span className="badge">{s}</span>
                  </div>
                ))
              ) : (
                <div className="empty">
                  No measured task failures are available.
                </div>
              )}
              <div className="footnote" style={{ padding: "0 15px 14px" }}>
                Synthetic example traces. No real task prompts or model outputs
                are included.
              </div>
            </div>
          ) : (
            <Generic page={page} />
          )}
        </div>
      </main>
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </div>
  );
}
function ConfigTable({
  rows,
  selected,
  toggle,
}: {
  rows: Config[];
  selected: string[];
  toggle: (k: string) => void;
}) {
  return (
    <div className="tablewrap">
      <table>
        <thead>
          <tr>
            <th></th>
            <th>Configuration</th>
            <th>Runtime</th>
            <th>Artifact</th>
            <th>Task success</th>
            <th>Tool accuracy</th>
            <th>Malformed</th>
            <th>P95 latency</th>
            <th>Memory</th>
            <th>Evidence</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const k = r.model + r.quant;
            return (
              <tr key={k}>
                <td>
                  <input
                    type="checkbox"
                    checked={selected.includes(k)}
                    onChange={() => toggle(k)}
                    aria-label={"Select " + k}
                  />
                </td>
                <td>
                  <b>{r.model}</b>
                  <div className="muted" style={{ fontSize: 9, marginTop: 3 }}>
                    {r.quant}
                  </div>
                </td>
                <td>{r.runtime}</td>
                <td className="mono">{r.size} GB</td>
                <td className="mono">{r.success.toFixed(1)}%</td>
                <td className="mono">{r.tool.toFixed(1)}%</td>
                <td className="mono">{r.malformed.toFixed(1)}%</td>
                <td className="mono">{r.p95.toLocaleString()} ms</td>
                <td className="mono">{r.memory} GB</td>
                <td>
                  <span className="status demo">SYNTHETIC</span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {!rows.length && (
        <div className="empty">No configurations match this filter.</div>
      )}
    </div>
  );
}
function Experiment({ rows, start }: { rows: Config[]; start: () => void }) {
  const [suite, setSuite] = useState("Synthetic smoke suite"),
    [category, setCategory] = useState("All fixture categories"),
    [reps, setReps] = useState(1);
  return (
    <div className="grid cols">
      <div className="card">
        <div className="cardhead">
          <h2>Experiment builder</h2>
          <span>STEP 1 OF 3 · DATASET</span>
        </div>
        <div style={{ padding: 18, display: "grid", gap: 16 }}>
          <label className="muted">
            Benchmark suite
            <select
              className="select"
              style={{ display: "block", width: "100%", marginTop: 7 }}
              value={suite}
              onChange={(e) => setSuite(e.target.value)}
            >
              <option>Synthetic smoke suite</option>
              <option disabled>BFCL v4 · dataset not synced</option>
              <option disabled>Custom JSONL · import required</option>
            </select>
          </label>
          <label className="muted">
            Task categories
            <select
              className="select"
              style={{ display: "block", width: "100%", marginTop: 7 }}
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              {[
                "All fixture categories",
                "Single tool call",
                "Parallel calls",
                "Multi-turn",
                "Irrelevance",
              ].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <label className="muted">
            Repetitions
            <input
              className="input"
              type="number"
              min="1"
              max="10"
              value={reps}
              onChange={(e) => setReps(Number(e.target.value))}
              style={{ display: "block", marginTop: 7, width: 100 }}
            />
          </label>
          <div className="notice" style={{ margin: 0 }}>
            No model weights required. Demo runs use deterministic synthetic
            fixtures only.
          </div>
          <button className="btn primary" onClick={start}>
            Run synthetic smoke benchmark
          </button>
        </div>
      </div>
      <div className="card">
        <div className="cardhead">
          <h2>Run matrix preview</h2>
          <span>{rows.length} FIXTURE CONFIGS</span>
        </div>
        {rows.map((r) => (
          <div className="listrow" key={r.model + r.quant}>
            <div>
              <strong>
                {r.model} · {r.quant}
              </strong>
              <small>llama.cpp · {category}</small>
            </div>
            <span className="badge">{480 * reps} tasks</span>
          </div>
        ))}
        <div className="footnote" style={{ padding: "0 15px 15px" }}>
          Real benchmark execution is unavailable until a runtime binary,
          compatible model artifact, and dataset revision are configured.
        </div>
      </div>
    </div>
  );
}
type HostProfile = {
  os: string;
  os_release: string;
  architecture: string;
  cpu_model: string | null;
  logical_cores: number | null;
  ram_bytes: number | null;
  disk_free_bytes: number;
};
type RuntimeInfo = {
  id: string;
  status?: string;
  binary?: { version?: string | null };
};
function Hardware() {
  const [host, setHost] = useState<HostProfile | null>(null),
    [runtime, setRuntime] = useState<RuntimeInfo[]>([]),
    [status, setStatus] = useState("Connecting to local API…");
  const load = () =>
    Promise.all([
      fetch(`${API_ORIGIN}/api/hardware`).then((r) => {
        if (!r.ok) throw Error("Hardware request failed");
        return r.json() as Promise<HostProfile>;
      }),
      fetch(`${API_ORIGIN}/api/runtimes`).then((r) => {
        if (!r.ok) throw Error("Runtime request failed");
        return r.json() as Promise<RuntimeInfo[]>;
      }),
    ])
      .then(([h, r]) => {
        setHost(h);
        setRuntime(r);
        setStatus("Local API connected");
      })
      .catch(() =>
        setStatus(
          "Start the local API with uv run agentbench serve to discover this host.",
        ),
      );
  const refresh = () => {
    setStatus("Refreshing local discovery…");
    void load();
  };
  useEffect(() => {
    void load();
  }, []);
  const fmt = (n: number | null | undefined) =>
    typeof n === "number" ? (n / 1024 ** 3).toFixed(1) + " GB" : "Unavailable";
  return (
    <div className="grid cols">
      <div className="card">
        <div className="cardhead">
          <h2>Host profile</h2>
          <button className="btn" onClick={refresh}>
            Refresh
          </button>
        </div>
        {[
          [
            "Platform",
            host
              ? host.os + " " + host.os_release + " · " + host.architecture
              : "Unavailable",
          ],
          ["CPU", host?.cpu_model || "Unavailable"],
          ["CPU cores", host?.logical_cores ?? "Unavailable"],
          ["System RAM", fmt(host?.ram_bytes)],
          ["Available disk", fmt(host?.disk_free_bytes)],
          ["GPU / unified memory", "Not detected by current API"],
        ].map(([a, b]) => (
          <div className="listrow" key={a}>
            <strong>{a}</strong>
            <span className="muted">{b}</span>
          </div>
        ))}
        <div
          className="footnote"
          style={{ padding: "0 15px 15px" }}
          role="status"
        >
          {status}
        </div>
      </div>
      <div className="card">
        <div className="cardhead">
          <h2>Runtime availability</h2>
          <span>LOCAL DISCOVERY</span>
        </div>
        {(runtime.length
          ? runtime
          : [
              { id: "llama.cpp" },
              { id: "MLX-LM" },
              { id: "ONNX Runtime GenAI" },
            ]
        ).map((x) => (
          <div className="listrow" key={x.id}>
            <div>
              <strong>{x.id}</strong>
              <small>
                {x.binary?.version || "Optional runtime · not detected"}
              </small>
            </div>
            <span className="badge">{x.status || "UNKNOWN"}</span>
          </div>
        ))}
        <div className="footnote" style={{ padding: 15 }}>
          Only locally installed runtime binaries are inspected. No model or
          dataset is downloaded.
        </div>
      </div>
    </div>
  );
}
function Catalog() {
  return (
    <div className="card">
      <div className="cardhead">
        <h2>Target model catalog</h2>
        <span>ARTIFACT AVAILABILITY NOT VERIFIED</span>
      </div>
      {[
        ["Qwen3.5-4B", "Q4_K_M · Q8_0", "llama.cpp target"],
        ["Qwen3.5-9B", "Q4_K_M · Q8_0", "llama.cpp target"],
        ["Gemma 4 E4B", "Q4_K_M · Q8_0", "llama.cpp target"],
      ].map(([n, q, r]) => (
        <div className="listrow" key={n}>
          <div>
            <strong>{n}</strong>
            <small>
              {q} · {r}
            </small>
          </div>
          <button
            className="btn"
            disabled
            title="Artifact provenance has not been verified"
          >
            Unverified
          </button>
        </div>
      ))}
      <div className="footnote" style={{ padding: "0 15px 15px" }}>
        No downloads are started by this dashboard. Model IDs, licenses, and
        compatible quantizations need verification against the publisher
        repositories.
      </div>
    </div>
  );
}
function Suites() {
  return (
    <div className="card">
      <div className="cardhead">
        <h2>Benchmark suites</h2>
        <button
          className="btn"
          disabled
          title="BFCL ingestion is not implemented yet"
        >
          Sync unavailable
        </button>
      </div>
      {[
        ["BFCL v4", "Official evaluation required · not synced"],
        ["ToolSandbox", "Adapter not configured"],
        ["API-Bank", "Adapter not configured"],
        ["τ-bench / τ²-bench", "Adapter not configured"],
        ["Custom JSONL", "Schema import available in API"],
      ].map(([n, s]) => (
        <div className="listrow" key={n}>
          <div>
            <strong>{n}</strong>
            <small>{s}</small>
          </div>
          <span className="badge">UNSYNCED</span>
        </div>
      ))}
      <div className="footnote" style={{ padding: "0 15px 15px" }}>
        Dataset revisions and licenses must be recorded before scoring. The
        synthetic smoke suite is self-contained.
      </div>
    </div>
  );
}
function Generic({ page }: { page: string }) {
  const meta: Record<string, string> = {
    "Quantization Impact":
      "Compare matched quantizations only when source checkpoint and evaluation conditions are equivalent.",
    "Runtime Comparison":
      "Runtime results require comparable model artifacts, templates, and decoding configuration.",
    "Complexity Cliff":
      "Fixture task depth is demonstrative; real complexity requires benchmark metadata.",
    Performance:
      "Latency and resource results are fixture placeholders, not measured hardware observations.",
    "Cost Analysis":
      "No energy telemetry or electricity pricing is configured.",
    Reports:
      "Export JSON results or create a methodology report after measured runs.",
    Settings: "Local settings and storage budget",
    Documentation: "Architecture, provenance, and reproduction guidance",
  };
  return (
    <div className="card">
      <div className="cardhead">
        <h2>{page}</h2>
        <span>NO MEASURED RUNS</span>
      </div>
      <div className="empty">
        <div style={{ fontSize: 14, color: "#d6dce7", marginBottom: 8 }}>
          {meta[page] || "This view is ready for verified benchmark artifacts."}
        </div>
        <div className="footnote">
          This project does not report synthetic fixture values as measured
          benchmark results.
        </div>
      </div>
    </div>
  );
}
function description(page: string) {
  return (
    (
      {
        Experiments:
          "Configure reproducible workloads and inspect compatibility before execution.",
        "Live Runs":
          "Monitor local benchmark progress and structured task events.",
        Leaderboard:
          "Compare configurations with provenance and reliability evidence.",
        "Reliability Matrix":
          "Inspect coverage across configurations and task classes.",
        "Minimum Safe Brain":
          "Apply evidence-backed reliability constraints to tested configurations.",
        "Failure Explorer":
          "Inspect task-level failure evidence and runtime outcomes.",
        "Model Catalog": "Resolve model artifacts before planning downloads.",
        "Benchmark Suites":
          "Track benchmark source revisions and ingestion status.",
        Hardware: "Discover host capabilities before selecting runtimes.",
        Policies:
          "Define local reliability thresholds and minimum sample requirements.",
        Reports: "Export auditable artifacts from completed benchmark runs.",
      } as Record<string, string>
    )[page] ||
    "Explore reliability, performance, and resource trade-offs with provenance."
  );
}
