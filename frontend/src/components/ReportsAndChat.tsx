import React, { useEffect, useState } from 'react';
import { FileSpreadsheet, FileText, Save, Send, Trash2, Shield } from 'lucide-react';
import { apiDelete, apiGet, apiPost } from '../api';

export function ReportsTab() {
  const [datasets, setDatasets] = useState<any[]>([]);
  const [selectedDataset, setSelectedDataset] = useState('liquidation');
  const [selectedCols, setSelectedCols] = useState<string[]>([]);
  const [preview, setPreview] = useState<any>(null);
  const [templates, setTemplates] = useState<any[]>([]);
  const [tplName, setTplName] = useState('');
  const [toast, setToast] = useState<string | null>(null);

  const loadMeta = async () => {
    const [ds, tpls] = await Promise.all([apiGet('/reports/datasets'), apiGet('/reports/templates')]);
    setDatasets(ds);
    setTemplates(tpls);
    const active = ds.find((d: any) => d.key === selectedDataset);
    if (active && selectedCols.length === 0) {
      setSelectedCols(active.columns.slice(0, 8));
    }
  };

  useEffect(() => { loadMeta().catch(() => {}); }, []);

  useEffect(() => {
    const active = datasets.find((d) => d.key === selectedDataset);
    if (active) setSelectedCols(active.columns.slice(0, 8));
  }, [selectedDataset]);

  const runPreview = async () => {
    const res = await apiPost('/reports/custom', {
      dataset: selectedDataset,
      columns: selectedCols,
      limit: 50,
    });
    setPreview(res);
  };

  const saveTemplate = async () => {
    if (!tplName.trim()) return;
    await apiPost('/reports/templates', {
      name: tplName.trim(),
      dataset: selectedDataset,
      columns: selectedCols,
    });
    setTplName('');
    setToast('Report template saved!');
    loadMeta();
  };

  const deleteTemplate = async (id: number) => {
    await apiDelete(`/reports/templates/${id}`);
    loadMeta();
  };

  const activeDs = datasets.find((d) => d.key === selectedDataset);
  const toggleCol = (c: string) => {
    setSelectedCols((prev) => (prev.includes(c) ? prev.filter((x) => x !== c) : [...prev, c]));
  };

  return (
    <div>
      {toast && <div className="alert-toast">{toast}</div>}

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Executive Exports (One-Click)</h3>
              <p className="card-sub">Full multi-sheet Excel workbook or styled PDF report with plain-language summary</p>
            </div>
          </div>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <a className="btn btn-primary" href="/api/v1/reports/export/excel" download>
              <FileSpreadsheet size={15} /> Download Full Excel (.xlsx)
            </a>
            <a className="btn" href="/api/v1/reports/export/pdf" download>
              <FileText size={15} /> Download Executive PDF
            </a>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Saved Report Templates ({templates.length})</h3>
              <p className="card-sub">Reuse custom column layouts anytime</p>
            </div>
          </div>
          {templates.length === 0 ? (
            <div style={{ fontSize: 12.5, color: '#64748b' }}>No templates saved yet. Select columns below and click Save Template.</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {templates.map((t) => (
                <div key={t.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '7px 10px', borderRadius: 8, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                  <button
                    className="btn btn-sm"
                    style={{ border: 'none', background: 'transparent', fontWeight: 600 }}
                    onClick={() => { setSelectedDataset(t.dataset); setSelectedCols(t.columns); }}
                  >
                    {t.name} <span className="badge badge-indigo" style={{ marginLeft: 6 }}>{t.dataset}</span>
                  </button>
                  <button className="btn btn-sm" onClick={() => deleteTemplate(t.id)}><Trash2 size={12} /></button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title">Custom Report Builder</h3>
            <p className="card-sub">Pick a dataset, toggle columns, preview rows, and export selected columns</p>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button className="btn btn-primary btn-sm" onClick={runPreview}>Preview Table</button>
            <a
              className="btn btn-sm"
              href={`/api/v1/reports/export/excel?dataset=${selectedDataset}&columns=${encodeURIComponent(selectedCols.join(','))}`}
              download
            >
              <FileSpreadsheet size={13} /> Export Selection
            </a>
          </div>
        </div>
        <div className="filter-bar">
          <select className="select" value={selectedDataset} onChange={(e) => setSelectedDataset(e.target.value)}>
            {datasets.map((d) => <option key={d.key} value={d.key}>{d.label} ({d.row_count} rows)</option>)}
          </select>
          <input className="input" placeholder="Template name..." value={tplName} onChange={(e) => setTplName(e.target.value)} />
          <button className="btn btn-sm" onClick={saveTemplate}><Save size={13} /> Save Template</button>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          {(activeDs?.columns || []).map((c: string) => (
            <label key={c} style={{ fontSize: 12, padding: '4px 10px', borderRadius: 999, border: '1px solid #cbd5e1', background: selectedCols.includes(c) ? '#eef2ff' : '#fff', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              <input type="checkbox" checked={selectedCols.includes(c)} onChange={() => toggleCol(c)} />
              {c}
            </label>
          ))}
        </div>
      </div>

      {preview && (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Preview ({preview.total_rows} total rows, showing top {preview.rows.length})</h3>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>{(preview.columns || []).map((c: string) => <th key={c}>{c}</th>)}</tr>
              </thead>
              <tbody>
                {(preview.rows || []).map((r: any, i: number) => (
                  <tr key={i}>{(preview.columns || []).map((c: string) => <td key={c}>{String(r[c] ?? '—')}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export function ChatTab() {
  const [mode, setMode] = useState<'staff' | 'shopper'>('staff');
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<any[]>([
    {
      role: 'bot',
      text: 'Hello! I am the SNUSHA grounded assistant. Every number comes directly from your backend analytics — I cannot change data or approve actions. Ask me anything below!',
      sources: ['Backend Policy'],
    },
  ]);
  const [logs, setLogs] = useState<any[]>([]);
  const [sending, setSending] = useState(false);

  const loadLogs = () => apiGet('/chat/logs?limit=20').then(setLogs).catch(() => {});
  useEffect(() => { loadLogs(); }, []);

  const send = async (text?: string) => {
    const q = (text ?? input).trim();
    if (!q) return;
    setSending(true);
    setInput('');
    setMessages((prev) => [...prev, { role: 'user', text: q }]);
    try {
      const res = await apiPost('/chat', { question: q, mode });
      setMessages((prev) => [...prev, { role: 'bot', text: res.answer, sources: res.sources, answered: res.answered }]);
      loadLogs();
    } catch (e: any) {
      setMessages((prev) => [...prev, { role: 'bot', text: `Error: ${e.message}` }]);
    } finally {
      setSending(false);
    }
  };

  const prompts = [
    "What were last month's sales for SNUSHA?",
    'Which products may run out in the next 10 days?',
    'Which suppliers should we stop?',
    'Show aged stock for liquidation',
    'Show supplier payment due dates',
    'How do I add a column to my report?',
  ];

  return (
    <div className="grid-2">
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">AI Analytical Assistant</h3>
            <p className="card-sub">Read-only · Numbers verified from backend Parquet &amp; DB</p>
          </div>
          <div className="tabs" style={{ marginBottom: 0 }}>
            <button className={`tab-btn ${mode === 'staff' ? 'active' : ''}`} onClick={() => setMode('staff')}>Staff Mode</button>
            <button className={`tab-btn ${mode === 'shopper' ? 'active' : ''}`} onClick={() => setMode('shopper')}>
              <Shield size={12} style={{ marginRight: 4, verticalAlign: 'middle' }} />Shopper Mode
            </button>
          </div>
        </div>

        <div className="chip-row">
          {prompts.map((p) => (
            <button key={p} className="chip" onClick={() => send(p)}>{p}</button>
          ))}
        </div>

        <div className="chat-messages">
          {messages.map((m, i) => (
            <div key={i} className={`msg ${m.role === 'user' ? 'msg-user' : 'msg-bot'}`}>
              <div>{m.text}</div>
              {m.sources && m.sources.length > 0 && (
                <div style={{ fontSize: 10.5, color: '#64748b', marginTop: 6 }}>
                  Source: {m.sources.join(' · ')}
                </div>
              )}
            </div>
          ))}
        </div>

        <div style={{ display: 'flex', gap: 8 }}>
          <input
            className="input"
            style={{ flex: 1 }}
            placeholder={mode === 'shopper' ? 'Ask about products, colours, themes...' : 'Ask about sales, stockouts, suppliers, liquidation...'}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && send()}
          />
          <button className="btn btn-primary" onClick={() => send()} disabled={sending}>
            <Send size={14} /> Send
          </button>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Chat Audit Log</h3>
            <p className="card-sub">All questions logged to review unanswered queries &amp; improve help content</p>
          </div>
        </div>
        <div className="table-wrap" style={{ maxHeight: 500, overflowY: 'auto' }}>
          <table>
            <thead>
              <tr><th>Mode</th><th>Question</th><th>Status</th></tr>
            </thead>
            <tbody>
              {logs.map((l) => (
                <tr key={l.id}>
                  <td><span className={`badge ${l.mode === 'shopper' ? 'badge-amber' : 'badge-indigo'}`}>{l.mode}</span></td>
                  <td title={l.question}>{l.question}</td>
                  <td><span className={`badge ${l.answered ? 'badge-green' : 'badge-red'}`}>{l.answered ? 'Answered' : 'Unanswered'}</span></td>
                </tr>
              ))}
              {logs.length === 0 && <tr><td colSpan={3} className="empty-state">No chat logs yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
