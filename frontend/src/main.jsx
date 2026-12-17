import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  ArrowRight,
  ArrowUp,
  BarChart2,
  BarChart3,
  Bell,
  Bot,
  Box,
  Calendar,
  Check,
  ChevronDown,
  ChevronRight,
  Clipboard,
  Database,
  FileText,
  Flame,
  Hash,
  Home,
  Lightbulb,
  Menu,
  RefreshCw,
  Save,
  Search,
  Settings,
  Sparkles,
  Star,
  Tag,
  Trash2,
  TrendingUp,
  Upload,
  Users,
  X,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

const formatCompactNumber = (val) => {
  const n = Number(val);
  if (!Number.isFinite(n)) return '0';
  if (Math.abs(n) >= 1_000_000) return `${(n / 1_000_000).toFixed(1).replace(/\.0$/, '')}M`;
  if (Math.abs(n) >= 1_000) return `${(n / 1_000).toFixed(1).replace(/\.0$/, '')}k`;
  return String(Math.round(n * 100) / 100);
};

const formatPercent = (val) => {
  const n = Number(val);
  if (!Number.isFinite(n)) return '0%';
  return `${n.toFixed(1).replace(/\.0$/, '')}%`;
};
import './styles.css';
import { validateCsvClient } from './csv.js';
import { demoRequest } from './demoFallback.js';

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const IS_STATIC_PAGES =
  typeof window !== 'undefined' &&
  window.location.hostname.endsWith('github.io') &&
  API.includes('localhost');

const profileFields = [
  ['name', 'Business name'],
  ['category', 'Category'],
  ['location', 'Location'],
  ['audience', 'Target customers'],
  ['products', 'Products'],
  ['price_range', 'Price range'],
  ['goal', 'Primary goal'],
  ['brand_tone', 'Brand tone'],
];

const primaryNav = [
  ['dashboard', 'Overview', Home],
  ['assistant', 'AI Assistant', Sparkles],
  ['intelligence', 'Competitors', Users],
  ['trends', 'Trends', TrendingUp],
  ['analytics', 'Social Analytics', BarChart3],
  ['strategy', 'Content Strategy', Lightbulb],
  ['memory', 'Memory', Database],
];

async function request(path, options = {}) {
  if (IS_STATIC_PAGES) {
    return demoRequest(path, options);
  }
  let response;
  try {
    response = await fetch(`${API}${path}`, {
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...options,
    });
  } catch {
    return demoRequest(path, options);
  }
  if (!response.ok) {
    const raw = await response.text();
    let message = raw || 'Request failed';
    try {
      const parsed = JSON.parse(raw);
      if (typeof parsed?.detail === 'string') {
        message = parsed.detail;
      } else if (Array.isArray(parsed?.detail) && parsed.detail[0]?.msg) {
        message = parsed.detail[0].msg;
      }
    } catch {
      // keep raw text
    }
    throw new Error(message);
  }
  return response.status === 204 ? null : response.json();
}

function CopyButton({ text }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      className="quiet-button"
      onClick={() => {
        navigator.clipboard?.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 1200);
      }}
    >
      <Clipboard size={14} /> {copied ? 'Copied' : 'Copy'}
    </button>
  );
}

function Empty({ text, action, onClick }) {
  return (
    <div className="empty">
      <p>{text}</p>
      {action && (
        <button className="primary" onClick={onClick}>
          {action}
          <ChevronRight size={15} />
        </button>
      )}
    </div>
  );
}

function Card({ children, className = '', style }) {
  return (
    <section className={`card ${className}`} style={style}>
      {children}
    </section>
  );
}

function Stat({ icon: Icon = TrendingUp, label, value, delta, detail }) {
  return (
    <div className="stat">
      <div className="stat-icon">
        <Icon size={20} />
      </div>
      <div className="stat-body">
        <strong>{value}</strong>
        <div className="stat-meta">
          <span>{label}</span>
          {delta && (
            <span className="stat-delta">
              <ArrowUp size={12} /> {delta}
            </span>
          )}
        </div>
        {detail && <small>{detail}</small>}
      </div>
    </div>
  );
}

function BrandLogo() {
  return (
    <svg width="26" height="26" viewBox="0 0 26 26" fill="none" aria-hidden="true">
      <rect x="2" y="13" width="5" height="10" rx="2.5" fill="#635BFF" />
      <rect x="10.5" y="7" width="5" height="16" rx="2.5" fill="#635BFF" />
      <rect x="19" y="3" width="5" height="20" rx="2.5" fill="#5548E8" />
    </svg>
  );
}

function Dashboard({ profile, posts, analysis, onGenerate, onNavigate }) {
  const average =
    analysis?.average_engagement ??
    (posts.length ? Math.round(posts.reduce((a, p) => a + p.engagement, 0) / posts.length) : 0);

  const overviewSeries = useMemo(
    () =>
      [...posts]
        .sort((a, b) => (a.date || '').localeCompare(b.date || '') || a.id - b.id)
        .slice(-8)
        .map((post) => {
          const vsAvg = average > 0 ? ((post.engagement - average) / average) * 100 : 0;
          return {
            label: `${(post.date || '').slice(-5)} · ${post.post_type}`,
            shortLabel: (post.date || '').slice(-5) || post.post_type,
            engagement: post.engagement,
            likes: post.likes,
            comments: post.comments,
            topic: post.topic,
            post_type: post.post_type,
            date: post.date,
            vsAvg,
          };
        }),
    [posts, average]
  );

  const formatData = useMemo(
    () =>
      (analysis?.by_post_type || []).map((item) => ({
        name: item.name,
        average_engagement: item.average_engagement,
        post_count: item.post_count,
      })),
    [analysis]
  );

  return (
    <>
      <div className="page-heading">
        <div>
          <h2>Good morning, {profile.name.split(' ')[0]}</h2>
          <p>Turn what you know into the next smart move.</p>
        </div>
        <button className="primary" onClick={onGenerate}>
          <Sparkles size={15} /> Generate today&apos;s post
        </button>
      </div>

      <div className="stats">
        <Stat icon={FileText} label="Logged posts" value={posts.length ? formatCompactNumber(posts.length) : '—'} detail="Last five weeks" />
        <Stat icon={TrendingUp} label="Average engagement" value={average ? formatCompactNumber(average) : '—'} detail="Likes + comments" />
        <Stat icon={BarChart3} label="Best format" value={analysis?.best_post_type?.name || '—'} detail="From your history" />
        <Stat icon={Database} label="Memory status" value="Connected" detail="Local fallback ready" />
      </div>

      <div className="two-col">
        <Card>
          <div className="card-heading">
            <div className="card-title-group">
              <span className="card-title-icon">
                <BarChart2 size={18} />
              </span>
              <h3>Engagement at a glance</h3>
            </div>
            <span className="pill">Computed locally</span>
          </div>
          {overviewSeries.length ? (
            <div style={{ width: '100%', height: 240 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={overviewSeries} margin={{ top: 10, right: 12, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                  <XAxis
                    dataKey="shortLabel"
                    tick={{ fontSize: 11, fill: '#64748B' }}
                    axisLine={{ stroke: '#CBD5E1' }}
                    tickLine={false}
                    interval="preserveStartEnd"
                  />
                  <YAxis
                    width={44}
                    tickFormatter={formatCompactNumber}
                    tick={{ fontSize: 11, fill: '#64748B' }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    content={({ active, payload }) => {
                      if (!active || !payload?.length) return null;
                      const d = payload[0].payload;
                      return (
                        <div className="chart-tooltip">
                          <strong>{d.topic}</strong>
                          <div>{d.post_type} · {d.date}</div>
                          <div>Engagement: <b>{d.engagement.toLocaleString()}</b> ({d.vsAvg >= 0 ? '+' : ''}{formatPercent(d.vsAvg)} vs avg)</div>
                          <div>Likes: {d.likes.toLocaleString()} · Comments: {d.comments.toLocaleString()}</div>
                        </div>
                      );
                    }}
                  />
                  <Bar dataKey="engagement" fill="#635BFF" radius={[6, 6, 0, 0]} maxBarSize={38} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <Empty
              text="Log a few posts to see performance patterns."
              action="Open analytics"
              onClick={() => onNavigate('analytics')}
            />
          )}
        </Card>

        <Card>
          <div className="card-heading">
            <div className="card-title-group">
              <span className="card-title-icon">
                <Database size={18} />
              </span>
              <h3>Format performance &amp; memory</h3>
            </div>
          </div>
          {formatData.length ? (
            <div style={{ width: '100%', height: 170, marginBottom: 12 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={formatData} margin={{ top: 8, right: 12, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                  <XAxis
                    dataKey="name"
                    tick={{ fontSize: 11, fill: '#64748B' }}
                    axisLine={{ stroke: '#CBD5E1' }}
                    tickLine={false}
                  />
                  <YAxis
                    width={44}
                    tickFormatter={formatCompactNumber}
                    tick={{ fontSize: 11, fill: '#64748B' }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    formatter={(value) => [Number(value).toLocaleString(), 'Avg engagement']}
                  />
                  <Bar dataKey="average_engagement" fill="#10B981" radius={[6, 6, 0, 0]} maxBarSize={42} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : null}
          <div className="timeline">
            <div>
              <b>Profile remembered</b>
              <span>
                {profile.location} · {profile.audience}
              </span>
            </div>
            <div>
              <b>{analysis?.summary || 'Your first performance lesson will appear here.'}</b>
              <span>Based on your logged results</span>
            </div>
          </div>
        </Card>
      </div>
    </>
  );
}

function Intelligence({ product, profile }) {
  const [competitors, setCompetitors] = useState([]);
  const [loading, setLoading] = useState(false);
  const [adding, setAdding] = useState(false);
  const [form, setForm] = useState({
    name: '',
    location: product?.target_geography || profile?.location || '',
    price_range: '',
    topics: product?.category || profile?.category || '',
    source_url: '',
  });

  const load = async (refresh = false) => {
    setLoading(true);
    try {
      const scope = { business_id: 1, product_id: product?.id || null, refresh };
      const data = await request('/competitors/discover', {
        method: 'POST',
        body: JSON.stringify(scope),
      });
      setCompetitors(data.competitors || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(false);
  }, [product?.id]);

  const addLocal = async (e) => {
    e.preventDefault();
    if (!form.name.trim() || adding) return;
    setAdding(true);
    try {
      await request('/competitors', {
        method: 'POST',
        body: JSON.stringify({
          business_id: 1,
          product_id: product?.id || null,
          name: form.name.trim(),
          location: form.location.trim() || product?.target_geography || profile?.location || 'Local area',
          price_range: form.price_range.trim() || 'Not available',
          topics: form.topics.trim() || product?.category || 'Not available',
          source_url: form.source_url.trim() || 'local://manual',
          source_note: 'Added manually (local competitor)',
        }),
      });
      setForm({
        name: '',
        location: product?.target_geography || profile?.location || '',
        price_range: '',
        topics: product?.category || profile?.category || '',
        source_url: '',
      });
      await load(false);
    } finally {
      setAdding(false);
    }
  };

  const removeItem = async (id) => {
    await request(`/competitors/${id}`, { method: 'DELETE' });
    setCompetitors((items) => items.filter((item) => item.id !== id));
  };

  const activeLocation = product?.target_geography || profile?.location || 'your area';

  return (
    <>
      <div className="page-heading">
        <div>
          <h2>Competitors</h2>
          <p>
            Local competitors near <b>{activeLocation}</b> for {product?.name || profile?.name || 'your business'}.
          </p>
        </div>
        <button className="primary" onClick={() => load(true)} disabled={loading}>
          <Sparkles size={15} /> {loading ? 'Searching web…' : 'Auto-discover with AI'}
        </button>
      </div>

      <Card style={{ marginBottom: 18 }}>
        <div className="card-heading">
          <h3>Add a local competitor</h3>
          <span className="pill">{activeLocation}</span>
        </div>
        <form onSubmit={addLocal}>
          <div className="form-grid">
            <label>
              Competitor name
              <input
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="e.g. Sri Sai Boutique Kothapet"
              />
            </label>
            <label>
              Locality
              <input
                value={form.location}
                onChange={(e) => setForm({ ...form, location: e.target.value })}
                placeholder="e.g. Kothapet, Hyderabad"
              />
            </label>
            <label>
              Price range
              <input
                value={form.price_range}
                onChange={(e) => setForm({ ...form, price_range: e.target.value })}
                placeholder="e.g. affordable to mid-range"
              />
            </label>
            <label>
              Website / Instagram / Maps URL
              <input
                value={form.source_url}
                onChange={(e) => setForm({ ...form, source_url: e.target.value })}
                placeholder="https://..."
              />
            </label>
          </div>
          <div className="form-actions">
            <button className="primary" type="submit" disabled={adding}>
              <Save size={15} /> {adding ? 'Adding…' : 'Add competitor'}
            </button>
          </div>
        </form>
      </Card>

      {loading ? (
        <div className="loading">Loading local competitors…</div>
      ) : competitors.length ? (
        <Card>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Business</th>
                  <th>Posting</th>
                  <th>Content</th>
                  <th>Topics</th>
                  <th>Pricing</th>
                  <th>Source</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {competitors.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <b>{item.name}</b>
                      <small>{item.location}</small>
                    </td>
                    <td>{item.posting_frequency}</td>
                    <td>{item.content_types}</td>
                    <td>{item.topics}</td>
                    <td>{item.price_range}</td>
                    <td>
                      <a href={item.source_url} target="_blank" rel="noreferrer">
                        Public source
                      </a>
                    </td>
                    <td>
                      <button
                        className="ghost"
                        type="button"
                        title="Remove competitor"
                        onClick={() => removeItem(item.id)}
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : (
        <Card>
          <Empty text="No competitor records found for this product yet." />
        </Card>
      )}
    </>
  );
}

function Analytics({ posts, onImport, onAnalyze, onClear, analysis }) {
  const [csv, setCsv] = useState('');
  const [importing, setImporting] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [importError, setImportError] = useState('');
  const [importSuccess, setImportSuccess] = useState('');

  const handleAnalyze = async () => {
    setAnalyzing(true);
    try {
      await onAnalyze();
    } finally {
      setAnalyzing(false);
    }
  };

  const handleFileChange = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    setImportError('');
    setImportSuccess('');
    try {
      const text = await file.text();
      setCsv(text);
      const clientError = validateCsvClient(text);
      if (clientError) {
        setImportError(clientError);
      } else {
        setImportSuccess(`Loaded ${file.name}. Click Import posts to import.`);
      }
    } catch {
      setImportError(`Could not read ${file.name}.`);
    }
  };

  const handleImport = async () => {
    setImportError('');
    setImportSuccess('');
    const clientError = validateCsvClient(csv);
    if (clientError) {
      setImportError(clientError);
      return;
    }
    setImporting(true);
    try {
      const result = await onImport(csv);
      setImportSuccess(`Imported ${result?.imported ?? 0} post(s) and refreshed analytics.`);
      setCsv('');
    } catch (err) {
      setImportError(err?.message || 'CSV import failed.');
    } finally {
      setImporting(false);
    }
  };

  return (
    <>
      <div className="page-heading">
        <div>
          <h2>Social Analytics</h2>
          <p>Numbers are computed in MarketMind; AI only explains the pattern.</p>
        </div>
        <button className="primary" disabled={analyzing} onClick={handleAnalyze}>
          <BarChart3 size={16} /> {analyzing ? 'Analyzing…' : 'Analyze performance'}
        </button>
      </div>

      <div className="two-col">
        <Card>
          <div className="card-heading">
            <h3>Import a CSV</h3>
            <span className="pill">CSV adapter</span>
          </div>
          <p className="muted">Required: post_type, topic, likes, comments, date · Optional: shares, reach, impressions</p>
          <textarea
            aria-label="CSV posts input"
            value={csv}
            onChange={(e) => {
              setCsv(e.target.value);
              if (importError) setImportError('');
              if (importSuccess) setImportSuccess('');
            }}
            placeholder={'post_type,topic,likes,comments,date\nreel,weekend cake offer,45,12,2026-12-16'}
          />
          {importError && (
            <p className="error-text" role="alert" style={{ marginTop: 10, marginBottom: 0 }}>
              {importError}
            </p>
          )}
          {importSuccess && (
            <p className="save-state" role="status" style={{ marginTop: 10, marginBottom: 0 }}>
              {importSuccess}
            </p>
          )}
          <div className="card-actions" style={{ marginTop: 12 }}>
            <button className="primary" disabled={importing} onClick={handleImport}>
              {importing ? 'Importing…' : 'Import posts'}
            </button>
            <label className="quiet-button" style={{ cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              <Upload size={14} /> Add .csv file
              <input
                type="file"
                accept=".csv,text/csv"
                onChange={handleFileChange}
                style={{ display: 'none' }}
              />
            </label>
          </div>
        </Card>

        <Card>
          <div className="card-heading">
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <h3>Generated insight</h3>
              {analysis?.ai_generated && <span className="pill">AI report</span>}
            </div>
            <Lightbulb size={18} color="#635BFF" />
          </div>
          {analysis ? (
            <>
              <p className="insight">{analysis.summary}</p>
              {analysis.ai_report && (
                <div className="research-note" style={{ whiteSpace: 'pre-wrap', marginBottom: 14 }}>
                  {analysis.ai_report}
                </div>
              )}
              {analysis.ai_error && !analysis.ai_report && (
                <p className="error-text" style={{ marginBottom: 10 }}>
                  AI report unavailable: {analysis.ai_error}
                </p>
              )}
              <div className="rank-list">
                {analysis.by_post_type?.map((item) => (
                  <div key={item.name}>
                    <span>{item.name}</span>
                    <b>{item.average_engagement}</b>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <Empty text="Run analysis after logging posts." />
          )}
        </Card>
      </div>

      {analysis?.time_series?.length > 0 && (() => {
        const series = analysis.time_series;
        const avail = analysis.metrics_availability || {
          likes: true,
          comments: true,
          shares: false,
          reach: false,
          impressions: false,
          engagement_rate: false,
        };
        const metricSpecs = [
          { key: 'likes', title: 'Likes', kind: 'bar', color: '#635BFF', formatter: formatCompactNumber },
          { key: 'comments', title: 'Comments', kind: 'line', color: '#0EA5E9', formatter: formatCompactNumber },
          { key: 'shares', title: 'Shares', kind: 'bar', color: '#8B5CF6', formatter: formatCompactNumber },
          { key: 'engagement_rate', title: 'Engagement Rate', kind: 'area', color: '#10B981', formatter: formatPercent },
          { key: 'reach', title: 'Reach', kind: 'area', color: '#F59E0B', formatter: formatCompactNumber },
          { key: 'impressions', title: 'Impressions', kind: 'bar', color: '#EC4899', formatter: formatCompactNumber },
        ];
        const supported = metricSpecs.filter((m) => avail[m.key]);
        const unsupported = metricSpecs.filter((m) => !avail[m.key]);
        return (
          <>
            <div className="analytics-charts-grid">
              {supported.map((metric) => {
                const data = series.filter((pt) => pt[metric.key] != null);
                return (
                  <Card key={metric.key}>
                    <div className="card-heading">
                      <h3>{metric.title}</h3>
                      <span className="pill">{data.length} posts</span>
                    </div>
                    <div style={{ width: '100%', height: 210 }}>
                      <ResponsiveContainer width="100%" height="100%">
                        {metric.kind === 'line' ? (
                          <LineChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 4 }}>
                            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                            <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={{ stroke: '#CBD5E1' }} tickLine={false} />
                            <YAxis width={46} tickFormatter={metric.formatter} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                            <Tooltip formatter={(v) => [metric.formatter(v), metric.title]} />
                            <Line type="monotone" dataKey={metric.key} stroke={metric.color} strokeWidth={2.5} dot={{ r: 3 }} />
                          </LineChart>
                        ) : metric.kind === 'area' ? (
                          <AreaChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 4 }}>
                            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                            <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={{ stroke: '#CBD5E1' }} tickLine={false} />
                            <YAxis width={46} tickFormatter={metric.formatter} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                            <Tooltip formatter={(v) => [metric.formatter(v), metric.title]} />
                            <Area type="monotone" dataKey={metric.key} stroke={metric.color} fill={metric.color} fillOpacity={0.16} strokeWidth={2} />
                          </AreaChart>
                        ) : (
                          <BarChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 4 }}>
                            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                            <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={{ stroke: '#CBD5E1' }} tickLine={false} />
                            <YAxis width={46} tickFormatter={metric.formatter} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                            <Tooltip formatter={(v) => [metric.formatter(v), metric.title]} />
                            <Bar dataKey={metric.key} fill={metric.color} radius={[5, 5, 0, 0]} maxBarSize={34} />
                          </BarChart>
                        )}
                      </ResponsiveContainer>
                    </div>
                  </Card>
                );
              })}
            </div>
            {unsupported.length > 0 && (
              <p className="muted" style={{ marginTop: 4, marginBottom: 18 }}>
                Not shown (not in connected data): {unsupported.map((m) => m.title).join(', ')}. Import a CSV with optional columns (shares, reach, impressions) to unlock them.
              </p>
            )}
          </>
        );
      })()}

      {analysis?.insights?.length > 0 && (
        <div className="analytics-insights-grid">
          {analysis.insights.map((ins) => (
            <Card key={ins.id}>
              <div className="card-heading">
                <h3>{ins.title}</h3>
                <span className="pill">Evidence-backed</span>
              </div>
              <p className="insight" style={{ marginTop: 0 }}>{ins.explanation}</p>
              {ins.evidence && (
                <div className="evidence-row">
                  {Object.entries(ins.evidence).map(([k, v]) => (
                    <span className="evidence-chip" key={k}>
                      {k.replace(/_/g, ' ')}: <b>{String(v)}</b>
                    </span>
                  ))}
                </div>
              )}
              {ins.chart_data?.length > 0 && (
                <div style={{ width: '100%', height: 150, marginTop: 10, marginBottom: 10 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    {ins.chart_type === 'line' ? (
                      <LineChart data={ins.chart_data} margin={{ top: 6, right: 10, left: 0, bottom: 2 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                        <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                        <YAxis width={38} tickFormatter={formatCompactNumber} tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                        <Tooltip formatter={(v) => [Number(v).toLocaleString(), 'Value']} />
                        <Line type="monotone" dataKey="value" stroke="#635BFF" strokeWidth={2} dot={{ r: 3 }} />
                      </LineChart>
                    ) : (
                      <BarChart data={ins.chart_data} margin={{ top: 6, right: 10, left: 0, bottom: 2 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                        <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                        <YAxis width={38} tickFormatter={formatCompactNumber} tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                        <Tooltip formatter={(v) => [Number(v).toLocaleString(), 'Value']} />
                        <Bar dataKey="value" fill="#635BFF" radius={[4, 4, 0, 0]} maxBarSize={32} />
                      </BarChart>
                    )}
                  </ResponsiveContainer>
                </div>
              )}
              <div className="recommended-action">
                <strong>Recommended action:</strong> {ins.recommended_action}
              </div>
            </Card>
          ))}
        </div>
      )}

      <Card>
        <div className="card-heading">
          <h3>Post history</h3>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <span className="pill">{posts.length} logged</span>
            {posts.length > 0 && onClear && (
              <button className="ghost" type="button" onClick={onClear}>
                <Trash2 size={14} /> Clear posts
              </button>
            )}
          </div>
        </div>
        {posts.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Type</th>
                  <th>Topic</th>
                  <th>Likes</th>
                  <th>Comments</th>
                  <th>Engagement</th>
                </tr>
              </thead>
              <tbody>
                {posts.map((post) => (
                  <tr key={post.id}>
                    <td>{post.date}</td>
                    <td>{post.post_type}</td>
                    <td>{post.topic}</td>
                    <td>{post.likes}</td>
                    <td>{post.comments}</td>
                    <td>
                      <b>{post.engagement}</b>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty text="No posts yet. Import a CSV to start the learning loop." />
        )}
      </Card>
    </>
  );
}

function Strategy({ post, onGenerate, profile }) {
  const [caption, setCaption] = useState('');
  const [check, setCheck] = useState(null);

  return (
    <>
      <div className="page-heading">
        <div>
          <h2>Content Strategy</h2>
          <p>Campaigns and copy grounded in what has worked for {profile?.name || 'your business'}.</p>
        </div>
        <button className="primary" onClick={onGenerate}>
          <Sparkles size={16} /> Generate campaign
        </button>
      </div>

      <div className="two-col">
        <Card>
          <div className="card-heading">
            <h3>Post idea generator</h3>
            <FileText size={18} color="#635BFF" />
          </div>
          {post ? (
            <>
              <p className="generated-copy">{post.caption}</p>
              <div className="post-meta">
                {post.hashtags?.join(' ')}
                <br />
                Best time: {post.best_posting_time}
              </div>
              <div className="card-actions">
                <CopyButton text={`${post.caption} ${post.hashtags?.join(' ')}`} />
                <span className="muted">{post.why_it_works}</span>
              </div>
            </>
          ) : (
            <Empty
              text="Generate a post to get a copy-ready idea."
              action="Generate now"
              onClick={onGenerate}
            />
          )}
        </Card>

        <Card>
          <div className="card-heading">
            <h3>Mistake detector</h3>
            <Check size={18} color="#635BFF" />
          </div>
          <textarea
            value={caption}
            onChange={(e) => setCaption(e.target.value)}
            placeholder="Paste a caption to check"
          />
          <button
            className="primary"
            onClick={async () =>
              setCheck(
                await request('/check-post', {
                  method: 'POST',
                  body: JSON.stringify({ business_id: 1, caption }),
                })
              )
            }
          >
            Check caption
          </button>
          {check && (
            <div className="check-result" style={{ marginTop: 14 }}>
              <b>{check.issues.join(' · ')}</b>
              <p style={{ margin: 0 }}>{check.improved_caption}</p>
              <div>
                <CopyButton text={check.improved_caption} />
              </div>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}

function Trends({ product, searchQuery, onSearchChange }) {
  const [range, setRange] = useState('30');
  const [metric, setMetric] = useState('interest');
  const [trends, setTrends] = useState([]);
  const [live, setLive] = useState(null);
  const [loading, setLoading] = useState(true);
  const [showAllTopics, setShowAllTopics] = useState(false);
  const [showAllKeywords, setShowAllKeywords] = useState(false);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    Promise.allSettled([
      request('/trends', {
        method: 'POST',
        body: JSON.stringify({ business_id: 1, product_id: product?.id || null }),
      }),
      request('/trends/live', {
        method: 'POST',
        body: JSON.stringify({
          business_id: 1,
          product_id: product?.id || null,
          range_days: Number(range) || 30,
        }),
      }),
    ])
      .then(([storedRes, liveRes]) => {
        if (!mounted) return;
        setTrends(storedRes.status === 'fulfilled' ? storedRes.value?.trends || [] : []);
        setLive(liveRes.status === 'fulfilled' ? liveRes.value || null : null);
      })
      .finally(() => mounted && setLoading(false));

    return () => {
      mounted = false;
    };
  }, [product?.id, range]);

  const cleanSnippet = (text) =>
    String(text || '')
      .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
      .replace(/[#*_`~>]+/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, 140);

  const combinedTopics = useMemo(() => {
    const list = [...trends];
    if (live?.search_mentions?.length) {
      for (const item of live.search_mentions) {
        if (!item.title && !item.url) continue;
        list.push({
          id: `tavily-trend-${item.url || item.title}`,
          title: item.title || item.url,
          topic: item.title || item.url,
          what_it_is: cleanSnippet(item.content) || 'Tavily industry trend research',
          source: 'Tavily Web Research',
          source_url: item.url || '',
          observation_date: item.published_date ? String(item.published_date).slice(0, 10) : '',
          badgeText: item.score != null ? `Score ${Number(item.score).toFixed(2)}` : 'Web',
          verification: 'live',
        });
      }
    }
    if (live?.news_items?.length) {
      for (const item of live.news_items) {
        if (!item.title && !item.url) continue;
        list.push({
          id: `tavily-news-${item.url || item.title}`,
          title: item.title || item.url,
          topic: item.title || item.url,
          what_it_is: cleanSnippet(item.content) || 'Tavily recent news',
          source: 'Tavily News',
          source_url: item.url || '',
          observation_date: item.published_date ? String(item.published_date).slice(0, 10) : '',
          badgeText: item.published_date ? String(item.published_date).slice(0, 10) : 'News',
          verification: 'live',
        });
      }
    }
    return list;
  }, [trends, live]);

  const filteredTrends = useMemo(() => {
    const q = (searchQuery || '').trim().toLowerCase();
    if (!q) return combinedTopics;
    return combinedTopics.filter((item) =>
      [item.title, item.topic, item.what_it_is, item.suggested_action, item.source]
        .filter(Boolean)
        .some((field) => String(field).toLowerCase().includes(q))
    );
  }, [combinedTopics, searchQuery]);

  // Build chart data ONLY from verified/stored numeric trend observations.
  const chartData = useMemo(() => {
    const primaryKw = (live?.keywords || [])[0] || product?.name || 'Interest';

    if (metric === 'interest') {
      const numeric = filteredTrends
        .filter((item) => typeof item.value === 'number' && !Number.isNaN(item.value) && item.observation_date)
        .slice()
        .sort((a, b) => String(a.observation_date).localeCompare(String(b.observation_date)));
      if (numeric.length > 0) {
        return numeric.map((item) => ({
          name: item.observation_date,
          value: item.value,
          topic: item.topic || item.title,
        }));
      }
      if (live?.timeline?.length) {
        return live.timeline
          .filter((pt) => typeof pt.value === 'number' && !Number.isNaN(pt.value))
          .map((pt) => ({
            name: pt.date,
            value: pt.value,
            topic: primaryKw,
          }));
      }
      return [];
    }

    if (metric === 'growth') {
      if (live?.timeline?.length) {
        const pts = live.timeline.filter((pt) => typeof pt.value === 'number' && !Number.isNaN(pt.value));
        const base = pts[0]?.value || 0;
        if (base > 0) {
          return pts.map((pt) => ({
            name: pt.date,
            value: Number((((pt.value - base) / base) * 100).toFixed(1)),
            topic: `${primaryKw} growth % vs period start`,
          }));
        }
      }
      if (live?.trending_now?.length) {
        return live.trending_now
          .filter((t) => typeof t.percentage_increase === 'number')
          .slice(0, 8)
          .map((t) => ({
            name: t.query,
            value: t.percentage_increase,
            topic: 'Trending Now % increase',
          }));
      }
      return [];
    }

    if (metric === 'mentions') {
      if (live?.trending_now?.length) {
        return live.trending_now
          .filter((t) => typeof t.search_volume === 'number' && t.search_volume > 0)
          .slice(0, 8)
          .map((t) => ({
            name: t.query,
            value: t.search_volume,
            topic: 'Est. search volume (Trending Now)',
          }));
      }
      return [];
    }

    return [];
  }, [filteredTrends, live, metric, product?.name]);

  const numericValues = useMemo(
    () => filteredTrends.map((t) => t.value).filter((v) => typeof v === 'number' && !Number.isNaN(v)),
    [filteredTrends]
  );

  const avgInterest = useMemo(() => {
    if (numericValues.length) {
      return (numericValues.reduce((sum, v) => sum + v, 0) / numericValues.length).toFixed(1);
    }
    if (live?.averages?.length) {
      const firstAvg = live.averages[0]?.value;
      if (typeof firstAvg === 'number' && !Number.isNaN(firstAvg)) {
        return String(firstAvg);
      }
    }
    if (chartData.length) {
      return (chartData.reduce((sum, pt) => sum + pt.value, 0) / chartData.length).toFixed(1);
    }
    return null;
  }, [numericValues, live, chartData]);

  const keywords = useMemo(() => {
    const seen = new Set();
    const list = [];
    const pushKw = (raw) => {
      const label = String(raw || '').trim();
      if (label && !seen.has(label.toLowerCase())) {
        seen.add(label.toLowerCase());
        list.push(label);
      }
    };
    for (const kw of live?.keywords || []) pushKw(kw);
    for (const rq of live?.rising_queries || []) pushKw(rq.query);
    for (const item of trends) pushKw(item.topic || item.title);
    return list;
  }, [trends, live]);

  const insightItems = useMemo(() => {
    if (trends.length > 0) return filteredTrends.slice(0, 3);
    const items = [];
    if (live?.averages?.length) {
      const top = live.averages[0];
      items.push({
        id: 'live-avg',
        title: `${top.query} index: ${top.value}/100`,
        suggested_action: `Normalized Google Trends interest in ${live.geo || 'target region'} over ${live.date_range}.`,
        source_url: live.source_url,
      });
    }
    if (live?.search_mentions?.length) {
      for (const item of live.search_mentions.slice(0, 2)) {
        if (items.length >= 3) break;
        items.push({
          id: `live-mention-${item.url || item.title}`,
          title: item.title || 'Tavily Web Signal',
          suggested_action: cleanSnippet(item.content) || 'Live web research signal from Tavily.',
          source_url: item.url,
        });
      }
    }
    if (live?.news_items?.length && items.length < 3) {
      const n = live.news_items[0];
      items.push({
        id: 'live-news',
        title: n.title || 'Recent Industry News',
        suggested_action: cleanSnippet(n.content) || 'Recent news signal from Tavily.',
        source_url: n.url,
      });
    }
    return items.slice(0, 3);
  }, [trends.length, filteredTrends, live]);

  const displayedTopics = showAllTopics ? filteredTrends : filteredTrends.slice(0, 5);
  const displayedKeywords = showAllKeywords ? keywords : keywords.slice(0, 6);
  const insightIcons = [
    { cls: 'mint', Icon: TrendingUp },
    { cls: 'blue', Icon: Users },
    { cls: 'amber', Icon: Star },
  ];

  return (
    <>
      <div className="page-heading">
        <div>
          <h2>Trends</h2>
          <p>
            {product?.name
              ? `Live signals for ${product.name}${live?.keywords?.length ? ` (${live.keywords.join(', ')})` : ''}`
              : "Discover what's trending in your market"}
          </p>
        </div>
        <div className="range-select-wrap">
          <Calendar className="range-select-icon" size={15} />
          <select
            aria-label="Date range"
            className="range-select"
            value={range}
            onChange={(e) => setRange(e.target.value)}
          >
            <option value="7">Last 7 Days</option>
            <option value="30">Last 30 Days</option>
            <option value="90">Last 90 Days</option>
          </select>
          <ChevronDown className="range-select-chevron" size={15} />
        </div>
      </div>

      {/* Row 1: 4 KPI Cards */}
      <div className="trend-grid">
        <Stat
          icon={TrendingUp}
          label="Market Interest"
          value={
            avgInterest !== null
              ? `${avgInterest}/100`
              : filteredTrends.length
                ? `${filteredTrends.length} observed`
                : 'No data'
          }
          detail={
            live?.configured && avgInterest !== null
              ? `Google Trends index (0-100) · ${live.geo || 'Global'}`
              : avgInterest !== null
                ? 'Avg stored observation'
                : 'Stored research signals'
          }
        />
        <Stat
          icon={Users}
          label="Search Mentions"
          value={
            live?.search_mentions?.length
              ? `${live.search_mentions.length} sources`
              : 'Not available'
          }
          detail={
            live?.search_mentions?.length
              ? `Tavily web results (${live.geo || 'Global'})`
              : 'No verified mention feed'
          }
        />
        <Stat
          icon={Hash}
          label="Trending Keywords"
          value={keywords.length || '—'}
          detail="Stored trend records"
        />
        <Stat
          icon={BarChart3}
          label="Social Reach"
          value="Not connected"
          detail="No connected social account"
        />
      </div>

      {/* Row 2: Trend Overview + Trending Topics */}
      <div className="trend-layout">
        <Card>
          <div className="card-heading">
            <div className="card-title-group">
              <span className="card-title-icon">
                <BarChart2 size={18} />
              </span>
              <h3>Trend Overview</h3>
            </div>
            <div className="segmented-tabs">
              {[
                ['interest', 'Interest'],
                ['mentions', 'Mentions'],
                ['growth', 'Growth'],
              ].map(([key, label]) => (
                <button
                  className={metric === key ? 'selected' : ''}
                  onClick={() => setMetric(key)}
                  key={key}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <div className="loading">Loading stored observations…</div>
          ) : chartData.length > 0 ? (
            <div className="trend-chart">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                  <defs>
                    <linearGradient id="trendAreaGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#635BFF" stopOpacity={0.18} />
                      <stop offset="100%" stopColor="#635BFF" stopOpacity={0.01} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#F1F5F9" vertical={false} />
                  <XAxis
                    dataKey="name"
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: '#64748B', fontSize: 12 }}
                  />
                  <YAxis
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: '#64748B', fontSize: 12 }}
                  />
                  <Tooltip
                    content={({ active, payload, label }) =>
                      active && payload?.length ? (
                        <div className="chart-tooltip">
                          <strong>{payload[0].value}</strong>
                          <span>
                            {payload[0].payload.topic} · {label}
                          </span>
                        </div>
                      ) : null
                    }
                  />
                  <Area
                    type="monotone"
                    dataKey="value"
                    stroke="#635BFF"
                    strokeWidth={2.5}
                    fill="url(#trendAreaGradient)"
                    dot={{ r: 3.5, fill: '#FFFFFF', stroke: '#635BFF', strokeWidth: 2 }}
                    activeDot={{ r: 5.5, fill: '#635BFF', stroke: '#FFFFFF', strokeWidth: 2 }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <Empty
              text={
                metric === 'interest'
                  ? `No numeric ${metric} time-series observations are stored for ${product?.name || 'this product'} yet.`
                  : `No verified ${metric} time-series data is available for ${product?.name || 'this product'} yet.`
              }
            />
          )}
        </Card>

        <Card>
          <div className="card-heading">
            <div className="card-title-group">
              <span className="card-title-icon coral">
                <Flame size={18} />
              </span>
              <h3>Trending Topics</h3>
            </div>
            {filteredTrends.length > 5 && (
              <button
                className="view-all-link"
                onClick={() => setShowAllTopics((prev) => !prev)}
              >
                {showAllTopics ? 'Show less' : 'View All'} <ArrowRight size={13} />
              </button>
            )}
          </div>

          {displayedTopics.length ? (
            <div className="topic-list">
              {displayedTopics.map((item, idx) => {
                const title = item.title || item.topic || 'Untitled signal';
                const subtitle =
                  item.what_it_is ||
                  `${item.source || 'Stored observation'} · ${item.observation_date || item.source_date || ''}`;
                const hasNumeric = typeof item.value === 'number' && !Number.isNaN(item.value);
                return (
                  <div className="topic-row" key={item.id || `${title}-${idx}`}>
                    <div className="topic-left">
                      <span className="rank-badge">{idx + 1}</span>
                      <div className="topic-text">
                        <b>
                          {item.source_url ? (
                            <a href={item.source_url} target="_blank" rel="noreferrer" style={{ color: 'inherit', textDecoration: 'none' }}>
                              {title}
                            </a>
                          ) : (
                            title
                          )}
                        </b>
                        <small>{subtitle}</small>
                      </div>
                    </div>
                    {hasNumeric ? (
                      <span className="topic-badge">
                        <ArrowUp size={11} /> {item.value}
                      </span>
                    ) : item.badgeText ? (
                      <span className="topic-badge">
                        <ArrowUp size={11} /> {item.badgeText}
                      </span>
                    ) : (
                      <span className="topic-badge neutral">
                        {item.verification || item.source_date || 'Observed'}
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <Empty text="Collect research observations to see trending topics." />
          )}
        </Card>
      </div>

      {/* Row 3: Key Insights + Popular Keywords */}
      <div className="trend-layout">
        <Card>
          <div className="card-heading">
            <div className="card-title-group">
              <span className="card-title-icon">
                <Lightbulb size={18} />
              </span>
              <h3>Key Insights</h3>
            </div>
          </div>

          {insightItems.length ? (
            <div className="insights-grid">
              {insightItems.map((item, idx) => {
                const { cls, Icon } = insightIcons[idx % insightIcons.length];
                const title = item.title || item.topic || 'Market observation';
                const desc =
                  item.suggested_action ||
                  item.what_it_is ||
                  `Recorded from ${item.source || 'stored research'} on ${item.observation_date || 'unknown date'}.`;
                return (
                  <div className="insight-subcard" key={item.id || idx}>
                    <div className={`insight-icon-circle ${cls}`}>
                      <Icon size={16} />
                    </div>
                    <div>
                      <h4>{title}</h4>
                      <p>{desc}</p>
                    </div>
                    {item.source_url && (
                      <a href={item.source_url} target="_blank" rel="noreferrer">
                        View source
                      </a>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <Empty text="Key insights appear after research observations are collected." />
          )}
        </Card>

        <Card>
          <div className="card-heading">
            <div className="card-title-group">
              <span className="card-title-icon">
                <Tag size={18} />
              </span>
              <h3>Popular Keywords</h3>
            </div>
            {keywords.length > 6 && (
              <button
                className="view-all-link"
                onClick={() => setShowAllKeywords((prev) => !prev)}
              >
                {showAllKeywords ? 'Show less' : 'View All'} <ArrowRight size={13} />
              </button>
            )}
          </div>

          {displayedKeywords.length ? (
            <div className="keyword-tags">
              {displayedKeywords.map((kw) => (
                <button
                  type="button"
                  className="keyword-pill"
                  key={kw}
                  onClick={() => onSearchChange?.(searchQuery === kw ? '' : kw)}
                  title="Filter trends by keyword"
                >
                  {kw}
                </button>
              ))}
            </div>
          ) : (
            <Empty text="No trend keywords stored for this product yet." />
          )}
        </Card>
      </div>
    </>
  );
}

function Assistant({ product }) {
  const [message, setMessage] = useState('');
  const [messages, setMessages] = useState([
    { role: 'assistant', text: 'Ask what to post, what to test, or ask for live market & trend research.' },
  ]);
  const [busy, setBusy] = useState(false);
  const [progressLabel, setProgressLabel] = useState('');
  const [research, setResearch] = useState({
    open: false,
    mode: 'agent',
    loading: false,
    competitors: [],
    events: [],
    results: [],
    error: '',
  });

  const ask = async () => {
    const text = message.trim();
    if (!text || busy) return;
    setMessage('');
    setMessages((items) => [...items, { role: 'user', text }]);

    const wantsCompetitorList =
      /businesses like|who are we competing|list competitors|show competitors/i.test(text);
    if (wantsCompetitorList) {
      setResearch({
        open: true,
        mode: 'competitors',
        loading: true,
        competitors: [],
        events: [],
        results: [],
        error: '',
      });
      setMessages((items) => [
        ...items,
        {
          role: 'assistant',
          text: `I’ll check stored competitors for ${product?.name || 'the selected product'} in the workspace.`,
        },
      ]);
      try {
        const result = await request('/competitors/discover', {
          method: 'POST',
          body: JSON.stringify({ business_id: 1, product_id: product?.id || null }),
        });
        setResearch({
          open: true,
          mode: 'competitors',
          loading: false,
          competitors: result.competitors || [],
          events: [],
          results: [],
          error: '',
        });
      } catch (error) {
        setResearch({
          open: true,
          mode: 'competitors',
          loading: false,
          competitors: [],
          events: [],
          results: [],
          error: error.message || 'Research failed.',
        });
      }
      return;
    }

    setBusy(true);
    setProgressLabel('Analyzing request...');
    try {
      const payloadBody = {
        business_id: 1,
        product_id: product?.id || null,
        message: text,
        history: messages
          .filter((item) => item.role !== 'system')
          .map((item) => ({ role: item.role, content: item.text })),
      };
      let answer = null;
      if (!IS_STATIC_PAGES) {
        try {
          const resp = await fetch(`${API}/assistant/stream`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payloadBody),
          });
          if (resp.ok && resp.body) {
            const reader = resp.body.getReader();
            const decoder = new TextDecoder();
            let buffer = '';
            while (true) {
              const { value, done } = await reader.read();
              if (done) break;
              buffer += decoder.decode(value, { stream: true });
              const lines = buffer.split('\n\n');
              buffer = lines.pop() || '';
              for (const chunk of lines) {
                const dataLine = chunk.split('\n').find((l) => l.startsWith('data: '));
                if (!dataLine) continue;
                const ev = JSON.parse(dataLine.slice(6));
                if (ev.type === 'progress') setProgressLabel(ev.label || 'Working...');
                else if (ev.type === 'tool_call') setProgressLabel(`${ev.api}: ${ev.query || 'searching'}...`);
                else if (ev.type === 'done') answer = ev.data;
                else if (ev.type === 'error') throw new Error(ev.detail || 'Stream error');
              }
            }
          }
        } catch {
          answer = null;
        }
      }
      if (!answer) {
        answer = await request('/assistant', {
          method: 'POST',
          body: JSON.stringify(payloadBody),
        });
      }
      setMessages((items) => [
        ...items,
        {
          role: 'assistant',
          text: answer.answer,
          used: answer.used || [],
          timings: answer.timings || null,
        },
      ]);
      if ((answer.research_events || []).length > 0 || (answer.research_results || []).length > 0) {
        setResearch({
          open: true,
          mode: 'agent',
          loading: false,
          competitors: [],
          events: answer.research_events || [],
          results: answer.research_results || [],
          error: '',
        });
      }
    } catch (error) {
      setMessages((items) => [
        ...items,
        { role: 'assistant', text: error.message || 'The assistant could not answer.' },
      ]);
    } finally {
      setBusy(false);
      setProgressLabel('');
    }
  };

  const hasWorkspaceData =
    research.competitors.length > 0 || research.events.length > 0 || research.results.length > 0;

  return (
    <div className={`assistant-workspace ${research.open ? 'research-open' : ''}`}>
      <section className="assistant-main">
        <div className="page-heading">
          <div>
            <h2>AI Assistant</h2>
            <p>Chat with product context for {product?.name || 'your selected product'}.</p>
          </div>
          {!research.open && hasWorkspaceData && (
            <button
              className="quiet-button"
              onClick={() => setResearch((state) => ({ ...state, open: true }))}
            >
              <Users size={15} /> Reopen research
            </button>
          )}
        </div>

        <Card className="assistant-chat">
          <div className="chat-thread">
            {messages.map((item, index) => (
              <div className={`chat-row ${item.role}`} key={`${item.role}-${index}`}>
                <div className="chat-avatar">
                  {item.role === 'assistant' ? <Bot size={15} /> : 'You'}
                </div>
                <div className="chat-message">
                  <p>{item.text}</p>
                  {item.timings?.total_ms != null && (
                    <span className="timing-pill">{Math.round(item.timings.total_ms)} ms</span>
                  )}
                  {item.used?.length > 0 && (
                    <details>
                      <summary>What I used</summary>
                      {item.used.map((used, usedIndex) => (
                        <div className="used" key={usedIndex}>
                          <Database size={14} />
                          <span>
                            <b>{used.label}</b>
                            {used.detail}
                          </span>
                        </div>
                      ))}
                    </details>
                  )}
                </div>
              </div>
            ))}
            {busy && (
              <div className="chat-row assistant">
                <div className="chat-avatar">
                  <Bot size={15} />
                </div>
                <div className="chat-message typing">{progressLabel || 'Thinking…'}</div>
              </div>
            )}
          </div>

          <div className="chat-composer">
            <input
              aria-label="Message the assistant"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && ask()}
              placeholder="Ask about content, performance, or competitors"
            />
            <button className="primary" onClick={ask} disabled={busy || !message.trim()}>
              <Sparkles size={15} /> Send
            </button>
          </div>
          <small className="chat-disclaimer">
            Answers use the selected product and stored MarketMind context.
          </small>
        </Card>
      </section>

      {research.open && (
        <aside className="research-panel">
          <div className="research-header">
            <div>
              <span className="kicker">Research workspace</span>
              <h3>{research.mode === 'agent' ? 'Live market research' : 'Competitor research'}</h3>
              <small>
                {product?.name || 'Selected product'} · {research.mode === 'agent' ? 'Tavily Search' : 'public sources'}
              </small>
            </div>
            <button
              className="icon-button"
              aria-label="Close research workspace"
              onClick={() => setResearch((state) => ({ ...state, open: false }))}
            >
              <X size={17} />
            </button>
          </div>

          {research.loading ? (
            <div className="research-state">
              <RefreshCw className="spin" size={20} />
              <b>Researching…</b>
              <span>Loading scoped records from MarketMind.</span>
            </div>
          ) : research.error ? (
            <div className="research-state">
              <b>Research unavailable</b>
              <span>{research.error}</span>
              <button
                className="quiet-button"
                onClick={() => setResearch((state) => ({ ...state, open: true }))}
              >
                Keep workspace open
              </button>
            </div>
          ) : research.mode === 'agent' ? (
            <div className="research-results">
              {research.events.length > 0 && (
                <article className="competitor-result">
                  <div className="competitor-result-top">
                    <div>
                      <h4>Execution log</h4>
                      <span>{research.events.filter((e) => e.type === 'tool_call').length} tool call(s)</span>
                    </div>
                    <span className="pill">Verified</span>
                  </div>
                  <div className="topic-list" style={{ marginTop: 8 }}>
                    {research.events.map((ev, idx) => (
                      <div className="topic-row" key={idx}>
                        <div className="topic-text">
                          <b>{ev.type === 'research_started' ? ev.label : `${ev.tool} (${ev.api})`}</b>
                          <small>{ev.type === 'research_started' ? ev.detail : `${ev.query} — ${ev.summary}`}</small>
                        </div>
                        {ev.status && (
                          <span className={`topic-badge ${ev.status === 'error' ? 'neutral' : ''}`}>
                            {ev.status}
                          </span>
                        )}
                      </div>
                    ))}
                  </div>
                </article>
              )}

              {research.results.map((res, idx) => (
                <article className="competitor-result" key={idx}>
                  <div className="competitor-result-top">
                    <div>
                      <h4>
                        {res.tool === 'search_competitors'
                          ? `Competitors: ${res.query}`
                          : res.tool === 'search_market_research'
                            ? `Market research: ${res.query}`
                            : res.tool === 'search_industry_trends'
                              ? `Industry trends: ${res.query}`
                              : res.tool === 'search_news'
                                ? `Recent news: ${res.query}`
                                : `Web research: ${res.query}`}
                      </h4>
                      <span>{res.api}</span>
                    </div>
                    {res.cached && <span className="pill">Cached</span>}
                  </div>

                  {res.metric_note && <p className="research-note">{res.metric_note}</p>}

                  {(res.results || []).length > 0 && (
                    <div className="topic-list" style={{ marginTop: 8 }}>
                      {res.results.map((item, rIdx) => (
                        <div className="topic-row" key={rIdx}>
                          <div className="topic-text">
                            <b>{item.title}</b>
                            <small>{item.content || item.snippet}</small>
                            <small style={{ color: '#64748B', display: 'block', marginTop: 2 }}>
                              {item.score != null ? `Relevance: ${Number(item.score).toFixed(2)}` : ''}
                              {item.score != null && item.published_date ? ' · ' : ''}
                              {item.published_date ? `Published: ${String(item.published_date).slice(0, 10)}` : ''}
                            </small>
                            {(item.url || item.link) && (
                              <a href={item.url || item.link} target="_blank" rel="noreferrer">
                                {item.url || item.link} <ChevronRight size={13} />
                              </a>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {res.source_url && (
                    <a href={res.source_url} target="_blank" rel="noreferrer">
                      Open top source <ChevronRight size={14} />
                    </a>
                  )}
                </article>
              ))}
            </div>
          ) : research.competitors.length ? (
            <div className="research-results">
              <p className="research-note">
                Discovered records are shown as stored. No live web crawling was performed.
              </p>
              {research.competitors.map((item) => (
                <article className="competitor-result" key={item.id}>
                  <div className="competitor-result-top">
                    <div>
                      <h4>{item.name}</h4>
                      <span>{item.location}</span>
                    </div>
                    <span className="pill">{item.engagement_trend}</span>
                  </div>
                  <dl>
                    <div>
                      <dt>Pricing</dt>
                      <dd>{item.price_range}</dd>
                    </div>
                    <div>
                      <dt>Posting</dt>
                      <dd>{item.posting_frequency}</dd>
                    </div>
                    <div>
                      <dt>Content</dt>
                      <dd>{item.content_types}</dd>
                    </div>
                    <div>
                      <dt>Topics</dt>
                      <dd>{item.topics}</dd>
                    </div>
                  </dl>
                  {item.source_url && (
                    <a href={item.source_url} target="_blank" rel="noreferrer">
                      Open public source <ChevronRight size={14} />
                    </a>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <div className="research-state">
              <b>No competitor records found</b>
              <span>MarketMind has no stored product-scoped competitor records to show.</span>
            </div>
          )}
        </aside>
      )}
    </div>
  );
}

function MemoryPage({ profile, analysis }) {
  return (
    <>
      <div className="page-heading">
        <div>
          <h2>Memory</h2>
          <p>Everything MarketMind uses is visible and reviewable.</p>
        </div>
      </div>

      <div className="two-col">
        <Card>
          <div className="card-heading">
            <h3>Business profile</h3>
            <Database size={18} color="#635BFF" />
          </div>
          {profileFields.map(([key, label]) => (
            <div className="memory-row" key={key}>
              <span>{label}</span>
              <b>{profile[key]}</b>
            </div>
          ))}
        </Card>

        <Card>
          <div className="card-heading">
            <h3>Remembered insight</h3>
            <Lightbulb size={18} color="#635BFF" />
          </div>
          <p className="insight">
            {analysis?.summary || 'Run analysis to add your first performance memory.'}
          </p>
          <div className="memory-row">
            <span>Mode</span>
            <b>Local memory fallback</b>
          </div>
          <div className="memory-row">
            <span>Principle</span>
            <b>Retain · recall · reflect</b>
          </div>
        </Card>
      </div>
    </>
  );
}

function AIConfig() {
  const [form, setForm] = useState({
    provider: 'OpenAI-compatible',
    base_url: 'https://api.openai.com/v1',
    model: 'gpt-4o-mini',
    api_key: '',
  });
  const [state, setState] = useState({ loading: true, saved: false, error: '' });

  useEffect(() => {
    request('/ai/config')
      .then((data) =>
        setForm({
          provider: data.provider,
          base_url: data.base_url,
          model: data.model,
          api_key: data.api_key || '',
        })
      )
      .catch((error) => setState({ loading: false, saved: false, error: error.message }))
      .finally(() => setState((current) => ({ ...current, loading: false })));
  }, []);

  const save = async (event) => {
    event.preventDefault();
    setState({ loading: true, saved: false, error: '' });
    try {
      await request('/ai/config', { method: 'PUT', body: JSON.stringify(form) });
      setState({ loading: false, saved: true, error: '' });
    } catch (error) {
      setState({ loading: false, saved: false, error: error.message });
    }
  };

  return (
    <Card style={{ marginBottom: 18 }}>
      <div className="card-heading">
        <div>
          <span className="kicker">AI connection</span>
          <h3>Connect your model</h3>
        </div>
        <Bot size={18} color="#635BFF" />
      </div>
      <p className="muted" style={{ marginTop: 0, marginBottom: 16 }}>
        Use any OpenAI-compatible provider. The API key stays on the MarketMind server and is never sent to React.
      </p>
      <form onSubmit={save}>
        <div className="form-grid">
          <label>
            Provider
            <input
              value={form.provider}
              onChange={(e) => setForm({ ...form, provider: e.target.value })}
              placeholder="OpenAI, 9Router, Ollama"
            />
          </label>
          <label>
            Model
            <input
              required
              value={form.model}
              onChange={(e) => setForm({ ...form, model: e.target.value })}
              placeholder="gpt-4o-mini"
            />
          </label>
          <label>
            Base URL
            <input
              required
              value={form.base_url}
              onChange={(e) => setForm({ ...form, base_url: e.target.value })}
              placeholder="https://api.openai.com/v1"
            />
          </label>
          <label>
            API key
            <input
              type="password"
              value={form.api_key}
              onChange={(e) => setForm({ ...form, api_key: e.target.value })}
              placeholder="Leave masked value unchanged to keep it"
            />
          </label>
        </div>
        <div className="form-actions">
          {state.saved && <span className="save-state">Saved</span>}
          {state.error && <span className="error-text">{state.error}</span>}
          <button className="primary" disabled={state.loading} type="submit">
            <Save size={16} /> {state.loading ? 'Saving…' : 'Save AI connection'}
          </button>
        </div>
      </form>
    </Card>
  );
}

function ProductsManager({ products, activeProduct, onCreateAndActivate, onActivate, onUpdate, onDelete }) {
  const [form, setForm] = useState({
    name: '',
    category: '',
    description: '',
    target_audience: '',
    target_geography: '',
    marketing_goal: '',
  });
  const [editingId, setEditingId] = useState(null);
  const [editForm, setEditForm] = useState({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const submit = async (e) => {
    e.preventDefault();
    if (!form.name.trim() || saving) return;
    setSaving(true);
    setError('');
    try {
      await onCreateAndActivate(form);
      setForm({
        name: '',
        category: '',
        description: '',
        target_audience: '',
        target_geography: '',
        marketing_goal: '',
      });
    } catch (err) {
      setError(err?.message || 'Could not create product.');
    } finally {
      setSaving(false);
    }
  };

  const startEdit = (p) => {
    setEditingId(p.id);
    setEditForm({
      name: p.name || '',
      category: p.category || '',
      description: p.description || '',
      target_audience: p.target_audience || '',
      target_geography: p.target_geography || '',
      marketing_goal: p.marketing_goal || '',
    });
  };

  const saveEdit = async (e) => {
    e.preventDefault();
    if (!editingId || !editForm.name?.trim() || saving) return;
    setSaving(true);
    setError('');
    try {
      await onUpdate(editingId, editForm);
      setEditingId(null);
    } catch (err) {
      setError(err?.message || 'Could not update product.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card style={{ marginBottom: 18 }}>
      <div className="card-heading">
        <div>
          <span className="kicker">Product workspaces</span>
          <h3>Manage products</h3>
        </div>
        <Box size={18} color="#635BFF" />
      </div>
      <p className="muted" style={{ marginTop: 0, marginBottom: 14 }}>
        Each product keeps isolated posts, trends, competitors, and AI memory. Active:{' '}
        <b>{activeProduct?.name || 'None'}</b> ({products.length} total).
      </p>

      {products.length > 0 && (
        <div className="topic-list" style={{ marginBottom: 18 }}>
          {products.map((p) => (
            <div className="topic-row" key={p.id} style={{ alignItems: 'flex-start', gap: 12 }}>
              {editingId === p.id ? (
                <form onSubmit={saveEdit} style={{ width: '100%' }}>
                  <div className="form-grid">
                    <label>
                      Product name
                      <input
                        required
                        value={editForm.name || ''}
                        onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                      />
                    </label>
                    <label>
                      Category
                      <input
                        value={editForm.category || ''}
                        onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}
                      />
                    </label>
                    <label>
                      Target geography
                      <input
                        value={editForm.target_geography || ''}
                        onChange={(e) => setEditForm({ ...editForm, target_geography: e.target.value })}
                      />
                    </label>
                    <label>
                      Target audience
                      <input
                        value={editForm.target_audience || ''}
                        onChange={(e) => setEditForm({ ...editForm, target_audience: e.target.value })}
                      />
                    </label>
                  </div>
                  <div className="form-actions" style={{ marginTop: 8 }}>
                    <button className="ghost" type="button" onClick={() => setEditingId(null)}>
                      Cancel
                    </button>
                    <button className="primary" type="submit" disabled={saving}>
                      <Save size={14} /> Save product
                    </button>
                  </div>
                </form>
              ) : (
                <>
                  <div className="topic-text">
                    <b>
                      {p.name} {p.id === activeProduct?.id && <span className="pill">Active</span>}
                    </b>
                    <small>
                      {[p.category, p.target_geography].filter(Boolean).join(' · ') || 'No category set'}
                    </small>
                  </div>
                  <div style={{ display: 'flex', gap: 8, flexShrink: 0 }}>
                    {p.id !== activeProduct?.id && (
                      <button className="ghost" type="button" onClick={() => onActivate(p.id)}>
                        Activate
                      </button>
                    )}
                    <button className="ghost" type="button" onClick={() => startEdit(p)}>
                      Edit
                    </button>
                    <button className="ghost" type="button" onClick={() => onDelete(p.id)} title="Delete product">
                      <Trash2 size={14} />
                    </button>
                  </div>
                </>
              )}
            </div>
          ))}
        </div>
      )}

      <form onSubmit={submit}>
        <div className="form-grid">
          <label>
            Product name
            <input
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="e.g. Bridal Maggam Blouses"
            />
          </label>
          <label>
            Category
            <input
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
              placeholder="e.g. Women's Boutique & Tailoring"
            />
          </label>
          <label>
            Target audience
            <input
              value={form.target_audience}
              onChange={(e) => setForm({ ...form, target_audience: e.target.value })}
              placeholder="e.g. Brides and families"
            />
          </label>
          <label>
            Target geography
            <input
              value={form.target_geography}
              onChange={(e) => setForm({ ...form, target_geography: e.target.value })}
              placeholder="e.g. Hyderabad, India"
            />
          </label>
          <label>
            Description
            <input
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="Short product description"
            />
          </label>
          <label>
            Marketing goal
            <input
              value={form.marketing_goal}
              onChange={(e) => setForm({ ...form, marketing_goal: e.target.value })}
              placeholder="e.g. Increase bridal orders"
            />
          </label>
        </div>
        <div className="form-actions">
          {error && <span className="error-text">{error}</span>}
          <button className="primary" disabled={saving} type="submit">
            <Save size={16} /> {saving ? 'Creating…' : 'Create & activate product'}
          </button>
        </div>
      </form>
    </Card>
  );
}

function SettingsPage({ profile, setProfile, reset }) {
  const [form, setForm] = useState(profile);

  useEffect(() => {
    setForm(profile);
  }, [profile]);

  const save = async (e) => {
    e.preventDefault();
    setProfile(await request('/business/1', { method: 'PUT', body: JSON.stringify(form) }));
  };

  return (
    <>
      <div className="page-heading">
        <div>
          <h2>Settings</h2>
          <p>Change your business context and every future recommendation follows.</p>
        </div>
      </div>

      <Card>
        <div className="card-heading">
          <h3>Business profile</h3>
        </div>
        <form onSubmit={save}>
          <div className="form-grid">
            {profileFields.map(([key, label]) => (
              <label key={key}>
                {label}
                <input
                  required
                  value={form[key] || ''}
                  onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                />
              </label>
            ))}
          </div>
          <div className="form-actions">
            <button className="primary" type="submit">
              <Save size={16} /> Save profile
            </button>
          </div>
        </form>
      </Card>

      <Card className="danger-card">
        <h3>Demo controls</h3>
        <p>Reset the demo to return to the Sweet Corner sample business.</p>
        <button className="quiet-button" onClick={reset}>
          Reset demo
        </button>
      </Card>
    </>
  );
}

function App() {
  const [page, setPage] = useState('trends');
  const [profile, setProfile] = useState(null);
  const [products, setProducts] = useState([]);
  const [activeProduct, setActiveProduct] = useState(null);
  const [posts, setPosts] = useState([]);
  const [analysis, setAnalysis] = useState(null);
  const [post, setPost] = useState(null);
  const [error, setError] = useState('');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');

  const load = async (productId = activeProduct?.id) => {
    try {
      const [p, productList] = await Promise.all([
        request('/business/1'),
        request('/business/1/products'),
      ]);
      const selected =
        productList.find((item) => item.id === productId) ||
        productList.find((item) => item.active) ||
        productList[0] ||
        null;
      const postsQuery = selected?.id ? `business_id=1&product_id=${selected.id}` : 'business_id=1';
      const [ps, currentAnalysis] = await Promise.all([
        request(`/posts?${postsQuery}`),
        request('/analyze', {
          method: 'POST',
          body: JSON.stringify({ business_id: 1, product_id: selected?.id || null, include_ai: false }),
        }),
      ]);
      setProfile(p);
      setPosts(ps);
      setProducts(productList);
      setActiveProduct(selected);
      setAnalysis(currentAnalysis);
      setPost(null);
    } catch {
      setError('Start the backend with make dev.');
    }
  };

  useEffect(() => {
    load(Number(localStorage.getItem('marketmind-product-id')) || undefined);
  }, []);

  if (!profile) {
    return <div className="loading-screen">Loading MarketMind…</div>;
  }

  const generate = async () => {
    try {
      setPost(
        await request('/generate-post', {
          method: 'POST',
          body: JSON.stringify({
            business_id: 1,
            product_id: activeProduct?.id || null,
            topic: 'weekend offer',
            post_type: 'reel',
          }),
        })
      );
    } catch (e) {
      setError(e.message);
    }
  };

  const analyze = async () => {
    try {
      setAnalysis(
        await request('/analyze', {
          method: 'POST',
          body: JSON.stringify({ business_id: 1, product_id: activeProduct?.id || null }),
        })
      );
    } catch (e) {
      setError(e.message);
    }
  };

  const importCsv = async (content) => {
    const query = activeProduct?.id
      ? `business_id=1&product_id=${activeProduct.id}`
      : 'business_id=1';
    const result = await request(`/posts/import-csv?${query}`, {
      method: 'POST',
      headers: { 'Content-Type': 'text/csv' },
      body: content,
    });
    await load(activeProduct?.id);
    return result;
  };

  const activateProduct = async (id) => {
    const selected = await request(`/business/1/products/${id}/activate`, {
      method: 'POST',
    });
    localStorage.setItem('marketmind-product-id', String(selected.id));
    setActiveProduct(selected);
    await load(selected.id);
  };

  const createAndActivateProduct = async (form) => {
    const created = await request('/business/1/products', {
      method: 'POST',
      body: JSON.stringify(form),
    });
    const selected = await request(`/business/1/products/${created.id}/activate`, {
      method: 'POST',
    });
    localStorage.setItem('marketmind-product-id', String(selected.id));
    await load(selected.id);
  };

  const updateProductItem = async (id, form) => {
    await request(`/business/1/products/${id}`, {
      method: 'PUT',
      body: JSON.stringify(form),
    });
    await load(activeProduct?.id || id);
  };

  const deleteProductItem = async (id) => {
    await request(`/business/1/products/${id}`, { method: 'DELETE' });
    if (activeProduct?.id === id) {
      localStorage.removeItem('marketmind-product-id');
      await load(null);
    } else {
      await load(activeProduct?.id);
    }
  };

  const clearProductPosts = async () => {
    const qs = activeProduct?.id ? `business_id=1&product_id=${activeProduct.id}` : 'business_id=1';
    await request(`/posts?${qs}`, { method: 'DELETE' });
    setPost(null);
    await load(activeProduct?.id);
  };

  const reset = async () => {
    try {
      await request('/reset-demo', { method: 'POST' });
      window.location.reload();
    } catch (e) {
      setError(e.message);
    }
  };

  const selectPage = (key) => {
    setPage(key);
    setMobileMenuOpen(false);
  };

  const initials = profile.name
    .split(' ')
    .map((w) => w[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="app-shell">
      <div
        className={`sidebar-backdrop ${mobileMenuOpen ? 'open' : ''}`}
        onClick={() => setMobileMenuOpen(false)}
      />

      <aside className={`sidebar ${mobileMenuOpen ? 'open' : ''}`}>
        <div className="sidebar-top">
          <div className="brand">
            <span className="brand-mark">
              <BrandLogo />
            </span>
            <span>MarketMind</span>
          </div>
          <button
            className="icon-button sidebar-close"
            aria-label="Close navigation"
            onClick={() => setMobileMenuOpen(false)}
          >
            <X size={18} />
          </button>
        </div>

        <div className="sidebar-selector">
          <Box className="selector-icon" size={16} />
          <select
            aria-label="Select product"
            value={activeProduct?.id || ''}
            onChange={async (e) => {
              const selected = await request(`/business/1/products/${e.target.value}/activate`, {
                method: 'POST',
              });
              setActiveProduct(selected);
              setProducts(products.map((item) => ({ ...item, active: item.id === selected.id })));
              localStorage.setItem('marketmind-product-id', String(selected.id));
              await load(selected.id);
            }}
          >
            <option value="" disabled>
              Select product
            </option>
            {products.map((item) => (
              <option value={item.id} key={item.id}>
                {item.name}
              </option>
            ))}
          </select>
          <ChevronDown className="selector-chevron" size={15} />
        </div>

        <nav className="sidebar-nav">
          {primaryNav.map(([key, label, Icon]) => (
            <button
              className={page === key ? 'active' : ''}
              onClick={() => selectPage(key)}
              key={key}
            >
              <Icon size={17} />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-divider" />

        <nav className="sidebar-nav">
          <button
            className={page === 'settings' ? 'active' : ''}
            onClick={() => selectPage('settings')}
          >
            <Settings size={17} />
            <span>Settings</span>
          </button>
        </nav>

        <div className="sidebar-foot">
          <div className="context-card">
            <div className="context-card-head">
              <Sparkles size={15} />
              <span>{profile.name}</span>
            </div>
            <p>
              {profile.category} · {profile.location}
            </p>
            <button className="context-card-btn" onClick={() => selectPage('assistant')}>
              Ask Strategist
            </button>
          </div>
        </div>
      </aside>

      <main className="content">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="mobile-menu"
              aria-label="Open navigation"
              onClick={() => setMobileMenuOpen(true)}
            >
              <Menu size={18} />
            </button>
            <div className="search-box">
              <Search size={16} />
              <input
                aria-label="Search for trends, topics"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  if (page !== 'trends' && e.target.value.trim()) {
                    setPage('trends');
                  }
                }}
                placeholder="Search for trends, topics..."
              />
            </div>
          </div>

          <div className="top-actions">
            <span className="mode-badge">
              <i /> Demo data
            </span>
            <span className="mode-badge local">
              <i /> Local memory
            </span>
            <button
              className="icon-button"
              aria-label="Notifications"
              onClick={() => selectPage('trends')}
              title="View market trends"
            >
              <Bell size={18} />
              <span className="notif-dot" />
            </button>
            <div className="avatar-badge" title={`${profile.name} (${profile.location})`}>
              {initials}
            </div>
          </div>
        </header>

        <div className="page">
          {page === 'dashboard' && (
            <Dashboard
              key={activeProduct?.id || 'none'}
              profile={profile}
              posts={posts}
              analysis={analysis}
              onGenerate={generate}
              onNavigate={selectPage}
            />
          )}
          {page === 'intelligence' && (
            <Intelligence key={activeProduct?.id || 'none'} product={activeProduct} profile={profile} />
          )}
          {page === 'trends' && (
            <Trends
              key={activeProduct?.id || 'none'}
              product={activeProduct}
              searchQuery={searchQuery}
              onSearchChange={setSearchQuery}
            />
          )}
          {page === 'analytics' && (
            <Analytics
              key={activeProduct?.id || 'none'}
              posts={posts}
              analysis={analysis}
              onAnalyze={analyze}
              onImport={importCsv}
              onClear={clearProductPosts}
            />
          )}
          {page === 'strategy' && (
            <Strategy key={activeProduct?.id || 'none'} post={post} onGenerate={generate} profile={profile} />
          )}
          {page === 'assistant' && <Assistant key={activeProduct?.id || 'none'} product={activeProduct} />}
          {page === 'memory' && <MemoryPage key={activeProduct?.id || 'none'} profile={profile} analysis={analysis} />}
          {page === 'settings' && (
            <>
              <ProductsManager
                products={products}
                activeProduct={activeProduct}
                onCreateAndActivate={createAndActivateProduct}
                onActivate={activateProduct}
                onUpdate={updateProductItem}
                onDelete={deleteProductItem}
              />
              <AIConfig />
              <SettingsPage profile={profile} setProfile={setProfile} reset={reset} />
            </>
          )}
        </div>
      </main>

      {error && (
        <button className="toast" onClick={() => setError('')}>
          {error} <X size={14} />
        </button>
      )}
    </div>
  );
}

createRoot(document.getElementById('root')).render(<App />);
