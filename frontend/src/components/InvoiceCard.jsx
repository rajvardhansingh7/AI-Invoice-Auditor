import { motion } from 'framer-motion';
import RiskBadge from './RiskBadge';

const STATUS_STYLES = {
  uploaded: 'bg-blue-500/15 text-blue-400',
  extracting: 'bg-yellow-500/15 text-yellow-400',
  extracted: 'bg-cyan-500/15 text-cyan-300',
  auditing: 'bg-purple-500/15 text-purple-400',
  audited: 'bg-accent/15 text-accent',
  failed: 'bg-danger/15 text-danger',
};

export default function InvoiceCard({ invoice, onClick }) {
  return (
    <motion.div
      whileHover={{ scale: 1.01, backgroundColor: 'rgba(255,255,255,0.03)' }}
      onClick={() => onClick?.(invoice)}
      className="bg-surface rounded-lg border border-border p-4 cursor-pointer transition-colors"
    >
      <div className="flex items-center justify-between mb-2">
        <span className="font-mono text-sm font-semibold text-text-primary">
          {invoice.invoice_number || 'Pending extraction'}
        </span>
        <span
          className={`text-xs px-2 py-0.5 rounded-full font-medium capitalize ${STATUS_STYLES[invoice.status] || 'bg-surface text-text-muted'}`}
        >
          {invoice.status}
        </span>
      </div>

      <p className="text-text-muted text-sm truncate mb-3">
        {invoice.vendor_name || invoice.file_name}
      </p>

      <div className="flex items-center justify-between text-sm">
        <span className="text-text-muted">
          {invoice.invoice_date
            ? new Date(invoice.invoice_date).toLocaleDateString('en-IN')
            : '—'}
        </span>
        {invoice.grand_total != null && (
          <span className="font-mono font-semibold text-text-primary">
            ₹{Number(invoice.grand_total).toLocaleString('en-IN')}
          </span>
        )}
      </div>
    </motion.div>
  );
}
