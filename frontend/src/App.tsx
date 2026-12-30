import React, { useEffect, useState } from 'react';
import {
  LayoutDashboard,
  UploadCloud,
  ReceiptText,
  CreditCard,
  Building2,
  ShoppingBag,
  Boxes,
  TrendingUp,
  Zap,
  FileBarChart2,
  MessageSquareText,
  FileSpreadsheet,
  FileText,
  Layers,
} from 'lucide-react';
import { apiGet } from './api';
import { OverviewTab } from './components/OverviewTab';
import { PipelineTab, SalesTab, InwardPaymentsTab, StockTab } from './components/DataTabs';
import { SuppliersTab, ProductsTab } from './components/SuppliersAndProducts';
import { ForecastTab, ActionsTab } from './components/ForecastAndActions';
import { ReportsTab, ChatTab } from './components/ReportsAndChat';
import { TwoLayerMLTab } from './components/TwoLayerMLTab';

const PAGE_DESCRIPTIONS: Record<string, string> = {
  overview: 'A complete view of sales, inventory value, forecast performance and business priorities.',
  pipeline: 'Bring source files into SNUSHA, review field mappings and refresh the analytics pipeline.',
  sales: 'Explore transaction-level sales, store performance, product movement and realised margins.',
  inward: 'Review goods received, supplier inward records and payment-related information.',
  stock: 'Understand available inventory, stock valuation, ageing and store-level distribution.',
  products: 'Browse the product catalogue and inspect product-level commercial information.',
  suppliers: 'Compare supplier performance, purchase activity and relationship health.',
  forecast: 'Review expected demand and revenue using the existing forecasting pipeline.',
  'two-layer': 'Inspect the two-layer machine-learning workflow, model outputs and supporting metrics.',
  actions: 'Review recommended business actions for stock, suppliers and inventory liquidation.',
  reports: 'Prepare and export business reports for operations, buying and finance teams.',
  chat: 'Ask questions about the available SNUSHA business data and analytics.',
};

const NAV = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard, section: 'Core' },
  { id: 'pipeline', label: 'Upload & Pipeline', icon: UploadCloud, section: 'Core' },
  { id: 'sales', label: 'Sales', icon: ReceiptText, section: 'Data' },
  { id: 'inward', label: 'Inward & Payments', icon: CreditCard, section: 'Data' },
  { id: 'stock', label: 'Stock & Valuation', icon: Boxes, section: 'Data' },
  { id: 'products', label: 'Product Catalogue', icon: ShoppingBag, section: 'Data' },
  { id: 'suppliers', label: 'Suppliers', icon: Building2, section: 'Data' },
  { id: 'forecast', label: 'Forecast', icon: TrendingUp, section: 'Intelligence' },
  { id: 'two-layer', label: 'Two-Layer ML Lab', icon: Layers, section: 'Intelligence' },
  { id: 'actions', label: 'Actions Center', icon: Zap, section: 'Intelligence' },
  { id: 'reports', label: 'Report Builder', icon: FileBarChart2, section: 'Output' },
  { id: 'chat', label: 'AI Assistant', icon: MessageSquareText, section: 'Output' },
];

export default function App() {
  const [tab, setTab] = useState('overview');
  const [dashboard, setDashboard] = useState<any>(null);
  const [health, setHealth] = useState<any>(null);

  const loadDashboard = () => {
    apiGet('/dashboard').then(setDashboard).catch(() => {});
    apiGet('/health').then(setHealth).catch(() => {});
  };

  useEffect(() => { loadDashboard(); }, []);

  const current = NAV.find((n) => n.id === tab) || NAV[0];
  let lastSection = '';

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-badge">S</div>
          <div>
            <h1>SNUSHA</h1>
            <span>Retail Intelligence</span>
          </div>
        </div>

        {NAV.map((item) => {
          const Icon = item.icon;
          const showSection = item.section !== lastSection;
          lastSection = item.section;
          return (
            <React.Fragment key={item.id}>
              {showSection && <div className="nav-section">{item.section}</div>}
              <button className={`nav-item ${tab === item.id ? 'active' : ''}`} onClick={() => setTab(item.id)}>
                <Icon size={16} />
                {item.label}
              </button>
            </React.Fragment>
          );
        })}

        <div className="sidebar-footer">
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ width: 8, height: 8, borderRadius: '50%', background: health?.pipeline_ready ? '#68d6b0' : '#f2c879', display: 'inline-block' }} />
            <span>{health?.pipeline_ready ? 'Pipeline D0–D4 Ready' : 'API Connected'}</span>
          </div>
          <div style={{ marginTop: 4, fontSize: 11, color: '#7180a5' }}>v{health?.version || '1.0.0'} · 2 Stores Active</div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-title">
            <h2>{current.label}</h2>
            <p>{PAGE_DESCRIPTIONS[tab]}</p>
          </div>
          <div className="topbar-actions">
            <span className={`badge ${health?.pipeline_ready ? 'badge-green' : 'badge-amber'}`} title="Backend health status">
              <span style={{ width: 6, height: 6, borderRadius: '50%', background: 'currentColor', display: 'inline-block', marginRight: 5 }} />
              {health?.pipeline_ready ? 'Analytics ready' : 'Checking data'}
            </span>
            <a className="btn btn-sm" href="/api/v1/reports/export/excel" download>
              <FileSpreadsheet size={14} /> Excel
            </a>
            <a className="btn btn-sm" href="/api/v1/reports/export/pdf" download>
              <FileText size={14} /> PDF
            </a>
            <button className="btn btn-primary btn-sm" onClick={() => setTab('chat')}>
              <MessageSquareText size={14} /> Ask AI
            </button>
          </div>
        </header>

        <main className="content">
          {tab === 'overview' && <OverviewTab data={dashboard} onNavigate={setTab} />}
          {tab === 'pipeline' && <PipelineTab onPipelineComplete={loadDashboard} />}
          {tab === 'sales' && <SalesTab />}
          {tab === 'inward' && <InwardPaymentsTab />}
          {tab === 'stock' && <StockTab />}
          {tab === 'products' && <ProductsTab />}
          {tab === 'suppliers' && <SuppliersTab />}
          {tab === 'forecast' && <ForecastTab />}
          {tab === 'two-layer' && <TwoLayerMLTab />}
          {tab === 'actions' && <ActionsTab />}
          {tab === 'reports' && <ReportsTab />}
          {tab === 'chat' && <ChatTab />}
        </main>
      </div>
    </div>
  );
}
