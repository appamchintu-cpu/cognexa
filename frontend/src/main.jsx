import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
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
  ChevronLeft,
  ChevronRight,
  Clipboard,
  Database,
  FileText,
  Flame,
  Hash,
  Home,
  Key,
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
  Legend,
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

const API = import.meta.env.VITE_API_URL || '';
const USER_ID = (() => {
  const existing = localStorage.getItem('marketmind_user_id');
  if (existing) return existing;
  const id = crypto.randomUUID();
  localStorage.setItem('marketmind_user_id', id);
  return id;
})();
const KEY_STORAGE = 'marketmind_byok_keys';
const readByokKeys = () => {
  try { return JSON.parse(localStorage.getItem(KEY_STORAGE) || '{}'); } catch { return {}; }
};
const byokHeaders = () => {
  const keys = readByokKeys();
  const map = {
    ai_base_url: 'X-AI-Base-Url', ai_model: 'X-AI-Model', ai_api_key: 'X-AI-Api-Key',
    HINDSIGHT_API_URL: 'X-Hindsight-Url', HINDSIGHT_API_KEY: 'X-Hindsight-Key',
    // Tavily/SerpApi/YouTube/SearchApi keys are server-managed: never sent from the browser.
  };
  return Object.fromEntries(Object.entries(map).filter(([key]) => keys[key]).map(([key, header]) => [header, keys[key]]));
};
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
  ['simulator', 'Idea Simulator', Bot],
  ['intelligence', 'Competitors', Users],
  ['trends', 'Trends', TrendingUp],
  ['analytics', 'Social Analytics', BarChart3],
  ['memory', 'Memory', Database],
];

async function request(path, options = {}) {
  if (IS_STATIC_PAGES) {
    return demoRequest(path, options);
  }
  let response;
  try {
    response = await fetch(`${API}${path}`, {
      headers: { 'Content-Type': 'application/json', 'X-User-Id': USER_ID, ...byokHeaders(), ...(options.headers || {}) },
      ...options,
    });
  } catch {
    return demoRequest(path, options);
  }
  const contentType = response.headers.get('content-type') || '';
  if (response.ok && response.status !== 204 && !contentType.includes('application/json')) {
    // Vite SPA fallback returns index.html with 200 when the API proxy is missing.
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

function Empty({ text, action, onClick, disabled = false }) {
  return (
    <div className="empty">
      <p>{text}</p>
      {action && (
        <button className="primary" onClick={onClick} disabled={disabled}>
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
      <rect x="2" y="13" width="5" height="10" rx="2.5" fill="#4A6FA5" />
      <rect x="10.5" y="7" width="5" height="16" rx="2.5" fill="#14284B" />
      <rect x="19" y="3" width="5" height="20" rx="2.5" fill="#D4A24C" />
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
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#DAE0EA" />
                  <XAxis
                    dataKey="shortLabel"
                    tick={{ fontSize: 11, fill: '#5D6B82' }}
                    axisLine={{ stroke: '#DAE0EA' }}
                    tickLine={false}
                    interval="preserveStartEnd"
                  />
                  <YAxis
                    width={44}
                    tickFormatter={formatCompactNumber}
                    tick={{ fontSize: 11, fill: '#5D6B82' }}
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
                  <Bar dataKey="engagement" fill="#4A6FA5" radius={[6, 6, 0, 0]} maxBarSize={38} />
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
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#DAE0EA" />
                  <XAxis
                    dataKey="name"
                    tick={{ fontSize: 11, fill: '#5D6B82' }}
                    axisLine={{ stroke: '#DAE0EA' }}
                    tickLine={false}
                  />
                  <YAxis
                    width={44}
                    tickFormatter={formatCompactNumber}
                    tick={{ fontSize: 11, fill: '#5D6B82' }}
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
          <p>Numbers are computed in Cognexa; AI only explains the pattern.</p>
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
            <Lightbulb size={18} color="#4A6FA5" />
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
          { key: 'likes', title: 'Likes', kind: 'bar', color: '#4A6FA5', formatter: formatCompactNumber },
          { key: 'comments', title: 'Comments', kind: 'line', color: '#0EA5E9', formatter: formatCompactNumber },
          { key: 'shares', title: 'Shares', kind: 'bar', color: '#D4A24C', formatter: formatCompactNumber },
          { key: 'engagement_rate', title: 'Engagement rate', kind: 'line', color: '#10B981', formatter: formatPercent },
          { key: 'reach', title: 'Reach', kind: 'area', color: '#F59E0B', formatter: formatCompactNumber },
          { key: 'impressions', title: 'Impressions', kind: 'bar', color: '#14284B', formatter: formatCompactNumber },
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
                            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#DAE0EA" />
                            <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={{ stroke: '#CBD5E1' }} tickLine={false} />
                            <YAxis width={46} tickFormatter={metric.formatter} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                            <Tooltip formatter={(v) => [metric.formatter(v), metric.title]} />
                            <Line type="monotone" dataKey={metric.key} stroke={metric.color} strokeWidth={2.5} dot={{ r: 3 }} />
                          </LineChart>
                        ) : metric.kind === 'area' ? (
                          <AreaChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 4 }}>
                            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#DAE0EA" />
                            <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={{ stroke: '#CBD5E1' }} tickLine={false} />
                            <YAxis width={46} tickFormatter={metric.formatter} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                            <Tooltip formatter={(v) => [metric.formatter(v), metric.title]} />
                            <Area type="monotone" dataKey={metric.key} stroke={metric.color} fill={metric.color} fillOpacity={0.16} strokeWidth={2} />
                          </AreaChart>
                        ) : (
                          <BarChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 4 }}>
                            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#DAE0EA" />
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
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#DAE0EA" />
                        <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                        <YAxis width={38} tickFormatter={formatCompactNumber} tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                        <Tooltip formatter={(v) => [Number(v).toLocaleString(), 'Value']} />
                        <Line type="monotone" dataKey="value" stroke="#4A6FA5" strokeWidth={2} dot={{ r: 3 }} />
                      </LineChart>
                    ) : (
                      <BarChart data={ins.chart_data} margin={{ top: 6, right: 10, left: 0, bottom: 2 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#DAE0EA" />
                        <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                        <YAxis width={38} tickFormatter={formatCompactNumber} tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                        <Tooltip formatter={(v) => [Number(v).toLocaleString(), 'Value']} />
                        <Bar dataKey="value" fill="#4A6FA5" radius={[4, 4, 0, 0]} maxBarSize={32} />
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



function normalizeTrendSeed(value, fallback = 'embroidery') {
  let clean = String(value || '').trim();
  if (!clean) return fallback;
  // Split compound product names like "Embroidery Designs and Blouses" -> "Embroidery Designs"
  if (/\s+and\s+/i.test(clean)) {
    clean = clean.split(/\s+and\s+/i)[0].trim();
  }
  clean = clean.replace(/\s+(and|anc|the|for)$/i, '').trim();
  return clean || fallback;
}

function Trends({ product, searchQuery, onSearchChange }) {
  const [range, setRange] = useState('30');
  const [granularity, setGranularity] = useState('weekly');
  const [intel, setIntel] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [topicLimit, setTopicLimit] = useState(10);
  const [keywordLimit, setKeywordLimit] = useState(10);
  const [activeSeriesIndex, setActiveSeriesIndex] = useState(0);
  const [rateLimited, setRateLimited] = useState(false);
  const [restoringLegacy, setRestoringLegacy] = useState(false);
  const [restoreMessage, setRestoreMessage] = useState('');

  const loadTrends = async () => {
    setLoading(true);
    setError('');
    setRateLimited(false);
    try {
      const rawSeed = searchQuery?.trim() || product?.name || '';
      const seedTopic = normalizeTrendSeed(rawSeed);
      const payload = {
        business_id: 1,
        product_id: product?.id || null,
        seed_topic: seedTopic,
        granularity,
        range_days: Number(range),
        include_research: true,
        include_topic_discovery: false,
        include_youtube: true,
        include_web_research: false,
        include_ai_insights: false,
      };
      console.log('Request payload:', payload);
      const data = await request('/trends/intelligence', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      console.log('API Response keys:', Object.keys(data));
      console.log('related_topics_breakdown:', data.related_topics_breakdown?.length, 'items');
      console.log('related_queries:', data.related_queries?.length, 'items');
      setIntel(data);
    } catch (err) {
      setError(err?.message || 'Unable to load trend data.');
      setIntel(null);
    } finally {
      setLoading(false);
    }
  };

  const restoreLegacyHistory = async () => {
    setRestoringLegacy(true);
    setRestoreMessage('');
    try {
      const result = await request('/trends/restore-legacy', {
        method: 'POST',
        body: JSON.stringify({
          business_id: 1,
          product_id: product?.id || null,
          seed_topic: normalizeTrendSeed(searchQuery?.trim() || product?.name || ''),
        }),
      });
      if (result.observations_copied > 0) {
        await loadTrends();
        setRestoreMessage(`Restored ${result.observations_copied} saved observations for this product.`);
      } else {
        setRestoreMessage('No legacy chart history was found for this product, or it is already in this user scope.');
      }
    } catch (err) {
      setRestoreMessage(err?.message || 'Could not restore saved chart history.');
    } finally {
      setRestoringLegacy(false);
    }
  };

  const handleTopicClick = async (topicName) => {
    // Fetch only the selected series; preserve topics, keywords, and videos.

    setLoading(true);
    setError('');
    setRateLimited(false);
    try {
      const response = await request('/trends/timeseries', {
        method: 'POST',
        body: JSON.stringify({
          business_id: 1,
          product_id: product?.id || null,
          topic: topicName,
          range_days: Number(range),
          granularity,
        }),
      });
      
      if (response.rate_limited) {
        setRateLimited(true);
      }
      
      // Replace only the graph series; retain related topics, queries, and videos.
      if (response.time_series && response.time_series.length > 0) {
        setIntel(prev => ({ ...prev, time_series: response.time_series }));
        setActiveSeriesIndex(0);
      } else if (response.error) {
        // Backend returned an error (e.g. SerpApi 400/403/502)
        setError(`No data available: ${response.error}`);
      } else if (response.rate_limited) {
        setError('SerpApi rate limit reached — showing cached topics only');
      }
    } catch (err) {
      setError(err?.message || 'Could not load topic timeseries');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setActiveSeriesIndex(0); // Reset to first topic when product changes
    const timer = setTimeout(loadTrends, 250);
    return () => clearTimeout(timer);
  }, [product?.id, range, granularity, searchQuery]);

  const series = useMemo(() => {
    const rows = intel?.time_series || [];
    const grouped = {};
    rows.forEach((row) => {
      const date = row.period_start || row.date;
      const topic = row.related_topic || row.topic;
      const value = Number(row.metric_value ?? row.value);
      if (!date || !topic || !Number.isFinite(value)) return;
      grouped[date] ||= { date };
      grouped[date][topic] = value;
    });
    return Object.values(grouped).sort((a, b) => a.date.localeCompare(b.date));
  }, [intel]);

  const topics = intel?.related_topics_breakdown || [];
  const keywords = intel?.related_queries || [];
  const videos = [...(intel?.youtube?.most_viewed || []), ...(intel?.youtube?.recent_relevant || [])]
    .filter((video, index, all) => video.video_id && all.findIndex((item) => item.video_id === video.video_id) === index)
    .slice(0, 10);
  
  // Debug logging
  if (intel && !loading) {
    console.log('Trends Debug:', {
      topics_count: topics.length,
      keywords_count: keywords.length,
      videos_count: videos.length,
      sample_topic: topics[0],
      sample_keyword: keywords[0],
      sample_video: videos[0]
    });
  }
  const topicSeries = [...new Set(series.flatMap((row) => Object.keys(row).filter((key) => key !== 'date')))];
  const colors = ['#635BFF', '#10B981', '#F59E0B', '#EC4899', '#0EA5E9'];
  const activeTopic = topicSeries[activeSeriesIndex] || topicSeries[0];
  
  const nextSeries = () => {
    if (activeSeriesIndex < topicSeries.length - 1) {
      setActiveSeriesIndex(activeSeriesIndex + 1);
    }
  };
  
  const prevSeries = () => {
    if (activeSeriesIndex > 0) {
      setActiveSeriesIndex(activeSeriesIndex - 1);
    }
  };

  return (
    <>
      <div className="page-heading">
        <div>
          <span className="kicker">Trend Overview</span>
          <h1>Search Interest & Market Signals</h1>
          <p>Actual provider observations for {product?.name || 'the selected product'}.</p>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {['30', '90', '365', '1825'].map((days) => (
            <button key={days} type="button" className={range === days ? 'primary' : 'quiet-button'} onClick={() => setRange(days)}>
              {days === '30' ? 'Last 30 Days' : days === '90' ? 'Last 90 Days' : days === '365' ? 'Last 12 Months' : 'Last 5 Years'}
            </button>
          ))}
        </div>
      </div>

      {error && <div className="banner warning">{error}</div>}
      {rateLimited && <div className="banner warning" style={{ background: '#FEF3C7', border: '1px solid #F59E0B', color: '#92400E' }}>SerpApi rate limit reached — showing cached series only</div>}
      {intel?.provider_errors && Object.keys(intel.provider_errors).length > 0 && (
        <div className="banner warning" style={{ background: '#FEE2E2', border: '1px solid #DC2626', color: '#7F1D1D' }}>
          <strong>Provider errors:</strong>
          {Object.entries(intel.provider_errors).map(([provider, error]) => (
            <div key={provider} style={{ marginTop: 4 }}>• {provider}: {error}</div>
          ))}
        </div>
      )}

      <Card>
        <div className="card-heading">
          <div>
            <span className="kicker">Section 1</span>
            <h2>Search Interest Graph</h2>
            <p className="muted">Google Trends relative interest index (0–100), not search volume. Geography: {intel?.geography_scope || 'provider data pending'}.</p>
          </div>
          <div className="segmented-tabs">
            {['weekly', 'monthly'].map((value) => (
              <button key={value} type="button" className={granularity === value ? 'selected' : ''} onClick={() => setGranularity(value)}>
                {value === 'weekly' ? 'Weekly' : 'Monthly'}
              </button>
            ))}
          </div>
        </div>
        {loading ? <div className="loading">Loading verified search-interest observations...</div> : series.length ? (
          <>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0 20px 10px', gap: 12 }}>
              <button type="button" className="icon-button" onClick={prevSeries} disabled={activeSeriesIndex === 0} style={{ opacity: activeSeriesIndex === 0 ? 0.3 : 1 }}>
                <ChevronLeft size={20} />
              </button>
              <div style={{ flex: 1, textAlign: 'center' }}>
                <strong style={{ fontSize: 14 }}>{activeTopic}</strong>
                <p className="muted" style={{ fontSize: 12, margin: '4px 0 0' }}>{activeSeriesIndex + 1} of {topicSeries.length}</p>
              </div>
              <button type="button" className="icon-button" onClick={nextSeries} disabled={activeSeriesIndex === topicSeries.length - 1} style={{ opacity: activeSeriesIndex === topicSeries.length - 1 ? 0.3 : 1 }}>
                <ChevronRight size={20} />
              </button>
            </div>
            <div className="trend-chart" style={{ height: 340 }}>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={series} margin={{ top: 10, right: 20, left: 0, bottom: 5 }}>
                  <CartesianGrid stroke="#E2E8F0" strokeDasharray="3 3" />
                  <XAxis dataKey="date" tick={{ fill: '#64748B', fontSize: 12 }} />
                  <YAxis domain={[0, 100]} ticks={[0, 20, 40, 60, 80, 100]} tick={{ fill: '#64748B', fontSize: 12 }} />
                  <Tooltip formatter={(value) => [`${value} / 100`, 'Interest index']} labelFormatter={(label) => `Date: ${label}`} />
                  <Line type="monotone" dataKey={activeTopic} stroke={colors[0]} strokeWidth={2} dot={{ r: 4 }} connectNulls={false} name={activeTopic} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </>
        ) : (
          <>
            <Empty
              text="No verified SerpApi historical observations are available for this date range yet."
              action={restoringLegacy ? 'Restoring…' : 'Restore saved history'}
              onClick={restoreLegacyHistory}
              disabled={restoringLegacy}
            />
            {restoreMessage && <p className="muted" role="status">{restoreMessage}</p>}
          </>
        )}
      </Card>

      <div className="two-col" style={{ marginTop: 18 }}>
        <Card>
          <div className="card-heading"><div><span className="kicker">Section 2A</span><h2>Trending Topics</h2></div>{topics.length > 10 && <button type="button" className="view-all-link" onClick={() => setTopicLimit(topicLimit > 10 ? 10 : topics.length)}>{topicLimit > 10 ? 'Show less' : 'View All'} <ArrowRight size={13} /></button>}</div>
          {topics.length ? <div className="stack" style={{ gap: 8 }}>{topics.slice(0, topicLimit).map((item, index) => <button key={`${item.topic}-${index}`} type="button" className="quiet-button" style={{ width: '100%', justifyContent: 'space-between', textAlign: 'left', border: '1px solid #E2E8F0', borderRadius: 8, padding: '9px 10px' }} onClick={() => handleTopicClick(item.topic)}><span><strong>{index + 1}. </strong>{item.topic}</span><span style={{ display: 'flex', gap: 6, alignItems: 'center' }}>{item.classification && <span className="pill">{item.classification}</span>}{item.change_pct != null && <span className="pill">{item.change_pct > 0 ? '+' : ''}{item.change_pct}%</span>}</span></button>)}</div> : <Empty text="No related topics were returned by SerpApi." />}
        </Card>

        <Card>
          <div className="card-heading"><div><span className="kicker">Section 2B</span><h2>Trending Keywords</h2></div>{keywords.length > 10 && <button type="button" className="view-all-link" onClick={() => setKeywordLimit(keywordLimit > 10 ? 10 : keywords.length)}>{keywordLimit > 10 ? 'Show less' : 'View All'} <ArrowRight size={13} /></button>}</div>
          {keywords.length ? <div className="stack" style={{ gap: 8 }}>{keywords.slice(0, keywordLimit).map((item, index) => <button key={`${item.topic}-${index}`} type="button" className="quiet-button" style={{ width: '100%', justifyContent: 'space-between', textAlign: 'left', border: '1px solid #E2E8F0', borderRadius: 8, padding: '9px 10px' }} onClick={() => handleTopicClick(item.topic)}><span><strong>{index + 1}. </strong>{item.topic}</span><span style={{ display: 'flex', gap: 6, alignItems: 'center' }}>{item.classification && <span className="pill">{item.classification}</span>}{item.value != null && <span className="pill">{item.value}</span>}</span></button>)}</div> : <Empty text="No related search queries were returned by SerpApi." />}
        </Card>
      </div>

      <Card style={{ marginTop: 18 }}>
        <div className="card-heading"><div><span className="kicker">Section 3</span><h2>Trending YouTube Videos</h2><p className="muted">YouTube views are not Google search volume.</p></div></div>
        {loading ? <div className="loading">Loading YouTube videos...</div> : videos.length ? <div className="video-grid">{videos.map((video) => <a key={video.video_id} href={video.url} target="_blank" rel="noreferrer" className="video-card">{video.thumbnail ? <img src={video.thumbnail} alt="" /> : <div className="video-thumb-empty">No thumbnail</div>}<div className="video-card-body"><strong>{video.title || 'Untitled video'}</strong><span>{video.channel_title || 'Unknown channel'}</span><span>{video.view_count != null ? `${formatCompactNumber(video.view_count)} views` : 'Views unavailable'} · {String(video.published_at || '').slice(0, 10) || 'Date unavailable'}</span></div></a>)}</div> : <Empty text={intel?.provider_statuses?.find((item) => item.provider === 'youtube')?.available === false ? 'YouTube Data API is unavailable. Configure YOUTUBE_API_KEY on the backend.' : 'No YouTube videos were returned for this topic.'} />}
      </Card>
    </>
  );
} 

function TrendsLegacy({ product }) {
  const [trends, setTrends] = useState([]);
  const [live, setLive] = useState(null);
  const [loading, setLoading] = useState(true);
  const [showAllTopics, setShowAllTopics] = useState(false);
  const [showAllKeywords, setShowAllKeywords] = useState(false);

  // Trend Intelligence (extended Trends Overview)
  const [seedTopic, setSeedTopic] = useState('');
  const [granularity, setGranularity] = useState('weekly');
  const [intel, setIntel] = useState(null);
  const [intelLoading, setIntelLoading] = useState(false);
  const [intelError, setIntelError] = useState('');
  const [hiddenSeries, setHiddenSeries] = useState({});

  const runIntelligence = async (topicOverride = null, granOverride = null) => {
    const topicToRun = topicOverride !== null ? topicOverride : seedTopic;
    const granToRun = granOverride !== null ? granOverride : granularity;
    setIntelLoading(true);
    setIntelError('');
    try {
      const res = await request('/trends/intelligence', {
        method: 'POST',
        body: JSON.stringify({
          business_id: 1,
          product_id: product?.id || null,
          seed_topic: topicToRun,
          granularity: granToRun,
          range_days: Number(range) || 30,
        }),
      });
      setIntel(res);
      if (!topicToRun && res?.seed_topic) setSeedTopic(res.seed_topic);
      setHiddenSeries({});
    } catch (err) {
      setIntelError(err?.message || 'Could not load Trend Intelligence.');
    } finally {
      setIntelLoading(false);
    }
  };

  useEffect(() => {
    setIntel(null);
    setSeedTopic('');
    runIntelligence('', granularity);
  }, [product?.id, range]);

  const intelChart = useMemo(() => {
    const rows = intel?.time_series || [];
    if (!rows.length) return { data: [], topics: [] };
    const byDate = {};
    const topicSet = new Set();
    for (const r of rows) {
      if (!r.period_start || typeof r.metric_value !== 'number') continue;
      topicSet.add(r.related_topic);
      if (!byDate[r.period_start]) byDate[r.period_start] = { date: r.period_start };
      byDate[r.period_start][r.related_topic] = r.metric_value;
    }
    const data = Object.values(byDate).sort((a, b) => String(a.date).localeCompare(String(b.date)));
    return { data, topics: Array.from(topicSet).slice(0, 6) };
  }, [intel]);

  const seriesColors = ['#635BFF', '#10B981', '#F59E0B', '#EC4899', '#0EA5E9', '#8B5CF6'];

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
                    stroke="#4A6FA5"
                    strokeWidth={2.5}
                    fill="url(#trendAreaGradient)"
                    dot={{ r: 3.5, fill: '#FFFFFF', stroke: '#4A6FA5', strokeWidth: 2 }}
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
            <Empty text="Keywords appear once live signals or stored observations are loaded." />
          )}
        </Card>
      </div>

      {/* Extended Trend Intelligence Section */}
      <div className="stack" style={{ marginTop: 22 }}>
        <Card>
          <div className="card-heading">
            <div>
              <span className="kicker">Product-Aware Trend Intelligence</span>
              <h3>Topic Discovery & Deep Analysis</h3>
            </div>
            {intel?.last_refreshed && (
              <span className="muted" style={{ fontSize: '0.82rem' }}>
                Last refreshed: {new Date(intel.last_refreshed).toLocaleString()}
              </span>
            )}
          </div>

          {intel?.context && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 12, fontSize: '0.85rem' }}>
              {intel.context.business_name && <span className="pill">Business: {intel.context.business_name}</span>}
              {intel.context.product_name && <span className="pill">Product: {intel.context.product_name}</span>}
              {intel.context.product_category && <span className="pill">Category: {intel.context.product_category}</span>}
              {(intel.context.target_market || intel.context.business_locality) && (
                <span className="pill">Market: {intel.context.target_market || intel.context.business_locality}</span>
              )}
              {intel.context.target_audience && <span className="pill">Audience: {intel.context.target_audience}</span>}
              {intel.geography_scope && <span className="pill">Geography: {intel.geography_scope}</span>}
            </div>
          )}

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
            {(intel?.suggested_topics || ['Embroidery', 'Fashion', 'Bakery', 'Skincare', 'Handmade jewellery', 'Clothing', 'Food products']).map((t) => (
              <button
                key={t}
                type="button"
                className={seedTopic.toLowerCase() === t.toLowerCase() ? 'primary' : 'quiet-button'}
                onClick={() => {
                  setSeedTopic(t);
                  runIntelligence(t, granularity);
                }}
              >
                {t}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <input
              style={{ flex: '1 1 260px' }}
              value={seedTopic}
              onChange={(e) => setSeedTopic(e.target.value)}
              placeholder="Enter custom seed topic (e.g. Embroidery, Bridal Blouses)"
            />
            <div className="segmented-tabs">
              {['weekly', 'monthly'].map((g) => (
                <button
                  key={g}
                  type="button"
                  className={granularity === g ? 'selected' : ''}
                  onClick={() => {
                    setGranularity(g);
                    runIntelligence(seedTopic, g);
                  }}
                >
                  {g === 'weekly' ? 'Weekly' : 'Monthly'}
                </button>
              ))}
            </div>
            <button type="button" className="primary" disabled={intelLoading} onClick={() => runIntelligence(seedTopic, granularity)}>
              <Search size={14} /> {intelLoading ? 'Analyzing...' : 'Analyze Topic'}
            </button>
          </div>

          {intel?.subtopics?.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <span className="muted" style={{ fontSize: '0.84rem' }}>Discovered subtopics: </span>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 6 }}>
                {intel.subtopics.map((st) => (
                  <button
                    key={st}
                    type="button"
                    className="keyword-pill"
                    onClick={() => {
                      setSeedTopic(st);
                      runIntelligence(st, granularity);
                    }}
                  >
                    {st}
                  </button>
                ))}
              </div>
            </div>
          )}

          {intelError && <p style={{ color: '#b45309', marginTop: 10 }}>{intelError}</p>}
          {intel?.provider_errors && Object.keys(intel.provider_errors).length > 0 && (
            <div style={{ marginTop: 10, fontSize: '0.85rem', color: '#92400e' }}>
              {Object.entries(intel.provider_errors).map(([prov, msg]) => (
                <div key={prov}>
                  <strong>{prov}:</strong> {msg}
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* Search Interest Over Time (Multi-Series) */}
        <Card>
          <div className="card-heading">
            <div>
              <span className="kicker">Relative Search Interest Index (0–100, not absolute search volume)</span>
              <h3>Search Interest Over Time ({granularity})</h3>
            </div>
          </div>
          {intelLoading ? (
            <div className="loading">Collecting trend intelligence...</div>
          ) : intelChart.data.length > 0 ? (
            <div className="trend-chart" style={{ height: 290 }}>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={intelChart.data} margin={{ top: 10, right: 16, left: -12, bottom: 0 }}>
                  <CartesianGrid stroke="#E2E8F0" strokeDasharray="3 3" />
                  <XAxis dataKey="date" tick={{ fill: '#64748B', fontSize: 12 }} />
                  <YAxis tick={{ fill: '#64748B', fontSize: 12 }} />
                  <Tooltip />
                  <Legend
                    onClick={(e) => {
                      if (!e?.value) return;
                      setHiddenSeries((prev) => ({ ...prev, [e.value]: !prev[e.value] }));
                    }}
                  />
                  {intelChart.topics.map((topic, idx) => (
                    <Line
                      key={topic}
                      type="monotone"
                      dataKey={topic}
                      stroke={seriesColors[idx % seriesColors.length]}
                      strokeWidth={2}
                      dot={{ r: 3 }}
                      hide={Boolean(hiddenSeries[topic])}
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <Empty text="No verified Google Trends / SearchApi time-series observations available for this topic yet. Official Google Trends API alpha is not configured." />
          )}
        </Card>

        {/* Related Trending Topics & Emerging Topics */}
        <div className="two-col">
          <Card>
            <div className="card-heading">
              <div>
                <span className="kicker">Click any topic to analyze deeper</span>
                <h3>Related Trending Topics</h3>
              </div>
            </div>
            {intel?.related_topics?.length ? (
              <div className="stack" style={{ gap: 8 }}>
                {intel.related_topics.map((item, idx) => (
                  <button
                    key={`${item.topic}-${idx}`}
                    type="button"
                    className="quiet-button"
                    style={{ justifyContent: 'space-between', width: '100%', textAlign: 'left', padding: '8px 10px', border: '1px solid #e2e8f0', borderRadius: 8 }}
                    onClick={() => {
                      setSeedTopic(item.topic);
                      runIntelligence(item.topic, granularity);
                    }}
                  >
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{item.topic}</span>
                    <span style={{ display: 'flex', gap: 6, alignItems: 'center', flexShrink: 0 }}>
                      {item.interest_index != null && <span className="pill">Idx {item.interest_index}</span>}
                      {item.change_pct != null && <span className="pill">{item.change_pct > 0 ? `+${item.change_pct}%` : `${item.change_pct}%`}</span>}
                      <span className="pill">{item.classification}</span>
                      <span className="muted" style={{ fontSize: '0.78rem' }}>{item.source}</span>
                    </span>
                  </button>
                ))}
              </div>
            ) : (
              <Empty text="No related topics retrieved yet." />
            )}
          </Card>

          <Card>
            <div className="card-heading">
              <div>
                <span className="kicker">Sustained multi-period growth only</span>
                <h3>Emerging Topics</h3>
              </div>
            </div>
            {intel?.emerging_topics?.length ? (
              <div className="stack" style={{ gap: 8 }}>
                {intel.emerging_topics.map((em, idx) => (
                  <div key={idx} style={{ padding: '10px 12px', border: '1px solid #e2e8f0', borderRadius: 8 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                      <strong>{em.topic}</strong>
                      <span className="pill">+{em.recent_growth_pct}% ({em.confidence})</span>
                    </div>
                    <p className="muted" style={{ margin: '4px 0 0', fontSize: '0.84rem' }}>
                      {em.data_points} observations · {em.note}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <Empty text="Insufficient multi-period relative index observations to classify emerging topics yet." />
            )}
          </Card>
        </div>

        {/* Popular Content & YouTube Videos */}
        <Card>
          <div className="card-heading">
            <div>
              <span className="kicker">YouTube Data API v3 (view counts are YouTube views, not Google search volume)</span>
              <h3>Popular Content & Video Titles</h3>
            </div>
          </div>
          {intel?.youtube?.most_viewed?.length || intel?.youtube?.recent_relevant?.length ? (
            <div className="two-col">
              <div>
                <strong>Most-Viewed Videos</strong>
                <div className="stack" style={{ gap: 8, marginTop: 8 }}>
                  {(intel.youtube.most_viewed || []).map((v) => (
                    <a key={v.video_id} href={v.url} target="_blank" rel="noreferrer" style={{ display: 'flex', gap: 10, padding: 8, border: '1px solid #e2e8f0', borderRadius: 8, textDecoration: 'none', color: 'inherit' }}>
                      {v.thumbnail && <img src={v.thumbnail} alt="" style={{ width: 96, height: 54, objectFit: 'cover', borderRadius: 6 }} />}
                      <div>
                        <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>{v.title}</div>
                        <div className="muted" style={{ fontSize: '0.8rem' }}>
                          {v.channel_title} · {v.view_count != null ? `${formatCompactNumber(v.view_count)} views` : 'Views n/a'} · {String(v.published_at || '').slice(0, 10)}
                        </div>
                      </div>
                    </a>
                  ))}
                </div>
              </div>
              <div>
                <strong>Recently Published & Gaining Attention</strong>
                <div className="stack" style={{ gap: 8, marginTop: 8 }}>
                  {(intel.youtube.recent_relevant || []).map((v) => (
                    <a key={v.video_id} href={v.url} target="_blank" rel="noreferrer" style={{ display: 'flex', gap: 10, padding: 8, border: '1px solid #e2e8f0', borderRadius: 8, textDecoration: 'none', color: 'inherit' }}>
                      {v.thumbnail && <img src={v.thumbnail} alt="" style={{ width: 96, height: 54, objectFit: 'cover', borderRadius: 6 }} />}
                      <div>
                        <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>{v.title}</div>
                        <div className="muted" style={{ fontSize: '0.8rem' }}>
                          {v.channel_title} · {v.view_count != null ? `${formatCompactNumber(v.view_count)} views` : 'Views n/a'} · {String(v.published_at || '').slice(0, 10)}
                        </div>
                      </div>
                    </a>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <Empty text="YouTube Data API v3 is not configured (YOUTUBE_API_KEY missing) or returned no videos for this query." />
          )}
        </Card>

        {/* AI Trend Insights & Business Action Recommendations */}
        <Card>
          <div className="card-heading">
            <div>
              <span className="kicker">AI-Generated Interpretation (grounded strictly in retrieved evidence)</span>
              <h3>Trend Insights & Business Action Recommendations</h3>
            </div>
          </div>
          {intel?.ai_insights?.summary && <p style={{ marginTop: 0 }}>{intel.ai_insights.summary}</p>}
          {intel?.ai_insights?.sections && Object.keys(intel.ai_insights.sections).length > 0 && (
            <div className="two-col" style={{ marginBottom: 14 }}>
              {Object.entries(intel.ai_insights.sections).map(([secKey, items]) => (
                <div key={secKey} style={{ padding: 12, border: '1px solid #e2e8f0', borderRadius: 8 }}>
                  <strong style={{ textTransform: 'capitalize' }}>{secKey.replace(/_/g, ' ')}</strong>
                  <ul className="clean-list" style={{ margin: '6px 0 0', paddingLeft: 16 }}>
                    {(items || []).map((entry, idx) => (
                      <li key={idx} style={{ marginBottom: 6, fontSize: '0.9rem' }}>
                        {entry.point}
                        {entry.evidence_refs?.length > 0 && (
                          <div className="muted" style={{ fontSize: '0.78rem' }}>
                            Sources: {entry.evidence_refs.join(' · ')}
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
          {intel?.ai_insights?.recommendations?.length > 0 ? (
            <div className="stack" style={{ gap: 8 }}>
              <strong>Business Action Recommendations</strong>
              {intel.ai_insights.recommendations.map((rec, idx) => (
                <div key={idx} style={{ padding: 12, border: '1px solid #e2e8f0', borderRadius: 8, background: '#f8fafc' }}>
                  <strong>{rec.title}</strong>
                  <p style={{ margin: '4px 0' }}>{rec.action}</p>
                  <p className="muted" style={{ margin: 0, fontSize: '0.84rem' }}>
                    Why for your business: {rec.why_for_this_business}
                    {rec.evidence_refs?.length ? ` · Sources: ${rec.evidence_refs.join(', ')}` : ''}
                  </p>
                </div>
              ))}
            </div>
          ) : (
            <Empty text="Run Topic Analysis with configured AI & research providers to generate evidence-cited recommendations." />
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
            headers: { 'Content-Type': 'application/json', 'X-User-Id': USER_ID, ...byokHeaders() },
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
                  {item.role === 'assistant' ? (
                    <div className="md-content">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{item.text}</ReactMarkdown>
                    </div>
                  ) : (
                    <p>{item.text}</p>
                  )}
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
            Answers use the selected product and stored Cognexa context.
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
              <span>Loading scoped records from Cognexa.</span>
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
              <span>Cognexa has no stored product-scoped competitor records to show.</span>
            </div>
          )}
        </aside>
      )}
    </div>
  );
}

function CustomerSimulator({ profile, product }) {
  const buildDefaults = () => ({
    product_name: product?.name || profile?.products || '',
    product_description: product?.description || '',
    product_category: product?.category || profile?.category || '',
    price: profile?.price_range || '',
    key_features: '',
    target_audience: product?.target_audience || profile?.audience || '',
    target_market: product?.target_geography || profile?.location || '',
  });

  const [form, setForm] = useState(buildDefaults);
  const [running, setRunning] = useState(false);
  const [progressText, setProgressText] = useState('');
  const [error, setError] = useState('');
  const [activeSim, setActiveSim] = useState(null);
  const [history, setHistory] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(true);

  useEffect(() => {
    setForm(buildDefaults());
  }, [product?.id, profile?.name]);

  const loadHistory = async () => {
    setLoadingHistory(true);
    try {
      const params = new URLSearchParams({ business_id: '1' });
      if (product?.id) params.set('product_id', String(product.id));
      const res = await request(`/simulator/history?${params.toString()}`);
      const items = res?.items || [];
      setHistory(items);
      if (items.length && !activeSim) {
        setActiveSim(items[0]);
      }
    } catch (err) {
      setError(err.message || 'Could not load simulation history.');
    } finally {
      setLoadingHistory(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, [product?.id]);

  const submitSimulation = async (e) => {
    e.preventDefault();
    setError('');
    setRunning(true);
    setProgressText('Simulating 5–8 distinct hypothetical customer perspectives via AI gateway...');
    try {
      const created = await request('/simulator/run', {
        method: 'POST',
        body: JSON.stringify({
          business_id: 1,
          product_id: product?.id || null,
          ...form,
        }),
      });
      setActiveSim(created);
      setHistory((prev) => [created, ...prev.filter((item) => item.id !== created.id)]);
    } catch (err) {
      setError(err.message || 'Simulation failed.');
    } finally {
      setRunning(false);
      setProgressText('');
    }
  };

  const renderBulletList = (items) => (
    <ul className="clean-list" style={{ margin: '6px 0 0', paddingLeft: 18 }}>
      {(items || []).map((entry, idx) => (
        <li key={idx} style={{ marginBottom: 4 }}>
          {entry}
        </li>
      ))}
    </ul>
  );

  return (
    <div className="stack">
      <div className="page-heading">
        <div>
          <h2>Idea Simulator</h2>
          <p>
            Test product positioning with hypothetical customer perspectives for{' '}
            {product?.name || profile?.name || 'your product'}.
          </p>
        </div>
      </div>

      {error && (
        <Card style={{ borderColor: '#f59e0b', background: '#fffbeb' }}>
          <strong style={{ color: '#92400e' }}>{error}</strong>
        </Card>
      )}

      <Card>
        <div className="card-heading">
          <div>
            <span className="kicker">Product Input</span>
            <h3>Describe the product to simulate</h3>
          </div>
          <Bot size={18} color="#4A6FA5" />
        </div>
        <form onSubmit={submitSimulation} className="stack">
          <div className="form-grid">
            <label className="field">
              <span>Product name</span>
              <input
                required
                value={form.product_name}
                onChange={(e) => setForm({ ...form, product_name: e.target.value })}
                placeholder="e.g. Custom Bridal Embroidery Blouse"
              />
            </label>
            <label className="field">
              <span>Product category</span>
              <input
                required
                value={form.product_category}
                onChange={(e) => setForm({ ...form, product_category: e.target.value })}
                placeholder="e.g. Boutique Tailoring"
              />
            </label>
            <label className="field">
              <span>Price</span>
              <input
                required
                value={form.price}
                onChange={(e) => setForm({ ...form, price: e.target.value })}
                placeholder="e.g. ₹2,500 - ₹4,500"
              />
            </label>
            <label className="field">
              <span>Target location or market</span>
              <input
                required
                value={form.target_market}
                onChange={(e) => setForm({ ...form, target_market: e.target.value })}
                placeholder="e.g. Hyderabad, local boutique shoppers"
              />
            </label>
          </div>
          <label className="field">
            <span>Target audience</span>
            <input
              required
              value={form.target_audience}
              onChange={(e) => setForm({ ...form, target_audience: e.target.value })}
              placeholder="e.g. Brides, festive shoppers, working women"
            />
          </label>
          <label className="field">
            <span>Product description</span>
            <textarea
              required
              rows={3}
              value={form.product_description}
              onChange={(e) => setForm({ ...form, product_description: e.target.value })}
              placeholder="Describe what the product offers, materials, turnaround time, and value..."
            />
          </label>
          <label className="field">
            <span>Key features (comma or newline separated)</span>
            <textarea
              required
              rows={2}
              value={form.key_features}
              onChange={(e) => setForm({ ...form, key_features: e.target.value })}
              placeholder="e.g. Custom handwork, 48-hour fitting, silk lining, home trial"
            />
          </label>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
            <button type="submit" className="primary" disabled={running}>
              <Bot size={15} /> {running ? 'Simulating...' : 'Run Customer Simulation'}
            </button>
            {progressText && <span className="muted">{progressText}</span>}
          </div>
        </form>
      </Card>

      {activeSim && (
        <>
          <Card style={{ borderColor: '#c7d2fe', background: '#eef2ff' }}>
            <span style={{ color: '#3730a3', fontSize: '0.92rem' }}>
              {activeSim.disclaimer ||
                'AI-generated hypothetical customer perspectives for exploratory planning only. Not real customer feedback or survey results.'}
            </span>
          </Card>

          <Card>
            <div className="card-heading">
              <div>
                <span className="kicker">
                  {activeSim.product_category} · {activeSim.price} · {activeSim.perspectives?.length || 0} hypothetical perspectives ({activeSim.llm_model || 'AI'})
                </span>
                <h3>Consolidated Analysis: {activeSim.product_name}</h3>
              </div>
            </div>
            <p style={{ marginTop: 0 }}>
              <strong>Overall assessment:</strong> {activeSim.consolidated?.overall_assessment}
            </p>
            <div className="two-col" style={{ marginTop: 12 }}>
              <div>
                <strong>Potential strengths</strong>
                {renderBulletList(activeSim.consolidated?.potential_strengths)}
              </div>
              <div>
                <strong>Potential weaknesses</strong>
                {renderBulletList(activeSim.consolidated?.potential_weaknesses)}
              </div>
              <div>
                <strong>Missing features</strong>
                {renderBulletList(activeSim.consolidated?.missing_features)}
              </div>
              <div>
                <strong>Purchase barriers</strong>
                {renderBulletList(activeSim.consolidated?.purchase_barriers)}
              </div>
              <div>
                <strong>Selling points</strong>
                {renderBulletList(activeSim.consolidated?.selling_points)}
              </div>
              <div>
                <strong>Improvement recommendations</strong>
                {renderBulletList(activeSim.consolidated?.improvement_recommendations)}
              </div>
            </div>
          </Card>

          <Card>
            <div className="card-heading">
              <div>
                <span className="kicker">Distinct buyer mentalities (not real customer interviews)</span>
                <h3>Hypothetical Customer Perspectives</h3>
              </div>
            </div>
            <div className="two-col">
              {(activeSim.perspectives || []).map((p, idx) => (
                <div
                  key={idx}
                  style={{
                    border: '1px solid var(--border, #e2e8f0)',
                    borderRadius: 12,
                    padding: 14,
                    background: 'var(--surface, #ffffff)',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                    <strong>{p.persona_name}</strong>
                    <span className="pill">Hypothetical</span>
                  </div>
                  <p className="muted" style={{ marginTop: 0, marginBottom: 10 }}>
                    {p.customer_mentality}
                  </p>
                  <div style={{ fontSize: '0.9rem' }}>
                    <strong>Positive reactions:</strong>
                    {renderBulletList(p.positive_reactions)}
                    <strong>Negative reactions:</strong>
                    {renderBulletList(p.negative_reactions)}
                    <strong>Missing expectations:</strong>
                    {renderBulletList(p.missing_expectations)}
                    <strong>Purchase objections:</strong>
                    {renderBulletList(p.purchase_objections)}
                    <strong>What would convince them:</strong>
                    {renderBulletList(p.convincing_factors)}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </>
      )}

      <Card>
        <div className="card-heading">
          <div>
            <span className="kicker">Scoped to current user, business, and selected product</span>
            <h3>Previous Simulations</h3>
          </div>
        </div>
        {loadingHistory ? (
          <p className="muted">Loading simulation history...</p>
        ) : history.length === 0 ? (
          <p className="muted">No simulations run yet for this scope.</p>
        ) : (
          <div className="stack" style={{ gap: 8 }}>
            {history.map((item) => (
              <button
                key={item.id}
                type="button"
                className="quiet-button"
                style={{
                  justifyContent: 'space-between',
                  width: '100%',
                  padding: '10px 12px',
                  border: activeSim?.id === item.id ? '1px solid var(--accent, #6d28d9)' : '1px solid var(--border, #e2e8f0)',
                  borderRadius: 10,
                }}
                onClick={() => setActiveSim(item)}
              >
                <span>
                  <strong>{item.product_name}</strong> · {item.product_category} ({item.price})
                </span>
                <span className="muted">
                  {item.perspectives?.length || 0} perspectives · {new Date(item.created_at).toLocaleString()}
                </span>
              </button>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}


function MemoryPage({ profile, analysis, product }) {
  const [activity, setActivity] = useState({ items: [], total: 0, limit: 10, offset: 0, has_more: false });
  const [opFilter, setOpFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadActivity = async (offset = 0, op = opFilter) => {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams({
        business_id: '1',
        limit: '10',
        offset: String(offset),
      });
      if (product?.id) params.set('product_id', String(product.id));
      if (op) params.set('operation', op);
      const data = await request(`/memory/activity?${params.toString()}`);
      setActivity(data);
    } catch (err) {
      setError(err.message || 'Could not load memory activity');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadActivity(0, opFilter);
  }, [product?.id, opFilter]);

  return (
    <>
      <div className="page-heading">
        <div>
          <h2>Memory</h2>
          <p>Everything Cognexa uses is visible and reviewable.</p>
        </div>
      </div>

      <div className="two-col" style={{ marginBottom: 18 }}>
        <Card>
          <div className="card-heading">
            <h3>Business profile</h3>
            <Database size={18} color="#4A6FA5" />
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
            <Lightbulb size={18} color="#4A6FA5" />
          </div>
          <p className="insight">
            {analysis?.summary || 'Run analysis to add your first performance memory.'}
          </p>
          <div className="memory-row">
            <span>Mode</span>
            <b>Hindsight Cloud</b>
          </div>
          <div className="memory-row">
            <span>Principle</span>
            <b>Retain · recall · reflect</b>
          </div>
        </Card>
      </div>

      <Card>
        <div className="card-heading">
          <div>
            <span className="kicker">Hindsight Cloud</span>
            <h3>Memory Activity</h3>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <select
              aria-label="Filter memory operation"
              value={opFilter}
              onChange={(e) => setOpFilter(e.target.value)}
            >
              <option value="">All operations</option>
              <option value="retain">Retain (saved)</option>
              <option value="recall">Recall (retrieved)</option>
              <option value="reflect">Reflect</option>
            </select>
            <button className="quiet-button" type="button" onClick={() => loadActivity(activity.offset, opFilter)}>
              Refresh
            </button>
          </div>
        </div>

        {error && <p className="error-text">{error}</p>}
        {loading ? (
          <p className="muted">Loading memory activity...</p>
        ) : activity.items?.length ? (
          <>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Activity</th>
                    <th>Operation</th>
                    <th>Duration</th>
                    <th>Retrieved</th>
                    <th>Bank</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {activity.items.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <span className={`pill ${item.status === 'success' ? '' : 'danger-pill'}`}>
                          {item.label}
                        </span>
                      </td>
                      <td>{item.operation}</td>
                      <td>{Math.round(item.duration_ms)} ms</td>
                      <td>{item.memories_retrieved_count}</td>
                      <td className="muted">{item.bank_id || '-'}</td>
                      <td className="muted">{String(item.created_at || '').slice(0, 19).replace('T', ' ')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 12 }}>
              <span className="muted">
                Showing {activity.offset + 1}–{activity.offset + activity.items.length} of {activity.total}
              </span>
              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  className="quiet-button"
                  type="button"
                  disabled={activity.offset === 0}
                  onClick={() => loadActivity(Math.max(0, activity.offset - activity.limit), opFilter)}
                >
                  Previous
                </button>
                <button
                  className="quiet-button"
                  type="button"
                  disabled={!activity.has_more}
                  onClick={() => loadActivity(activity.offset + activity.limit, opFilter)}
                >
                  Next
                </button>
              </div>
            </div>
          </>
        ) : (
          <Empty text="No Hindsight memory activity logged yet for this scope." />
        )}
      </Card>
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
          api_key: readByokKeys().ai_api_key || (data.api_key === '••••••••' ? '' : data.api_key || ''),
        })
      )
      .catch((error) => setState({ loading: false, saved: false, error: error.message }))
      .finally(() => setState((current) => ({ ...current, loading: false })));
  }, []);

  const save = async (event) => {
    event.preventDefault();
    setState({ loading: true, saved: false, error: '' });
    try {
      localStorage.setItem(KEY_STORAGE, JSON.stringify({
        ...readByokKeys(),
        ai_base_url: form.base_url,
        ai_model: form.model,
        ai_api_key: form.api_key === '••••••••' ? (readByokKeys().ai_api_key || '') : form.api_key,
      }));
      window.dispatchEvent(new Event('marketmind-byok-updated'));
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
        Use any OpenAI-compatible provider. Your key stays in this browser and is sent only with your own requests. Leave empty to use the server's default AI provider when one is configured.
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

function ApiConnectionsCard() {
  const [form, setForm] = useState({});
  const [state, setState] = useState({ saved: false, error: '' });

  useEffect(() => {
    const stored = readByokKeys();
    setForm({
      HINDSIGHT_API_URL: stored.HINDSIGHT_API_URL || '',
      HINDSIGHT_API_KEY: stored.HINDSIGHT_API_KEY || '',
    });
  }, []);

  const save = (e) => {
    e.preventDefault();
    try {
      localStorage.setItem(
        KEY_STORAGE,
        JSON.stringify({
          ...readByokKeys(),
          HINDSIGHT_API_URL: form.HINDSIGHT_API_URL || '',
          HINDSIGHT_API_KEY: form.HINDSIGHT_API_KEY || '',
        }),
      );
      window.dispatchEvent(new Event('marketmind-byok-updated'));
      setState({ saved: true, error: '' });
      setTimeout(() => setState((s) => ({ ...s, saved: false })), 3000);
    } catch (error) {
      setState({ saved: false, error: error.message });
    }
  };

  const keyConfig = [
    { key: 'HINDSIGHT_API_URL', label: 'Hindsight API URL', type: 'text', help: 'Long-term AI memory service (default https://api.hindsight.ai)' },
    { key: 'HINDSIGHT_API_KEY', label: 'Hindsight API Key', type: 'password', help: 'Your own Hindsight Cloud key — stored only in this browser and sent with your requests' },
  ];

  return (
    <Card style={{ marginBottom: 18 }}>
      <div className="card-heading">
        <div>
          <span className="kicker">Long-term memory</span>
          <h3>Hindsight Cloud (bring your own key)</h3>
        </div>
        <Key size={18} color="#4A6FA5" />
      </div>
      <p className="muted" style={{ marginTop: 0, marginBottom: 16 }}>
        Bring your own <a href="https://ui.hindsight.ai" target="_blank" rel="noopener noreferrer">Hindsight API key</a> for long-term AI memory. Your key stays in this browser and is sent only with your own requests. Search and Trends providers are managed by the server.
      </p>
      <form onSubmit={save}>
        <div className="form-grid">
          {keyConfig.map(({ key, label, type, help }) => (
            <label key={key}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                <span>{label}</span>
                {form[key] ? (
                  <span className="pill" style={{ fontSize: 11 }}>Configured</span>
                ) : (
                  <span className="pill muted" style={{ fontSize: 11 }}>Missing</span>
                )}
              </div>
              <input
                type={type}
                value={form[key] || ''}
                onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                placeholder={type === 'password' ? 'Paste your Hindsight key' : 'https://api.hindsight.ai'}
              />
              <small className="muted">{help}</small>
            </label>
          ))}
        </div>
        <div className="form-actions">
          {state.saved && <span className="save-state">Saved</span>}
          {state.error && <span className="error-text">{state.error}</span>}
          <button className="primary" type="submit">
            <Save size={16} /> Save key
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
        <Box size={18} color="#4A6FA5" />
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

function TrendProvidersCard() {
  const [providers, setProviders] = useState([]);
  useEffect(() => {
    request('/trends/providers')
      .then((res) => setProviders(res?.providers || []))
      .catch(() => setProviders([]));
  }, []);
  return (
    <Card style={{ marginBottom: 18 }}>
      <div className="card-heading">
        <div>
          <span className="kicker">External Data Sources</span>
          <h3>Trend Intelligence Providers</h3>
        </div>
        <TrendingUp size={18} color="#4A6FA5" />
      </div>
      <div className="stack" style={{ gap: 8 }}>
        {providers.map((p) => (
          <div key={p.provider} className="memory-row">
            <span>
              <strong>{p.label}</strong>
              <div className="muted" style={{ fontSize: '0.82rem' }}>{p.reason}</div>
            </span>
            <span className="pill">{p.status}</span>
          </div>
        ))}
      </div>
    </Card>
  );
}

function AIActivitySection({ product }) {
  const [perf, setPerf] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadPerf = async () => {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams({ business_id: '1', recent_limit: '10' });
      if (product?.id) params.set('product_id', String(product.id));
      setPerf(await request(`/assistant/performance?${params.toString()}`));
    } catch (err) {
      setError(err.message || 'Could not load AI activity');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPerf();
  }, [product?.id]);

  return (
    <Card style={{ marginTop: 18 }}>
      <div className="card-heading">
        <div>
          <span className="kicker">Observability</span>
          <h3>AI Activity</h3>
        </div>
        <button className="quiet-button" type="button" onClick={loadPerf}>
          Refresh
        </button>
      </div>
      {error && <p className="error-text">{error}</p>}
      {loading ? (
        <p className="muted">Loading AI activity...</p>
      ) : perf ? (
        <>
          <div className="evidence-row" style={{ marginBottom: 12 }}>
            <span className="evidence-chip">Requests: <b>{perf.total_requests}</b></span>
            <span className="evidence-chip">Avg: <b>{perf.avg_duration_ms} ms</b></span>
            <span className="evidence-chip">P95: <b>{perf.p95_duration_ms} ms</b></span>
            <span className="evidence-chip">Avg LLM calls: <b>{perf.avg_llm_calls}</b></span>
            <span className="evidence-chip">Hindsight ops: <b>{perf.hindsight_operations?.total ?? 0}</b></span>
            <span className="evidence-chip">Tavily ops: <b>{perf.tavily_operations ?? 0}</b></span>
            <span className="evidence-chip">Cache hit: <b>{perf.cache_hit_rate}%</b></span>
          </div>
          {perf.recent_requests?.length ? (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Request ID</th>
                    <th>Intent</th>
                    <th>Duration</th>
                    <th>LLM Calls</th>
                    <th>Hindsight</th>
                    <th>Tavily</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {perf.recent_requests.map((r) => (
                    <tr key={r.request_id}>
                      <td className="muted">{r.request_id}</td>
                      <td>{r.intent}</td>
                      <td>{Math.round(r.total_ms)} ms</td>
                      <td>{r.llm_call_count}</td>
                      <td>
                        {r.hindsight_recall_status === 'skipped' && r.hindsight_reflect_status === 'skipped'
                          ? 'skipped'
                          : `${r.hindsight_recall_status}/${r.hindsight_reflect_status}`}
                      </td>
                      <td>{r.tavily_status}</td>
                      <td>
                        <span className={`pill ${r.status === 'success' ? '' : 'danger-pill'}`}>
                          {r.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty text="No AI assistant requests logged yet for this scope." />
          )}
        </>
      ) : null}
    </Card>
  );
}

function SettingsPage({ profile, setProfile, reset, product, products, activeProduct, onCreateAndActivate, onActivate, onUpdate, onDelete }) {
  const [form, setForm] = useState(profile);
  const [showAdvanced, setShowAdvanced] = useState(false);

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

      {/* Section 1: Business Profile */}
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

      <ProductsManager
        products={products}
        activeProduct={activeProduct}
        onCreateAndActivate={onCreateAndActivate}
        onActivate={onActivate}
        onUpdate={onUpdate}
        onDelete={onDelete}
      />

      {/* Section 2: API Connections */}
      <div style={{ marginTop: 32, marginBottom: 16 }}>
        <h2>API Connections</h2>
        <p className="muted">Configure your AI provider and Hindsight memory key. Search & Trends keys are managed on the server.</p>
      </div>

      <AIConfig />
      <ApiConnectionsCard />

      {/* Advanced & Diagnostics (collapsed by default) */}
      <div style={{ marginTop: 32 }}>
        <button
          className="quiet-button"
          type="button"
          onClick={() => setShowAdvanced(!showAdvanced)}
          style={{ display: 'flex', alignItems: 'center', gap: 8 }}
        >
          <ChevronRight size={16} style={{ transform: showAdvanced ? 'rotate(90deg)' : 'none', transition: 'transform 0.2s' }} />
          Advanced & Diagnostics
        </button>
        {showAdvanced && (
          <>
            <TrendProvidersCard />
            <AIActivitySection product={product} />
            <Card className="danger-card">
              <h3>Demo controls</h3>
              <p>Reset the demo to return to the Sweet Corner sample business.</p>
              <button className="quiet-button" onClick={reset}>
                Reset demo
              </button>
            </Card>
          </>
        )}
      </div>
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
  const [hasHindsightKey, setHasHindsightKey] = useState(Boolean(readByokKeys().HINDSIGHT_API_KEY));

  useEffect(() => {
    const syncHindsightKey = () => setHasHindsightKey(Boolean(readByokKeys().HINDSIGHT_API_KEY));
    window.addEventListener('marketmind-byok-updated', syncHindsightKey);
    return () => window.removeEventListener('marketmind-byok-updated', syncHindsightKey);
  }, []);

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
    return <div className="loading-screen">Loading Cognexa…</div>;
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
            <span>Cognexa</span>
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
            <div className="avatar-badge" title={`${profile.name} (${profile.location})`}>
              {initials}
            </div>
          </div>
        </header>

        <div className="page">
          {!hasHindsightKey && page !== 'settings' && (
            <Card style={{ marginBottom: 18, border: '1px solid #c7d2fe' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 16 }}>
                <div>
                  <h3 style={{ margin: 0 }}>Connect Hindsight Cloud to Get Started</h3>
                  <p className="muted" style={{ marginBottom: 0 }}>Add your Hindsight API key in Settings to enable personal memory. It stays in this browser.</p>
                </div>
                <button className="primary" onClick={() => selectPage('settings')}>Open API Connections</button>
              </div>
            </Card>
          )}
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

          {page === 'assistant' && <Assistant key={activeProduct?.id || 'none'} product={activeProduct} />}
          {page === 'simulator' && (
            <CustomerSimulator key={activeProduct?.id || 'none'} profile={profile} product={activeProduct} />
          )}
          {page === 'memory' && <MemoryPage key={activeProduct?.id || 'none'} profile={profile} analysis={analysis} product={activeProduct} />}
          {page === 'settings' && (
            <SettingsPage
              profile={profile}
              setProfile={setProfile}
              reset={reset}
              product={activeProduct}
              products={products}
              activeProduct={activeProduct}
              onCreateAndActivate={createAndActivateProduct}
              onActivate={activateProduct}
              onUpdate={updateProductItem}
              onDelete={deleteProductItem}
            />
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
