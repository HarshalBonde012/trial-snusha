import React, { useEffect, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CheckCircle2, ShieldAlert } from 'lucide-react';
import { apiGet, apiPost, fmtINR, fmtNum } from '../api';

export function ForecastTab() {
  const [horizon, setHorizon] = useState('30d');
  const [groupBy, setGroupBy] = useState('category');
  const [storeFilter, setStoreFilter] = useState('');
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    const q = new URLSearchParams({ horizon, group_by: groupBy });
    if (storeFilter) q.set('store', storeFilter);
    apiGet(`/forecast?${q.toString()}`).then(setData).catch(() => {});
  }, [horizon, groupBy, storeFilter]);

  const metrics = data?.metrics || {};

  return (
    <div>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="filter-bar" style={{ marginBottom: 0 }}>
          <div className="tabs" style={{ marginBottom: 0 }}>
            {[
              { k: '10d', label: '10 Days (Daily)' },
              { k: '30d', label: '30 Days (Orders)' },
              { k: '90d', label: '90 Days (Quarter)' },
              { k: '1y', label: '1 Year (Monthly)' },
            ].map((h) => (
              <button key={h.k} className={`tab-btn ${horizon === h.k ? 'active' : ''}`} onClick={() => setHorizon(h.k)}>
                {h.label}
              </button>
            ))}
          </div>
          <select className="select" value={groupBy} onChange={(e) => setGroupBy(e.target.value)}>
            <option value="category">Group by Category</option>
            <option value="sub_category">Group by Sub-category</option>
            <option value="color">Group by Colour</option>
            <option value="theme">Group by Theme</option>
            <option value="store">Group by Store</option>
            <option value="supplier">Group by Supplier</option>
            <option value="product">Group by Product</option>
          </select>
          <select className="select" value={storeFilter} onChange={(e) => setStoreFilter(e.target.value)}>
            <option value="">All Stores</option>
            <option value="SNUSHA">SNUSHA</option>
            <option value="SNUSHA DESIGNER">SNUSHA DESIGNER</option>
          </select>
        </div>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Projected Units ({horizon})</div>
          <div className="kpi-value">{fmtNum(data?.total_units)}</div>
          <div className="kpi-note">{data?.horizon_meta?.use || 'Demand planning'}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Projected Revenue ({horizon})</div>
          <div className="kpi-value">{fmtINR(data?.total_revenue)}</div>
          <div className="kpi-note">Bottom-up product × store sum</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Model Engine</div>
          <div className="kpi-value" style={{ fontSize: 16 }}>{metrics.model_type || '—'}</div>
          <div className="kpi-note">Anchor: {metrics.forecast_anchor_date || '—'}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Validation Error (MAE)</div>
          <div className="kpi-value">{metrics.metrics_lightgbm?.mae ?? '—'}</div>
          <div className="kpi-note">Baseline MAE: {metrics.metrics_baseline?.mae ?? '—'}</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Demand Forecast Timeline ({data?.horizon_meta?.label})</h3>
              <p className="card-sub">Projected revenue across selected horizon</p>
            </div>
          </div>
          <div style={{ width: '100%', height: 280 }}>
            <ResponsiveContainer>
              <AreaChart data={data?.series || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="period" fontSize={10.5} />
                <YAxis fontSize={11} tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} />
                <Tooltip formatter={(v: any) => fmtINR(v)} />
                <Area type="monotone" dataKey="forecast_revenue" name="Forecast Revenue" stroke="#4f46e5" fill="#eef2ff" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Forecast Breakdown by {groupBy.replace('_', ' ')}</h3>
              <p className="card-sub">Top contributors — totals agree with product × store forecast</p>
            </div>
          </div>
          <div style={{ width: '100%', height: 280 }}>
            <ResponsiveContainer>
              <BarChart data={(data?.breakdown || []).slice(0, 8)} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" fontSize={10.5} tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} />
                <YAxis type="category" dataKey={groupBy} width={110} fontSize={10.5} />
                <Tooltip formatter={(v: any) => fmtINR(v)} />
                <Bar dataKey="forecast_revenue" name="Revenue" fill="#059669" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>{groupBy.replace('_', ' ').toUpperCase()}</th>
                <th>Forecast Units</th>
                <th>Forecast Revenue</th>
              </tr>
            </thead>
            <tbody>
              {(data?.breakdown || []).map((r: any, i: number) => (
                <tr key={i}>
                  <td><strong>{r[groupBy]}</strong></td>
                  <td>{fmtNum(r.forecast_units)}</td>
                  <td>{fmtINR(r.forecast_revenue)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function ActionsTab() {
  const [subTab, setSubTab] = useState<'liquidation' | 'orders' | 'transfers'>('liquidation');
  const [liq, setLiq] = useState<any>({ rows: [], tiers: [] });
  const [orders, setOrders] = useState<any>({ rows: [] });
  const [transfers, setTransfers] = useState<any>({ rows: [] });
  const [onlyApproval, setOnlyApproval] = useState(false);

  const loadAll = () => {
    apiGet(`/actions/liquidation?only_approval_required=${onlyApproval}`).then(setLiq).catch(() => {});
    apiGet('/actions/orders').then(setOrders).catch(() => {});
    apiGet('/actions/transfers').then(setTransfers).catch(() => {});
  };

  useEffect(() => { loadAll(); }, [onlyApproval]);

  const approveLiq = async (row: any, status: string) => {
    await apiPost('/actions/liquidation/approve', {
      store: row.store,
      product: row.product,
      proposed_margin_pct: row.target_margin_pct,
      proposed_price: row.suggested_liquidation_price,
      status,
      approved_by: 'SNUSHA Admin',
    });
    loadAll();
  };

  return (
    <div>
      <div className="tabs">
        <button className={`tab-btn ${subTab === 'liquidation' ? 'active' : ''}`} onClick={() => setSubTab('liquidation')}>
          Liquidation Schedule ({liq.total_rows || 0})
        </button>
        <button className={`tab-btn ${subTab === 'orders' ? 'active' : ''}`} onClick={() => setSubTab('orders')}>
          Supplier Orders ({orders.total_rows || 0})
        </button>
        <button className={`tab-btn ${subTab === 'transfers' ? 'active' : ''}`} onClick={() => setSubTab('transfers')}>
          Stock Transfers ({transfers.total_rows || 0})
        </button>
      </div>

      {subTab === 'liquidation' && (
        <div>
          <div className="card" style={{ marginBottom: 16 }}>
            <div className="card-header">
              <div>
                <h3 className="card-title">Inventory Liquidation &amp; Margin Reduction Schedule</h3>
                <p className="card-sub">Every product starts at 80% baseline margin and steps down automatically by stock age</p>
              </div>
              <label style={{ fontSize: 12.5, display: 'flex', alignItems: 'center', gap: 6 }}>
                <input type="checkbox" checked={onlyApproval} onChange={(e) => setOnlyApproval(e.target.checked)} />
                Show approval-required (&gt;12m) only
              </label>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: 10 }}>
              {(liq.tiers || []).map((t: any) => (
                <div key={t.age_bucket} style={{ padding: 12, borderRadius: 10, border: '1px solid #e2e8f0', background: t.requires_approval ? '#fef2f2' : '#f8fafc' }}>
                  <div style={{ fontSize: 11.5, fontWeight: 700, color: t.requires_approval ? '#dc2626' : '#334155' }}>{t.age_bucket}</div>
                  <div style={{ fontSize: 20, fontWeight: 800, marginTop: 4 }}>{t.target_margin_pct === 0 ? '≤0%' : `${t.target_margin_pct}%`}</div>
                  <div style={{ fontSize: 11, color: '#64748b', marginTop: 3 }}>{t.action}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="card">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Store</th><th>Product</th><th>Units</th><th>Stock Value</th><th>Age</th><th>Tier</th><th>Target Margin</th><th>Suggested Price</th><th>Approval</th><th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {(liq.rows || []).map((r: any, i: number) => (
                    <tr key={i}>
                      <td><span className="badge badge-slate">{r.store}</span></td>
                      <td title={r.product}><strong>{r.product}</strong></td>
                      <td>{fmtNum(r.stock_on_hand)}</td>
                      <td>{fmtINR(r.stock_value)}</td>
                      <td>{r.stock_age_months}m</td>
                      <td>{r.age_bucket}</td>
                      <td>
                        <span className={`badge ${r.target_margin_pct <= 0 ? 'badge-red' : r.target_margin_pct <= 30 ? 'badge-amber' : 'badge-green'}`}>
                          {r.target_margin_pct <= 0 ? '≤0%' : `${r.target_margin_pct}%`}
                        </span>
                      </td>
                      <td><strong>{fmtINR(r.suggested_liquidation_price)}</strong></td>
                      <td>
                        {r.requires_approval ? (
                          <span className={`badge ${r.approval_status === 'Approved' ? 'badge-green' : r.approval_status === 'Rejected' ? 'badge-red' : 'badge-amber'}`}>
                            {r.approval_status === 'Pending Approval' && <ShieldAlert size={11} style={{ marginRight: 3 }} />}
                            {r.approval_status}
                          </span>
                        ) : (
                          <span className="badge badge-slate">Auto</span>
                        )}
                      </td>
                      <td>
                        {r.requires_approval && r.approval_status !== 'Approved' && (
                          <button className="btn btn-sm btn-emerald" onClick={() => approveLiq(r, 'Approved')}>
                            <CheckCircle2 size={12} /> Approve
                          </button>
                        )}
                        {r.requires_approval && r.approval_status === 'Approved' && (
                          <span style={{ fontSize: 11.5, color: '#059669' }}>by {r.approved_by}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {subTab === 'orders' && (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Recommended Supplier Orders</h3>
              <p className="card-sub">Formula: forecast demand (lead time + review) + safety stock − stock on hand − already ordered</p>
            </div>
            <span className="badge badge-indigo">Est. Total: {fmtINR(orders.total_estimated_cost)}</span>
          </div>
          {(orders.rows || []).length === 0 ? (
            <div className="empty-state">Current estimated stock covers projected lead-time demand.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Store</th><th>Product</th><th>Supplier</th><th>City</th><th>Score</th><th>On Hand</th><th>Forecast</th><th>Order Qty</th><th>Est. Cost</th><th>Priority</th>
                  </tr>
                </thead>
                <tbody>
                  {(orders.rows || []).map((r: any, i: number) => (
                    <tr key={i}>
                      <td>{r.store}</td>
                      <td title={r.product}><strong>{r.product}</strong></td>
                      <td title={r.supplier}>{r.supplier}</td>
                      <td>{r.supplier_city}</td>
                      <td>{r.supplier_score}</td>
                      <td>{r.stock_on_hand}</td>
                      <td>{r.forecast_demand}</td>
                      <td><strong>{r.recommended_order_qty}</strong></td>
                      <td>{fmtINR(r.estimated_order_cost)}</td>
                      <td><span className={`badge ${r.priority === 'Urgent' ? 'badge-red' : 'badge-indigo'}`}>{r.priority}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {subTab === 'transfers' && (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Recommended Inter-Store Stock Transfers</h3>
              <p className="card-sub">Triggered when one store has surplus, another is short, and expected margin exceeds transfer cost</p>
            </div>
          </div>
          {(transfers.rows || []).length === 0 ? (
            <div className="empty-state">No profitable inter-store transfers triggered right now between SNUSHA and SNUSHA DESIGNER.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Product</th><th>From</th><th>To</th><th>Qty</th><th>Unit Margin</th><th>Transfer Cost</th><th>Expected Net Gain</th><th>Priority</th>
                  </tr>
                </thead>
                <tbody>
                  {(transfers.rows || []).map((r: any, i: number) => (
                    <tr key={i}>
                      <td><strong>{r.product}</strong></td>
                      <td>{r.from_store}</td>
                      <td>{r.to_store}</td>
                      <td><strong>{r.recommended_qty}</strong></td>
                      <td>{fmtINR(r.unit_margin)}</td>
                      <td>{fmtINR(r.transfer_cost_per_unit)}</td>
                      <td style={{ color: '#059669', fontWeight: 700 }}>{fmtINR(r.expected_net_gain)}</td>
                      <td><span className={`badge ${r.priority === 'Urgent' ? 'badge-red' : 'badge-indigo'}`}>{r.priority}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
