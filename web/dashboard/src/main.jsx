import React, { useState, useEffect, useCallback } from 'react';
import { createRoot } from 'react-dom/client';
import {
  LayoutDashboard, BarChart3, Search, Filter, Clock, Link, Mail,
  Phone, Globe, ShieldAlert, Database, Network, Activity, Settings,
  CheckCircle, XCircle, AlertTriangle, RefreshCw, Plus, Edit2, Trash2,
  ArrowRight, ChevronRight, Play, Pause, StopCircle, Minus,
} from 'lucide-react';

const API = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

// ===================== API Helper =====================
async function api(path, opts = {}) {
  const res = await fetch(`${API}${path}`, {
    headers: { 'Content-Type': 'application/json', ...opts.headers },
    ...opts,
  });
  if (!res.ok) throw new Error(`API ${path} ${res.status}`);
  return res.json();
}

// ===================== Components =====================
function Badge({ children, variant = 'default' }) {
  const styles = {
    new: 'bg-blue-900/30 text-blue-300 border border-blue-500/30',
    under_review: 'bg-amber-900/30 text-amber-300 border border-amber-500/30',
    contacted: 'bg-emerald-900/30 text-emerald-300 border border-emerald-500/30',
    excluded: 'bg-rose-900/30 text-rose-300 border border-rose-500/30',
    healthy: 'bg-emerald-900/30 text-emerald-300 border border-emerald-500/30',
    degraded: 'bg-amber-900/30 text-amber-300 border border-amber-500/30',
    down: 'bg-rose-900/30 text-rose-300 border border-rose-500/30',
    default: 'bg-slate-800 text-slate-300 border border-slate-600',
  };
  return (
    <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold ${styles[variant]}`}>
      {children}
    </span>
  );
}

function StatCard({ title, value, icon: Icon, trend }) {
  return (
    <div className="bg-slate-800 border border-slate-600 rounded-xl p-5">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-slate-400 text-sm font-medium">{title}</p>
          <p className="text-2xl font-bold text-white mt-1">{value}</p>
        </div>
        <Icon className="w-8 h-8 text-ilde-500" />
      </div>
      {trend && (
        <p className="text-xs text-slate-500 mt-3 flex items-center gap-1">
          {trend}
        </p>
      )}
    </div>
  );
}

function Loading() {
  return (
    <div className="flex flex-col items-center justify-center py-20">
      <div className="w-12 h-12 border-4 border-slate-600 border-t-ilde-500 rounded-full animate-spin"></div>
      <p className="text-slate-400 mt-4">جاري التحميل…</p>
    </div>
  );
}

// ===================== Pages =====================
function LeadsPage() {
  const [leads, setLeads] = useState([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);

  const loadLeads = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api(`/leads?limit=200`);
      setLeads(data);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadLeads(); }, [loadLeads]);

  const filtered = leads.filter(l => {
    const matchStatus = !statusFilter || l.status === statusFilter;
    const q = search.toLowerCase();
    const matchQ = !q ||
      (l.business_name && l.business_name.toLowerCase().includes(q)) ||
      (l.owner_name && l.owner_name.toLowerCase().includes(q)) ||
      (l.country && l.country.toLowerCase().includes(q)) ||
      (l.service_name && l.service_name.toLowerCase().includes(q));
    return matchStatus && matchQ;
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white mb-2">لوحة الفرص المؤهلة</h1>
        <p className="text-slate-400">أحدث الفرص التجارية المؤهلة مرتبة بالحداثة</p>
      </div>
      <div className="flex gap-2 flex-wrap mb-4">
        <input
          type="text"
          placeholder="بحث باسم النشاط أو المدينة أو الخدمة…"
          className="px-3 py-2 rounded-lg bg-slate-800 border border-slate-600 text-white focus:border-ilde-500 focus:outline-none"
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select
          value={statusFilter}
          onChange={e => setStatusFilter(e.target.value)}
          className="px-3 py-2 rounded-lg bg-slate-800 border border-slate-600 text-white focus:border-ilde-500 focus:outline-none"
        >
          <option value="">كل الحالات</option>
          <option value="new">جديدة</option>
          <option value="under_review">قيد المراجعة</option>
          <option value="contacted">تم التواصل</option>
          <option value="excluded">مستبعدة</option>
        </select>
        <button
          onClick={loadLeads}
          className="px-4 py-2 rounded-lg bg-ilde-500 text-slate-900 font-bold hover:bg-ilde-400 transition"
        >
          <RefreshCw className="w-4 h-4 mr-1" /> تحديث
        </button>
      </div>
      {loading ? <Loading /> : (
        <div className="overflow-x-auto">
          <table className="w-full text-right border-collapse border border-slate-600 rounded-lg">
            <thead>
              <tr className="bg-slate-800 text-slate-400 text-sm uppercase">
                <th className="p-3 border-b border-slate-600">الحالة</th>
                <th className="p-3 border-b border-slate-600">الثقة</th>
                <th className="p-3 border-b border-slate-600">صاحب المشروع</th>
                <th className="p-3 border-b border-slate-600">النشاط والنوع</th>
                <th className="p-3 border-b border-slate-600">الدولة / اللغة</th>
                <th className="p-3 border-b border-slate-600">الخدمة المطابقة</th>
                <th className="p-3 border-b border-slate-600">الدليل (اقتباس)</th>
                <th className="p-3 border-b border-slate-600">رابط المصدر</th>
                <th className="p-3 border-b border-slate-600">تاريخ الاكتشاف</th>
                <th className="p-3 border-b border-slate-600">وسائل التواصل</th>
                <th className="p-3 border-b border-slate-600">إجراء</th>
              </tr>
            </thead>
            <tbody>
              {filtered.length === 0 ? (
                <tr><td colSpan="11" className="p-6 text-center text-slate-500">لا توجد فرص مؤهلة حالياً.</td></tr>
              ) : (
                filtered.map(l => (
                  <tr key={l.lead_id} className="border-b border-slate-700 hover:bg-slate-700/30">
                    <td className="p-3"><Badge variant={l.status}>{l.status === 'new' ? 'جديدة' : l.status === 'under_review' ? 'قيد المراجعة' : l.status === 'contacted' ? 'تم التواصل' : 'مستبعدة'}</Badge></td>
                    <td className="p-3">
                      <span className={`font-bold ${l.confidence === 'high' ? 'text-emerald-400' : l.confidence === 'medium' ? 'text-amber-400' : 'text-rose-400'}`}>{l.confidence}</span>
                      <br />
                      <span className="text-xs text-slate-500">جودة {(l.quality_score || 0) * 100}%</span>
                    </td>
                    <td className="p-3 font-medium text-white">{l.owner_name || 'غير محدد'}</td>
                    <td className="p-3">
                      <div className="font-medium">{l.business_name}</div>
                      <div className="text-xs text-slate-500">{l.business_type || ''}</div>
                    </td>
                    <td className="p-3 text-sm">{l.country || '—'} / {l.language || '—'}</td>
                    <td className="p-3 text-sm">{l.service_name || l.service_key}</td>
                    <td className="p-3 text-sm text-slate-300 italic max-w-xs truncate">“{l.evidence_quote || '—'}”</td>
                    <td className="p-3 text-sm">
                      <a href={l.source_url} target="_blank" rel="noopener" className="text-ilde-400 hover:underline truncate max-w-xs block">{l.source_url}</a>
                    </td>
                    <td className="p-3 text-sm text-slate-400">{l.discovered_at ? l.discovered_at.slice(0, 16) : '—'}</td>
                    <td className="p-3 text-sm text-slate-300">
                      {(l.contact_channels || []).map((c, i) => <div key={i}>{c.type}: {c.value}</div>).join(' ') || '—'}
                    </td>
                    <td className="p-3">
                      <select
                        value={l.status}
                        onChange={e => updateLeadStatus(l.lead_id, e.target.value)}
                        className="px-2 py-1 rounded bg-slate-800 border border-slate-600 text-white text-xs"
                      >
                        <option value="new">جديدة</option>
                        <option value="under_review">قيد المراجعة</option>
                        <option value="contacted">تم التواصل</option>
                        <option value="excluded">مستبعدة</option>
                      </select>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );

  async function updateLeadStatus(id, status) {
    try {
      await api(`/leads/${id}/status`, { method: 'PATCH', body: JSON.stringify({ status }) });
      loadLeads();
    } catch (e) { console.error(e); }
  }
}

function AssetsPage() {
  const [assets, setAssets] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api('/origins').catch(() => []),
      api('/instances').catch(() => []),
      api('/branches').catch(() => []),
      api('/endpoints').catch(() => []),
    ]).then(([origins, instances, branches, endpoints]) => {
      setAssets({ origins, instances, branches, endpoints });
      setLoading(false);
    });
  }, []);

  if (loading) return <Loading />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white mb-2">خريطة الأصول والمصادر</h1>
        <p className="text-slate-400">نموذج هرمي: Origin ← Instance ← Branch ← Endpoint</p>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <StatCard title="أصول نشطة" value={assets.origins.filter(o => o.active).length} icon={Globe} />
        <StatCard title="حالات" value={assets.instances.length} icon={Network} />
        <StatCard title="فروع" value={assets.branches.length} icon={BranchIcon} />
        <StatCard title="نقاط التزام" value={assets.endpoints.length} icon={Link} />
      </div>
      <div className="bg-slate-800 border border-slate-600 rounded-xl overflow-hidden">
        <div className="bg-slate-900/50 border-b border-slate-600 p-4 font-bold text-white">
          شجرة الأصول
        </div>
        <div className="max-h-96 overflow-y-auto p-4 space-y-2">
          {assets.origins.map(o => {
            const ins = assets.instances.filter(i => i.origin_id === o.origin_id);
            return (
              <div key={o.origin_id} className="space-y-1">
                <div className="flex items-center gap-2 p-2 bg-slate-900 rounded-lg border border-slate-700">
                  <Globe className="w-4 h-4 text-ilde-400" />
                  <span className="font-bold text-white">{o.domain}</span>
                  <span className="ml-auto text-xs text-slate-500">أولوية {o.priority}</span>
                  <span className="text-xs px-2 py-0.5 rounded bg-blue-900/30 text-blue-300 border border-blue-500/30">{o.active ? 'نشط' : 'معطل'}</span>
                </div>
                {ins.map(i => {
                  const brs = assets.branches.filter(b => b.instance_id === i.instance_id);
                  return (
                    <div key={i.instance_id} className="pl-6 space-y-1">
                      <div className="flex items-center gap-2 p-2 bg-slate-800/50 rounded-lg border border-slate-700/50">
                        <Network className="w-4 h-4 text-slate-400" />
                        <span className="text-slate-200">{i.url}</span>
                        <span className="ml-auto text-xs text-slate-500">{i.kind}</span>
                      </div>
                      {brs.map(b => {
                        const eps = assets.endpoints.filter(e => e.branch_id === b.branch_id);
                        return (
                          <div key={b.branch_id} className="pl-6 space-y-1">
                            <div className="flex items-center gap-2 p-2 bg-slate-800/30 rounded-lg border border-slate-700/30">
                              <BranchIcon className="w-4 h-4 text-slate-400" />
                              <span className="text-slate-200 text-sm">{b.url}</span>
                              <span className="ml-auto text-xs text-slate-500">{b.capture_method || '—'}</span>
                            </div>
                            {eps.map(e => (
                              <div key={e.endpoint_id} className="pl-6">
                                <div className="flex items-center gap-2 p-2 bg-slate-800/20 rounded-lg border border-slate-700/20">
                                  <Link className="w-4 h-4 text-slate-400" />
                                  <span className="text-slate-200 text-xs">{e.url}</span>
                                  <span className="ml-auto text-xs text-slate-500">{e.last_collected ? e.last_collected.slice(0, 16) : '—'}</span>
                                </div>
                              </div>
                            ))}
                          </div>
                        );
                      })}
                    </div>
                  );
                })}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

function BranchIcon({ className = '' }) {
  return (
    <svg className={`w-5 h-5 ${className}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
    </svg>
  );
}

function HealthPage() {
  const [health, setHealth] = useState(null);
  const [services, setServices] = useState([]);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api('/health')
      .then(h => {
        setHealth(h);
        setStats(h.stats || null);
      })
      .catch(() => setHealth(null));
    api('/health/services').then(setServices).catch(() => setServices([]));
    api('/stats').then(setStats).catch(() => setStats(null));
    setLoading(false);
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white mb-2">مراقبة الصحة والتدفق</h1>
        <p className="text-slate-400">حالة الخدمات، معدل الالتقاط والمعالجة، وأحدث الاكتشافات</p>
      </div>
      {loading ? <Loading /> : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <StatCard title="NATS JetStream" value={health?.nats?.status === 'healthy' ? 'سليم' : 'غير متاح'} icon={Activity} variant={health?.nats?.status === 'healthy' ? 'healthy' : 'down'} />
            <StatCard title="PostgreSQL" value={health?.components?.postgres === 'healthy' ? 'سليم' : 'غير متاح'} icon={Database} variant={health?.components?.postgres === 'healthy' ? 'healthy' : 'down'} />
            <StatCard title="المحور الهندسي" value={health.status} icon={LayoutDashboard} variant={health.status === 'healthy' ? 'healthy' : 'degraded'} />
            <StatCard title="الأحداث المجمعة" value={stats?.collected_events ?? 0} icon={BarChart3} />
          </div>
          <div className="bg-slate-800 border border-slate-600 rounded-xl overflow-hidden">
            <div className="bg-slate-900/50 border-b border-slate-600 p-4 font-bold text-white">صحة الخدمات</div>
            <div className="p-4 space-y-2">
              {services.length === 0 ? (
                <p className="text-slate-500 text-center py-4">لا توجد بيانات صحة الخدمات.</p>
              ) : (
                services.map(s => (
                  <div key={s.service_name} className="flex items-center justify-between p-3 bg-slate-700/30 rounded-lg border border-slate-600/50">
                    <span className="font-medium text-slate-200">{s.service_name}</span>
                    <div className="flex items-center gap-2">
                      <Badge variant={s.status === 'healthy' ? 'healthy' : s.status === 'degraded' ? 'degraded' : 'down'}>{s.status === 'healthy' ? 'سليم' : s.status === 'degraded' ? 'مهدد' : 'متوقف'}</Badge>
                      {s.latency_ms !== null && s.latency_ms !== undefined && <span className="text-xs text-slate-500">{s.latency_ms}ms</span>}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="bg-slate-800 border border-slate-600 rounded-xl p-5">
              <h3 className="font-bold text-white mb-4">إحصائيات الأنابيب</h3>
              <div className="space-y-3">
                <div className="flex justify-between"><span className="text-slate-400">الأحداث المجمعة</span><span className="font-mono text-white">{stats?.collected_events ?? 0}</span></div>
                <div className="flex justify-between"><span className="text-slate-400">الفرص المؤهلة</span><span className="font-mono text-white">{stats?.qualified_leads ?? 0}</span></div>
                <div className="flex justify-between"><span className="text-slate-400">الأصول النشطة</span><span className="font-mono text-white">{stats?.origins ?? 0}</span></div>
                <div className="flex justify-between"><span className="text-slate-400">حالات الاكتشاف</span><span className="font-mono text-white">{stats?.instances ?? 0}</span></div>
              </div>
            </div>
            <div className="bg-slate-800 border border-slate-600 rounded-xl p-5">
              <h3 className="font-bold text-white mb-4">الحالة حسب الخدمة</h3>
              <div className="space-y-2">
                {Object.entries(stats?.leads_by_service || {}).map(([key, val]) => (
                  <div key={key} className="flex justify-between text-sm">
                    <span className="text-slate-300">{key}</span>
                    <span className="font-mono text-white">{val}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function PoliciesPage() {
  const [policies, setPolicies] = useState(null);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState('');

  useEffect(() => {
    api('/policies').then(p => { setPolicies(p); setLoading(false); }).catch(() => setLoading(false));
  }, []);

  if (loading) return <Loading />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white mb-2">محرر السياسات والقواعد</h1>
        <p className="text-slate-400">تعديل الخدمات، اللغات، الأسواق، والاستبعادات من ملفات الإعدادات بدون لمس الكود.</p>
        {msg && <p className="text-ilde-400 font-medium mt-2">{msg}</p>}
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card title="الخدمات المسموحة (ثلاث فقط)" icon={ShieldAlert}>
          {(policies?.services?.enabled || []).map(s => (
            <div key={s.key} className="flex items-center justify-between p-3 bg-slate-800/50 rounded border border-slate-600/50 mb-2">
              <div>
                <div className="font-medium text-white">{s.name_ar}</div>
                <div className="text-xs text-slate-500">{s.key}</div>
              </div>
              <Badge variant="healthy">مفعل</Badge>
            </div>
          ))}
          <p className="text-xs text-slate-500 mt-2">الحد الأقصى: {policies?.services?.max_count} خدمات</p>
        </Card>
        <Card title="الأسواق المدرجة" icon={Globe}>
          {(policies?.markets?.included || []).map(m => (
            <div key={m.code} className="flex items-center justify-between p-3 bg-slate-800/50 rounded border border-slate-600/50 mb-2">
              <span className="font-medium text-white">{m.name_ar}</span>
              <Badge variant="healthy">{m.code}</Badge>
            </div>
          ))}
        </Card>
        <Card title="اللغات المدعومة" icon={Mail}>
          {(policies?.languages?.included || []).map(l => (
            <div key={l.code} className="flex items-center justify-between p-3 bg-slate-800/50 rounded border border-slate-600/50 mb-2">
              <span className="font-medium text-white">{l.name_ar}</span>
              <Badge variant="healthy">{l.code}</Badge>
            </div>
          ))}
        </Card>
      </div>
      <Card title="المنصات المستبعدة" icon={AlertTriangle}>
        {(policies?.exclusions?.platforms || []).map(p => (
          <div key={p} className="flex items-center justify-between p-3 bg-rose-900/20 rounded border border-rose-500/30 mb-2">
            <span className="text-slate-200">{p}</span>
            <Badge variant="down">مستبعد</Badge>
          </div>
        ))}
      </Card>
      <div className="bg-slate-800 border border-slate-600 rounded-xl p-5">
        <button
          onClick={() => {
            api('/policies/reload', { method: 'POST' }).then(() => setMsg('تم إعادة تحميل السياسات من الملفات.'));
          }}
          className="px-4 py-2 rounded-lg bg-ilde-500 text-slate-900 font-bold"
        >
          <RefreshCw className="w-4 h-4 mr-1" /> إعادة تحميل السياسات
        </button>
      </div>
    </div>
  );
}

function Card({ title, icon: Icon, children }) {
  return (
    <div className="bg-slate-800 border border-slate-600 rounded-xl overflow-hidden">
      <div className="bg-slate-900/50 border-b border-slate-600 p-4 flex items-center gap-2 font-bold text-white">
        <Icon className="w-5 h-5 text-ilde-400" />
        {title}
      </div>
      <div className="p-4">{children}</div>
    </div>
  );
}

// ===================== Main App =====================
export default function App() {
  const [page, setPage] = useState('leads');

  return (
    <div className="min-h-screen bg-slate-900 text-slate-200">
      <nav className="sticky top-0 z-50 bg-slate-900/90 backdrop-blur border-b border-slate-700">
        <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded bg-gradient-to-br from-ilde-500 to-blue-600 flex items-center justify-center text-white font-bold text-xs">IL</div>
            <span className="font-bold text-xl tracking-tight">ILDE</span>
            <span className="text-xs text-slate-500 ml-1">Independent Lead Discovery Engine</span>
          </div>
          <div className="flex gap-1">
            {[
              { id: 'leads', label: 'الفرص المؤهلة', icon: BarChart3 },
              { id: 'assets', label: 'خريطة الأصول', icon: Network },
              { id: 'health', label: 'الصحة والتدفق', icon: Activity },
              { id: 'policies', label: 'السياسات', icon: Settings },
            ].map(item => (
              <button
                key={item.id}
                onClick={() => setPage(item.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition ${
                  page === item.id
                    ? 'bg-ilde-500/20 text-ilde-300 border border-ilde-500/30'
                    : 'text-slate-400 hover:text-white hover:bg-slate-800'
                }`}
              >
                <item.icon className="w-4 h-4" />
                {item.label}
              </button>
            ))}
          </div>
        </div>
      </nav>
      <div className="max-w-7xl mx-auto px-6 py-8">
        {page === 'leads' && <LeadsPage />}
        {page === 'assets' && <AssetsPage />}
        {page === 'health' && <HealthPage />}
        {page === 'policies' && <PoliciesPage />}
      </div>
    </div>
  );
}

const root = createRoot(document.getElementById('root'));
root.render(<App />);
