import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend,
} from 'recharts';
import { dashboardApi, invoiceApi } from '../lib/api';
import SummaryStats from '../components/SummaryStats';
import RiskBadge from '../components/RiskBadge';

const CHART_COLORS = ['#00D4AA', '#FFB800', '#FF4444', '#8B5CF6', '#3B82F6', '#EC4899'];

const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-surface border border-border rounded-lg px-3 py-2 text-sm shadow-xl">
      <p className="text-text-muted mb-1">{label || payload[0]?.name}</p>
      <p className="font-mono font-bold text-accent">
        ₹{Number(payload[0].value).toLocaleString('en-IN')}
      </p>
    </div>
  );
};

export default function Dashboard() {
  const navigate = useNavigate();
  const [summary, setSummary] = useState(null);
  const [invoices, setInvoices] = useState([]);
  const [vendorChart, setVendorChart] = useState([]);
  const [typeChart, setTypeChart] = useState([]);
  const [loading, setLoading] = useState(true);

  const fetchAll = useCallback(async () => {
    try {
      const [sumRes, invRes, vcRes, tcRes] = await Promise.all([
        dashboardApi.summary(),
        invoiceApi.list({ page: 1, per_page: 15 }),
        dashboardApi.overchargesByVendor(8),
        dashboardApi.discrepancyTypes(),
      ]);
      setSummary(sumRes.data);
      setInvoices(invRes.data.invoices || []);
      setVendorChart(vcRes.data || []);
      setTypeChart(tcRes.data || []);
    } catch (err) {
      console.error('Dashboard fetch error:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAll();
    const interval = setInterval(fetchAll, 30000);
    return () => clearInterval(interval);
  }, [fetchAll]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-[60vh]">
        <motion.div
          animate={{ rotate: 360 }}
          transition={{ duration: 1, repeat: Infinity, ease: 'linear' }}
          className="w-8 h-8 border-2 border-accent border-t-transparent rounded-full"
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Dashboard</h1>
        <button
          onClick={() => navigate('/upload')}
          className="bg-accent hover:bg-accent-dim text-primary font-semibold px-5 py-2.5 rounded-lg transition-colors text-sm"
        >
          Upload Invoice
        </button>
      </div>

      {/* Top stat cards */}
      <SummaryStats data={summary} />

      {/* Charts row */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.4 }}
          className="lg:col-span-3 bg-surface rounded-xl border border-border p-5"
        >
          <h2 className="text-sm font-semibold text-text-muted mb-4">
            Overcharges by Vendor
          </h2>
          {vendorChart.length > 0 ? (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={vendorChart} margin={{ left: 10 }}>
                <XAxis
                  dataKey="vendor"
                  tick={{ fill: '#6B6B8A', fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fill: '#6B6B8A', fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`}
                />
                <Tooltip content={<CustomTooltip />} />
                <Bar dataKey="overcharge" radius={[6, 6, 0, 0]} fill="#00D4AA" />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-[280px] flex items-center justify-center text-text-muted text-sm">
              No overcharge data yet. Upload and audit invoices to populate.
            </div>
          )}
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.5 }}
          className="lg:col-span-2 bg-surface rounded-xl border border-border p-5"
        >
          <h2 className="text-sm font-semibold text-text-muted mb-4">
            Discrepancy Types
          </h2>
          {typeChart.length > 0 ? (
            <ResponsiveContainer width="100%" height={280}>
              <PieChart>
                <Pie
                  data={typeChart}
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={95}
                  paddingAngle={3}
                  dataKey="count"
                  nameKey="type"
                >
                  {typeChart.map((_, i) => (
                    <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend
                  formatter={(val) => <span className="text-text-muted text-xs capitalize">{val.replace(/_/g, ' ')}</span>}
                />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-[280px] flex items-center justify-center text-text-muted text-sm">
              No audit data yet.
            </div>
          )}
        </motion.div>
      </div>

      {/* Invoices table */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.6 }}
        className="bg-surface rounded-xl border border-border overflow-hidden"
      >
        <div className="px-5 py-4 border-b border-border">
          <h2 className="text-sm font-semibold text-text-muted">Recent Invoices</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-text-muted text-left">
                <th className="px-5 py-3 font-medium">Invoice #</th>
                <th className="px-5 py-3 font-medium">Vendor</th>
                <th className="px-5 py-3 font-medium">Date</th>
                <th className="px-5 py-3 font-medium text-right">Billed</th>
                <th className="px-5 py-3 font-medium text-center">Status</th>
                <th className="px-5 py-3 font-medium text-center">Action</th>
              </tr>
            </thead>
            <tbody>
              {invoices.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-12 text-center text-text-muted">
                    No invoices yet. Upload your first invoice to get started.
                  </td>
                </tr>
              ) : (
                invoices.map((inv) => (
                  <tr
                    key={inv.id}
                    onClick={() => navigate(`/invoices/${inv.id}`)}
                    className="border-b border-border hover:bg-white/2 cursor-pointer transition-colors"
                  >
                    <td className="px-5 py-3 font-mono text-text-primary">
                      {inv.invoice_number || '—'}
                    </td>
                    <td className="px-5 py-3 text-text-primary">{inv.vendor_name || inv.file_name}</td>
                    <td className="px-5 py-3 text-text-muted">
                      {inv.invoice_date ? new Date(inv.invoice_date).toLocaleDateString('en-IN') : '—'}
                    </td>
                    <td className="px-5 py-3 font-mono text-right text-text-primary">
                      {inv.grand_total != null ? `₹${Number(inv.grand_total).toLocaleString('en-IN')}` : '—'}
                    </td>
                    <td className="px-5 py-3 text-center">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-medium capitalize ${
                        inv.status === 'audited' ? 'bg-accent/15 text-accent' :
                        inv.status === 'failed' ? 'bg-danger/15 text-danger' :
                        'bg-white/5 text-text-muted'
                      }`}>
                        {inv.status}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-center">
                      <button
                        onClick={(e) => { e.stopPropagation(); navigate(`/invoices/${inv.id}`); }}
                        className="text-accent hover:text-accent-dim text-xs font-medium transition-colors"
                      >
                        View
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </motion.div>
    </div>
  );
}
