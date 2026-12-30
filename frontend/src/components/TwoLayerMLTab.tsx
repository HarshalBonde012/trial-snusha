import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  CheckCircle2,
  Flame,
  GitBranch,
  Layers,
  Play,
  RotateCcw,
  ShieldAlert,
  UploadCloud,
} from 'lucide-react';
import { apiGet, apiPost, fmtINR, fmtNum } from '../api';

async function uploadTwoLayer(sourceSystem: 'TALLY' | 'ERP', file: File) {
  const form = new FormData();
  form.append('source_system', sourceSystem);
  form.append('dataset_type', 'sales');
  form.append('file', file);
  const res = await fetch('/api/v1/two-layer/uploads', { method: 'POST', body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Upload failed');
  }
  return res.json();
}

export function TwoLayerMLTab() {
  const [subTab, setSubTab] = useState<
    'models' | 'uploads' | 'identity' | 'runs' | 'forecast' | 'trending'
  >('models');
  const [uploads, setUploads] = useState<any[]>([]);
  const [runs, setRuns] = useState<any[]>([]);
  const [candidatesData, setCandidatesData] = useState<any>({ run_id: null, candidates: [] });
  const [activeModel, setActiveModel] = useState<any>(null);
  const [identity, setIdentity] = useState<any>({ counts: {}, rows: [] });
  const [idFilter, setIdFilter] = useState('');
  const [sourcePanel, setSourcePanel] = useState<'TALLY' | 'ERP'>('TALLY');
  const [horizonFilter, setHorizonFilter] = useState('30d');
  const [fcGroup, setFcGroup] = useState('CategoryID');
  const [fcData, setFcData] = useState<any>({ rows: [], manifest: {} });
  const [trendLevel, setTrendLevel] = useState<'product' | 'category' | 'subcategory'>('product');
  const [trending, setTrending] = useState<any>({ rows: [] });
  const [toast, setToast] = useState<{ msg: string; error?: boolean } | null>(null);
  const [pollingRun, setPollingRun] = useState<string | null>(null);

  const loadOverview = async () => {
    const [up, rn, cd, act] = await Promise.all([
      apiGet('/two-layer/uploads').catch(() => []),
      apiGet('/two-layer/pipeline-runs').catch(() => []),
      apiGet(`/two-layer/models/candidates?source_layer=${sourcePanel}&horizon=${horizonFilter}`).catch(() => ({ run_id: null, candidates: [] })),
      apiGet('/two-layer/models/active').catch(() => ({ active: null })),
    ]);
    setUploads(up);
    setRuns(rn);
    setCandidatesData(cd);
    setActiveModel(act?.active || null);
  };

  useEffect(() => { loadOverview(); }, [sourcePanel, horizonFilter]);

  useEffect(() => {
    if (subTab === 'identity') {
      const q = idFilter ? `?mapping_status=${idFilter}` : '';
      apiGet(`/two-layer/identity-mappings${q}`).then(setIdentity).catch(() => {});
    }
    if (subTab === 'forecast') {
      apiGet(`/two-layer/forecasts?horizon=${horizonFilter}&group_by=${fcGroup}`).then(setFcData).catch(() => {});
    }
    if (subTab === 'trending') {
      apiGet(`/two-layer/trending?level=${trendLevel}`).then(setTrending).catch(() => {});
    }
  }, [subTab, idFilter, horizonFilter, fcGroup, trendLevel]);

  // Poll background job status
  useEffect(() => {
    if (!pollingRun) return;
    const t = setInterval(async () => {
      try {
        const job = await apiGet(`/two-layer/pipeline-runs/${pollingRun}`);
        setRuns((prev) => [job, ...prev.filter((r) => r.pipeline_run_id !== job.pipeline_run_id)]);
        if (job.status === 'completed' || job.status === 'failed') {
          setPollingRun(null);
          clearInterval(t);
          loadOverview();
          setToast({
            msg: job.status === 'completed'
              ? `Two-Layer run ${job.pipeline_run_id} completed!`
              : `Run failed: ${job.error_message}`,
            error: job.status === 'failed',
          });
        }
      } catch {
        clearInterval(t);
        setPollingRun(null);
      }
    }, 1500);
    return () => clearInterval(t);
  }, [pollingRun]);

  const handleUpload = async (src: 'TALLY' | 'ERP', e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setToast(null);
    try {
      const res = await uploadTwoLayer(src, file);
      setToast({
        msg: `${src} file '${res.filename}' uploaded (${res.row_count} rows, checksum ${res.sha256_checksum.slice(0, 10)}...).`,
      });
      loadOverview();
    } catch (err: any) {
      setToast({ msg: err.message, error: true });
    }
    e.target.value = '';
  };

  const handleRunPipeline = async () => {
    setToast(null);
    try {
      const res = await apiPost('/two-layer/pipeline-runs');
      setPollingRun(res.pipeline_run_id);
      setSubTab('runs');
      setToast({ msg: `Started background job ${res.pipeline_run_id}` });
    } catch (err: any) {
      setToast({ msg: err.message, error: true });
    }
  };

  const handleApproveModel = async (id: number) => {
    try {
      const res = await apiPost(`/two-layer/models/${id}/approve`, { approved_by: 'SNUSHA Admin' });
      setToast({ msg: `Active production model switched to ${res.active_model.algorithm_name} (${res.active_model.version_tag})` });
      loadOverview();
    } catch (err: any) {
      setToast({ msg: err.message, error: true });
    }
  };

  const handleRollback = async () => {
    try {
      const res = await apiPost('/two-layer/models/rollback');
      setToast({ msg: `Rolled back to ${res.active_model} (${res.version_tag})` });
      loadOverview();
    } catch (err: any) {
      setToast({ msg: err.message, error: true });
    }
  };

  const handleResolveIdentity = async (id: number, status: string) => {
    await apiPost(`/two-layer/identity-mappings/${id}/resolve`, { mapping_status: status });
    const q = idFilter ? `?mapping_status=${idFilter}` : '';
    apiGet(`/two-layer/identity-mappings${q}`).then(setIdentity).catch(() => {});
  };

  return (
    <div>
      {toast && <div className={`alert-toast ${toast.error ? 'alert-error' : ''}`}>{toast.msg}</div>}

      {/* Active Production Model Banner */}
      <div className="summary-banner" style={{ alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
          <Layers size={22} color="#4f46e5" />
          <div>
            <strong>Two-Layer ML Production Model (Tally Historical + ERP Current)</strong>
            <p style={{ margin: '2px 0 0' }}>
              {activeModel ? (
                <>
                  Active: <b>{activeModel.algorithm_name}</b> · Version <code>{activeModel.version_tag}</code> · Approved by{' '}
                  <b>{activeModel.approved_by}</b>
                </>
              ) : (
                'No active model yet — click Run Two-Layer Pipeline to evaluate all 5 candidate algorithms.'
              )}
            </p>
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          {activeModel?.can_rollback && (
            <button className="btn btn-sm" onClick={handleRollback}>
              <RotateCcw size={13} /> Rollback ({activeModel.previous_version_tag})
            </button>
          )}
          <button className="btn btn-primary btn-sm" onClick={handleRunPipeline} disabled={!!pollingRun}>
            <Play size={13} /> {pollingRun ? 'Running...' : 'Run Two-Layer Pipeline'}
          </button>
        </div>
      </div>

      <div className="tabs">
        <button className={`tab-btn ${subTab === 'models' ? 'active' : ''}`} onClick={() => setSubTab('models')}>
          5-Model Comparison
        </button>
        <button className={`tab-btn ${subTab === 'uploads' ? 'active' : ''}`} onClick={() => setSubTab('uploads')}>
          Tally &amp; ERP Uploads ({uploads.length})
        </button>
        <button className={`tab-btn ${subTab === 'identity' ? 'active' : ''}`} onClick={() => setSubTab('identity')}>
          Identity Matching
        </button>
        <button className={`tab-btn ${subTab === 'runs' ? 'active' : ''}`} onClick={() => setSubTab('runs')}>
          Pipeline Jobs ({runs.length})
        </button>
        <button className={`tab-btn ${subTab === 'forecast' ? 'active' : ''}`} onClick={() => setSubTab('forecast')}>
          Multi-Level Forecast
        </button>
        <button className={`tab-btn ${subTab === 'trending' ? 'active' : ''}`} onClick={() => setSubTab('trending')}>
          <Flame size={12} style={{ marginRight: 4, verticalAlign: 'middle' }} /> Trending
        </button>
      </div>

      {/* 1. MODEL COMPARISON */}
      {subTab === 'models' && (
        <div className="card">
          <div className="card-header" style={{ flexWrap: 'wrap' }}>
            <div>
              <h3 className="card-title">Candidate Algorithm Comparison (Chronological Backtest)</h3>
              <p className="card-sub">
                Measured holdout errors only — no fabricated accuracy. ERP 365d backtest is explicitly marked insufficient.
              </p>
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <select className="select" value={sourcePanel} onChange={(e) => setSourcePanel(e.target.value as 'TALLY' | 'ERP')}>
                <option value="TALLY">Layer 1: TALLY (Historical ~2 yrs)</option>
                <option value="ERP">Layer 2: ERP (Current ~4–5 mo)</option>
              </select>
              <select className="select" value={horizonFilter} onChange={(e) => setHorizonFilter(e.target.value)}>
                <option value="10d">10-Day Horizon</option>
                <option value="30d">30-Day Horizon</option>
                <option value="90d">90-Day Horizon</option>
                <option value="365d">365-Day Horizon</option>
              </select>
            </div>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Algorithm</th><th>Layer</th><th>Horizon</th><th>WAPE %</th><th>MAE</th><th>RMSE</th><th>Bias %</th><th>sMAPE %</th><th>Sample Size</th><th>Status</th><th>Action</th>
                </tr>
              </thead>
              <tbody>
                {(candidatesData.candidates || []).map((c: any) => (
                  <tr key={c.id}>
                    <td><strong>{c.algorithm_name}</strong></td>
                    <td><span className={`badge ${c.source_layer === 'TALLY' ? 'badge-indigo' : 'badge-amber'}`}>{c.source_layer}</span></td>
                    <td>{c.horizon}</td>
                    {c.is_insufficient_data ? (
                      <td colSpan={6} style={{ color: '#64748b', fontStyle: 'italic' }}>
                        <ShieldAlert size={13} style={{ verticalAlign: 'middle', marginRight: 5, color: '#d97706' }} />
                        Insufficient validation data ({c.validation_window})
                      </td>
                    ) : (
                      <>
                        <td><strong>{c.wape_pct}%</strong></td>
                        <td>{c.mae}</td>
                        <td>{c.rmse}</td>
                        <td>{c.bias_pct}%</td>
                        <td>{c.smape_pct}%</td>
                        <td>{c.sample_size}</td>
                      </>
                    )}
                    <td>
                      <span className={`badge ${c.status === 'production' ? 'badge-green' : c.status === 'retired' ? 'badge-slate' : 'badge-indigo'}`}>
                        {c.status}
                      </span>
                    </td>
                    <td>
                      {!c.is_insufficient_data && c.status !== 'production' && (
                        <button className="btn btn-sm btn-emerald" onClick={() => handleApproveModel(c.id)}>
                          <CheckCircle2 size={12} /> Choose This Model
                        </button>
                      )}
                      {c.status === 'production' && <span style={{ fontSize: 12, color: '#059669', fontWeight: 600 }}>Active</span>}
                    </td>
                  </tr>
                ))}
                {(candidatesData.candidates || []).length === 0 && (
                  <tr><td colSpan={11} className="empty-state">Click "Run Two-Layer Pipeline" to backtest all 5 algorithms.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 2. TALLY & ERP UPLOADS */}
      {subTab === 'uploads' && (
        <div>
          <div className="grid-2">
            <div className="card">
              <h3 className="card-title">Layer 1: Tally Historical Data (~2 years)</h3>
              <p className="card-sub" style={{ marginBottom: 12 }}>Immutable upload — learns seasonality &amp; long-term patterns</p>
              <label className="btn btn-primary" style={{ cursor: 'pointer' }}>
                <UploadCloud size={14} /> Upload Tally File (.xlsx / .csv)
                <input type="file" accept=".xlsx,.xls,.csv" onChange={(e) => handleUpload('TALLY', e)} style={{ display: 'none' }} />
              </label>
            </div>
            <div className="card">
              <h3 className="card-title">Layer 2: ERP Current Data (~4–5 months)</h3>
              <p className="card-sub" style={{ marginBottom: 12 }}>Immutable upload — current catalogue &amp; recent trend calibration</p>
              <label className="btn btn-emerald" style={{ cursor: 'pointer' }}>
                <UploadCloud size={14} /> Upload ERP File (.xlsx / .csv)
                <input type="file" accept=".xlsx,.xls,.csv" onChange={(e) => handleUpload('ERP', e)} style={{ display: 'none' }} />
              </label>
            </div>
          </div>

          <div className="card">
            <h3 className="card-title" style={{ marginBottom: 10 }}>Upload History (Versioned &amp; Checksummed)</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Upload ID</th><th>Source</th><th>Filename</th><th>Rows</th><th>Date Range</th><th>SHA-256</th><th>Status</th></tr>
                </thead>
                <tbody>
                  {uploads.map((u) => (
                    <tr key={u.upload_id}>
                      <td><code>{u.upload_id}</code></td>
                      <td><span className={`badge ${u.source_system === 'TALLY' ? 'badge-indigo' : 'badge-green'}`}>{u.source_system}</span></td>
                      <td>{u.filename}</td>
                      <td>{fmtNum(u.row_count)}</td>
                      <td>{u.date_min || '—'} → {u.date_max || '—'}</td>
                      <td><code>{u.sha256_checksum}</code></td>
                      <td><span className={`badge ${u.status === 'validated' ? 'badge-green' : 'badge-amber'}`}>{u.status}</span></td>
                    </tr>
                  ))}
                  {uploads.length === 0 && (
                    <tr><td colSpan={7} className="empty-state">No separate Tally/ERP files uploaded yet — pipeline automatically bootstraps from your existing <code>sales.xlsx</code>.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* 3. IDENTITY MATCHING */}
      {subTab === 'identity' && (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title"><GitBranch size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />ERP → Tally Product Identity Matching</h3>
              <p className="card-sub">
                Matched: <b>{identity.counts?.matched || 0}</b> · Cold-Start (new in category): <b>{identity.counts?.cold_start || 0}</b> · Needs Review: <b>{identity.counts?.needs_review || 0}</b>
              </p>
            </div>
            <select className="select" value={idFilter} onChange={(e) => setIdFilter(e.target.value)}>
              <option value="">All Statuses</option>
              <option value="matched">Matched</option>
              <option value="cold_start">Cold-Start</option>
              <option value="needs_review">Needs Review</option>
              <option value="blocked">Blocked</option>
            </select>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Product ID</th><th>Item</th><th>Category</th><th>Color / Design</th><th>Status</th><th>Confidence</th><th>Action</th></tr>
              </thead>
              <tbody>
                {(identity.rows || []).map((r: any) => (
                  <tr key={r.id}>
                    <td><code>{r.canonical_product_id}</code></td>
                    <td title={r.item_desc}><strong>{r.item_desc}</strong></td>
                    <td>{r.canonical_category}</td>
                    <td>{r.color} · {r.design}</td>
                    <td><span className={`badge ${r.mapping_status === 'matched' ? 'badge-green' : r.mapping_status === 'cold_start' ? 'badge-amber' : 'badge-red'}`}>{r.mapping_status}</span></td>
                    <td>{r.confidence}</td>
                    <td>
                      {r.mapping_status !== 'matched' && (
                        <button className="btn btn-sm" onClick={() => handleResolveIdentity(r.id, 'matched')}>Approve Match</button>
                      )}
                    </td>
                  </tr>
                ))}
                {(identity.rows || []).length === 0 && (
                  <tr><td colSpan={7} className="empty-state">No identity mappings yet. Run the Two-Layer pipeline first.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 4. BACKGROUND JOBS */}
      {subTab === 'runs' && (
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 12 }}>Background Pipeline Runs</h3>
          {runs.map((r) => (
            <div key={r.pipeline_run_id} style={{ padding: 14, borderRadius: 10, border: '1px solid #e2e8f0', marginBottom: 12, background: '#f8fafc' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <strong><code>{r.pipeline_run_id}</code></strong> — {r.stage} ({r.progress_pct}%)
                </div>
                <span className={`badge ${r.status === 'completed' ? 'badge-green' : r.status === 'failed' ? 'badge-red' : 'badge-indigo'}`}>{r.status}</span>
              </div>
              <div style={{ height: 6, borderRadius: 99, background: '#e2e8f0', margin: '8px 0', overflow: 'hidden' }}>
                <div style={{ width: `${r.progress_pct}%`, height: '100%', background: r.status === 'failed' ? '#dc2626' : '#4f46e5', transition: 'width 0.3s ease' }} />
              </div>
              <div style={{ fontSize: 11.5, color: '#475569', fontFamily: 'monospace', maxHeight: 110, overflowY: 'auto' }}>
                {(r.logs || []).map((l: string, i: number) => <div key={i}>{l}</div>)}
              </div>
            </div>
          ))}
          {runs.length === 0 && <div className="empty-state">No pipeline runs yet.</div>}
        </div>
      )}

      {/* 5. MULTI-LEVEL FORECAST */}
      {subTab === 'forecast' && (
        <div>
          <div className="card" style={{ marginBottom: 16 }}>
            <div className="filter-bar" style={{ marginBottom: 0 }}>
              <select className="select" value={horizonFilter} onChange={(e) => setHorizonFilter(e.target.value)}>
                <option value="10d">10 Days</option>
                <option value="30d">30 Days</option>
                <option value="90d">90 Days (Quarter)</option>
                <option value="365d">365 Days (1 Year)</option>
              </select>
              <select className="select" value={fcGroup} onChange={(e) => setFcGroup(e.target.value)}>
                <option value="CategoryID">By Category</option>
                <option value="SubcategoryID">By Subcategory</option>
                <option value="Color">By Colour</option>
                <option value="Size">By Size</option>
                <option value="Design">By Design/Theme</option>
                <option value="BranchID">By Branch</option>
                <option value="ItemDesc">By Product</option>
              </select>
              <span className="badge badge-indigo">
                Total: {fmtNum(fcData.total_qty)} units · {fmtINR(fcData.total_value)}
              </span>
            </div>
          </div>

          <div className="card" style={{ marginBottom: 16 }}>
            <h3 className="card-title" style={{ marginBottom: 10 }}>Forecast with Uncertainty Bounds ({horizonFilter})</h3>
            <div style={{ width: '100%', height: 290 }}>
              <ResponsiveContainer>
                <BarChart data={(fcData.rows || []).slice(0, 10)}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey={fcGroup} fontSize={10.5} />
                  <YAxis fontSize={11} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="lower_qty" name="Lower Bound (Units)" fill="#cbd5e1" />
                  <Bar dataKey="forecast_qty" name="Forecast (Units)" fill="#4f46e5" />
                  <Bar dataKey="upper_qty" name="Upper Bound (Units)" fill="#a5b4fc" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>{fcGroup}</th><th>Forecast Units</th><th>Lower</th><th>Upper</th><th>Forecast Value</th><th>Confidence</th></tr>
                </thead>
                <tbody>
                  {(fcData.rows || []).map((r: any, i: number) => (
                    <tr key={i}>
                      <td><strong>{r[fcGroup]}</strong></td>
                      <td><strong>{fmtNum(r.forecast_qty)}</strong></td>
                      <td>{fmtNum(r.lower_qty)}</td>
                      <td>{fmtNum(r.upper_qty)}</td>
                      <td>{fmtINR(r.forecast_value)}</td>
                      <td><span className={`badge ${r.confidence === 'High' ? 'badge-green' : r.confidence === 'Medium' ? 'badge-amber' : 'badge-red'}`}>{r.confidence}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* 6. TRENDING PRODUCTS */}
      {subTab === 'trending' && (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Transparent Trending Rankings</h3>
              <p className="card-sub">Score = 55% normalized forecast demand + 45% recent momentum vs prior 90d baseline</p>
            </div>
            <div className="tabs" style={{ marginBottom: 0 }}>
              <button className={`tab-btn ${trendLevel === 'product' ? 'active' : ''}`} onClick={() => setTrendLevel('product')}>Products</button>
              <button className={`tab-btn ${trendLevel === 'category' ? 'active' : ''}`} onClick={() => setTrendLevel('category')}>Categories</button>
              <button className={`tab-btn ${trendLevel === 'subcategory' ? 'active' : ''}`} onClick={() => setTrendLevel('subcategory')}>Subcategories</button>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th><th>Trend Score</th><th>30d Forecast</th><th>Momentum</th><th>Confidence</th><th>Why Trending</th>
                </tr>
              </thead>
              <tbody>
                {(trending.rows || []).map((r: any, i: number) => (
                  <tr key={i}>
                    <td><strong>{trendLevel === 'product' ? r.ItemDesc : trendLevel === 'subcategory' ? `${r.CategoryID} / ${r.SubcategoryID}` : r.CategoryID}</strong></td>
                    <td><span className="badge badge-indigo">{r.trend_score}</span></td>
                    <td>{fmtNum(r.forecast_qty)} units ({fmtINR(r.forecast_value)})</td>
                    <td style={{ color: r.momentum_pct >= 0 ? '#059669' : '#dc2626', fontWeight: 600 }}>{r.momentum_pct > 0 ? '+' : ''}{r.momentum_pct}%</td>
                    <td><span className={`badge ${r.confidence === 'High' ? 'badge-green' : r.confidence === 'Medium' ? 'badge-amber' : 'badge-red'}`}>{r.confidence}</span></td>
                    <td style={{ whiteSpace: 'normal', maxWidth: 320, fontSize: 12 }}>{r.why_trending}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
