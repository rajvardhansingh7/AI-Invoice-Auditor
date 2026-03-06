import { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { invoiceApi } from '../lib/api';
import RiskBadge from '../components/RiskBadge';
import DiscrepancyTable from '../components/DiscrepancyTable';

function RiskGauge({ score }) {
  const angle = (score / 100) * 180 - 90; // -90 to 90 degrees
  const color = score <= 30 ? '#00D4AA' : score <= 60 ? '#FFB800' : '#FF4444';

  return (
    <div className="flex flex-col items-center">
      <svg viewBox="0 0 200 120" className="w-48">
        {/* Background arc */}
        <path
          d="M 20 100 A 80 80 0 0 1 180 100"
          fill="none"
          stroke="rgba(255,255,255,0.06)"
          strokeWidth="12"
          strokeLinecap="round"
        />
        {/* Score arc */}
        <motion.path
          d="M 20 100 A 80 80 0 0 1 180 100"
          fill="none"
          stroke={color}
          strokeWidth="12"
          strokeLinecap="round"
          initial={{ pathLength: 0 }}
          animate={{ pathLength: score / 100 }}
          transition={{ duration: 1.5, ease: 'easeOut' }}
        />
        {/* Needle */}
        <motion.line
          x1="100"
          y1="100"
          x2="100"
          y2="35"
          stroke={color}
          strokeWidth="2.5"
          strokeLinecap="round"
          initial={{ rotate: -90 }}
          animate={{ rotate: angle }}
          transition={{ duration: 1.5, ease: 'easeOut' }}
          style={{ transformOrigin: '100px 100px' }}
        />
        <circle cx="100" cy="100" r="4" fill={color} />
      </svg>
      <span className="font-mono text-3xl font-bold mt-1" style={{ color }}>{score}</span>
      <span className="text-text-muted text-sm">Risk Score</span>
    </div>
  );
}

function RecommendationBanner({ recommendation, riskScore }) {
  const isReject = riskScore >= 70;
  const isQuery = riskScore >= 40;

  const bg = isReject ? 'bg-danger/10 border-danger/30' : isQuery ? 'bg-warning/10 border-warning/30' : 'bg-accent/10 border-accent/30';
  const icon = isReject ? '🚫' : isQuery ? '⚠️' : '✅';

  return (
    <div className={`rounded-lg border p-4 ${bg}`}>
      <div className="flex items-start gap-3">
        <span className="text-xl">{icon}</span>
        <p className="text-sm text-text-primary leading-relaxed">{recommendation}</p>
      </div>
    </div>
  );
}

export default function AuditDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [invoice, setInvoice] = useState(null);
  const [audit, setAudit] = useState(null);
  const [loading, setLoading] = useState(true);
  const [auditLoading, setAuditLoading] = useState(false);

  const fetchData = useCallback(async () => {
    try {
      const invRes = await invoiceApi.get(id);
      setInvoice(invRes.data);

      try {
        const auditRes = await invoiceApi.getAudit(id);
        setAudit(auditRes.data);
      } catch {
        setAudit(null);
      }
    } catch (err) {
      console.error('Failed to load invoice:', err);
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const triggerAudit = useCallback(async () => {
    setAuditLoading(true);
    try {
      await invoiceApi.triggerAudit(id);
      // Poll for completion
      const poll = setInterval(async () => {
        try {
          const res = await invoiceApi.getAudit(id);
          if (res.data.status === 'completed' || res.data.status === 'failed') {
            setAudit(res.data);
            clearInterval(poll);
            setAuditLoading(false);
            fetchData();
          }
        } catch { /* still waiting */ }
      }, 2000);
    } catch (err) {
      console.error('Audit trigger failed:', err);
      setAuditLoading(false);
    }
  }, [id, fetchData]);

  const downloadReport = useCallback(async () => {
    try {
      const res = await invoiceApi.downloadReport(id);
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = `audit_report_${id}.pdf`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch {
      alert('Report not yet generated.');
    }
  }, [id]);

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

  if (!invoice) {
    return (
      <div className="text-center py-20">
        <p className="text-text-muted">Invoice not found.</p>
        <button onClick={() => navigate('/')} className="text-accent mt-4 text-sm">Back to Dashboard</button>
      </div>
    );
  }

  const discrepancies = audit?.discrepancies || [];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <button onClick={() => navigate('/')} className="text-text-muted hover:text-text-primary transition-colors">
            <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
            </svg>
          </button>
          <div>
            <h1 className="text-xl font-bold">
              {invoice.invoice_number || invoice.file_name}
            </h1>
            <p className="text-text-muted text-sm">
              {invoice.vendor_name || 'Unknown vendor'} — {invoice.invoice_date
                ? new Date(invoice.invoice_date).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
                : 'Date unknown'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {invoice.status === 'extracted' && !audit && (
            <button
              onClick={triggerAudit}
              disabled={auditLoading}
              className="bg-accent hover:bg-accent-dim disabled:opacity-50 text-primary font-semibold px-4 py-2 rounded-lg transition-colors text-sm"
            >
              {auditLoading ? 'Auditing...' : 'Run Audit'}
            </button>
          )}
          {audit && (
            <button onClick={downloadReport}
              className="bg-white/5 hover:bg-white/10 text-text-primary font-medium px-4 py-2 rounded-lg transition-colors text-sm">
              Download Report PDF
            </button>
          )}
        </div>
      </div>

      {/* Two-panel layout */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* LEFT: Invoice preview */}
        <div className="lg:col-span-2">
          <div className="bg-surface rounded-xl border border-border p-4 sticky top-6">
            <h3 className="text-sm font-semibold text-text-muted mb-3">Invoice Preview</h3>

            {invoice.file_type === 'application/pdf' ? (
              <iframe
                src={`${import.meta.env.VITE_API_URL || ''}/uploads/${invoice.file_path?.split(/[/\\]/).pop()}`}
                className="w-full h-[600px] rounded-lg border border-border bg-white"
                title="Invoice PDF"
              />
            ) : (
              <img
                src={`${import.meta.env.VITE_API_URL || ''}/uploads/${invoice.file_path?.split(/[/\\]/).pop()}`}
                alt="Invoice"
                className="w-full rounded-lg border border-border"
              />
            )}

            {/* Extracted data summary */}
            {invoice.extracted_data && (
              <div className="mt-4 space-y-2 text-sm">
                <h4 className="text-text-muted font-medium text-xs uppercase tracking-wider">Extracted Data</h4>
                <div className="grid grid-cols-2 gap-2">
                  <div className="bg-white/3 rounded-lg p-2">
                    <span className="text-text-muted text-xs">GSTIN</span>
                    <p className="font-mono text-text-primary text-xs mt-0.5">{invoice.vendor_gstin || '—'}</p>
                  </div>
                  <div className="bg-white/3 rounded-lg p-2">
                    <span className="text-text-muted text-xs">PO #</span>
                    <p className="font-mono text-text-primary text-xs mt-0.5">{invoice.po_number || '—'}</p>
                  </div>
                  <div className="bg-white/3 rounded-lg p-2">
                    <span className="text-text-muted text-xs">Subtotal</span>
                    <p className="font-mono text-text-primary text-xs mt-0.5">
                      {invoice.subtotal != null ? `₹${Number(invoice.subtotal).toLocaleString('en-IN')}` : '—'}
                    </p>
                  </div>
                  <div className="bg-white/3 rounded-lg p-2">
                    <span className="text-text-muted text-xs">Total GST</span>
                    <p className="font-mono text-text-primary text-xs mt-0.5">
                      {invoice.total_gst != null ? `₹${Number(invoice.total_gst).toLocaleString('en-IN')}` : '—'}
                    </p>
                  </div>
                </div>
                <div className="bg-accent/5 border border-accent/20 rounded-lg p-3 text-center">
                  <span className="text-text-muted text-xs">Grand Total</span>
                  <p className="font-mono text-xl font-bold text-accent">
                    ₹{invoice.grand_total != null ? Number(invoice.grand_total).toLocaleString('en-IN') : '—'}
                  </p>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* RIGHT: Audit findings */}
        <div className="lg:col-span-3 space-y-5">
          {!audit ? (
            <div className="bg-surface rounded-xl border border-border p-12 text-center">
              {invoice.status === 'uploaded' || invoice.status === 'extracting' ? (
                <>
                  <p className="text-text-muted mb-2">Invoice is being processed...</p>
                  <p className="text-text-muted text-sm">Data extraction must complete before audit can run.</p>
                </>
              ) : auditLoading ? (
                <>
                  <motion.div
                    animate={{ rotate: 360 }}
                    transition={{ duration: 1, repeat: Infinity, ease: 'linear' }}
                    className="w-10 h-10 border-2 border-accent border-t-transparent rounded-full mx-auto mb-4"
                  />
                  <p className="text-text-primary">Running audit checks...</p>
                </>
              ) : (
                <>
                  <p className="text-text-muted mb-2">No audit results yet.</p>
                  <p className="text-text-muted text-sm">Click "Run Audit" to analyze this invoice.</p>
                </>
              )}
            </div>
          ) : (
            <>
              {/* Risk score gauge + recommendation */}
              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                className="bg-surface rounded-xl border border-border p-6"
              >
                <div className="flex flex-col sm:flex-row items-center gap-6">
                  <RiskGauge score={audit.risk_score || 0} />
                  <div className="flex-1 space-y-3">
                    <div className="flex items-center gap-2">
                      <RiskBadge score={audit.risk_score || 0} showLabel />
                      <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${
                        audit.status === 'completed' ? 'bg-accent/15 text-accent' : 'bg-warning/15 text-warning'
                      }`}>
                        {audit.status}
                      </span>
                    </div>
                    {audit.recommendation && (
                      <RecommendationBanner
                        recommendation={audit.recommendation}
                        riskScore={audit.risk_score || 0}
                      />
                    )}
                  </div>
                </div>
              </motion.div>

              {/* Total overcharge box */}
              {audit.total_overcharge_amount > 0 && (
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.1 }}
                  className="bg-danger/5 border border-danger/20 rounded-xl p-5 text-center"
                >
                  <span className="text-text-muted text-sm">Total Overcharge Detected</span>
                  <p className="font-mono text-3xl font-bold text-danger mt-1">
                    ₹{Number(audit.total_overcharge_amount).toLocaleString('en-IN')}
                  </p>
                </motion.div>
              )}

              {/* Summary */}
              {audit.summary && (
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.15 }}
                  className="bg-surface rounded-xl border border-border p-4"
                >
                  <p className="text-sm text-text-primary leading-relaxed">{audit.summary}</p>
                </motion.div>
              )}

              {/* Discrepancy cards */}
              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.2 }}
              >
                <h3 className="text-sm font-semibold text-text-muted mb-3">
                  Discrepancies ({discrepancies.length})
                </h3>
                <DiscrepancyTable discrepancies={discrepancies} />
              </motion.div>

              {/* Action buttons */}
              <div className="flex flex-wrap gap-3">
                <button onClick={downloadReport}
                  className="bg-accent hover:bg-accent-dim text-primary font-semibold px-5 py-2.5 rounded-lg transition-colors text-sm">
                  Download Report PDF
                </button>
                <button className="bg-white/5 hover:bg-white/10 text-text-primary font-medium px-5 py-2.5 rounded-lg transition-colors text-sm">
                  Mark Resolved
                </button>
                <button className="bg-danger/10 hover:bg-danger/20 text-danger font-medium px-5 py-2.5 rounded-lg transition-colors text-sm">
                  Escalate
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
