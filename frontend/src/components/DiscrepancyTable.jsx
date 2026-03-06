import { motion } from 'framer-motion';

const SEVERITY_STYLES = {
  CRITICAL: 'bg-danger/15 text-danger border-danger/30',
  HIGH: 'bg-red-500/10 text-red-400 border-red-500/20',
  MEDIUM: 'bg-warning/15 text-warning border-warning/30',
  LOW: 'bg-accent/10 text-accent border-accent/20',
};

export default function DiscrepancyTable({ discrepancies = [] }) {
  if (!discrepancies.length) {
    return (
      <div className="bg-surface rounded-xl border border-border p-8 text-center">
        <p className="text-accent font-medium text-lg mb-1">All Clear</p>
        <p className="text-text-muted text-sm">No discrepancies detected in this invoice.</p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {discrepancies.map((d, i) => (
        <motion.div
          key={i}
          initial={{ opacity: 0, x: -10 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ delay: i * 0.05 }}
          className={`bg-surface rounded-lg border p-4 ${SEVERITY_STYLES[d.severity] || 'border-border'}`}
        >
          <div className="flex items-start justify-between gap-3 mb-2">
            <div className="flex items-center gap-2 flex-wrap">
              <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${SEVERITY_STYLES[d.severity] || ''}`}>
                {d.severity}
              </span>
              <span className="text-xs font-mono text-text-muted uppercase bg-white/5 px-2 py-0.5 rounded">
                {(d.type || '').replace(/_/g, ' ')}
              </span>
            </div>
            {d.overcharge > 0 && (
              <span className="font-mono font-bold text-danger text-sm whitespace-nowrap">
                +₹{Number(d.overcharge).toLocaleString('en-IN')}
              </span>
            )}
          </div>

          <p className="text-sm text-text-primary font-medium mb-1">
            {d.line_item || d.description || 'Invoice-level discrepancy'}
          </p>

          <p className="text-sm text-text-muted leading-relaxed">
            {d.detail || d.explanation || ''}
          </p>

          {(d.billed_amount != null && d.correct_amount != null) && (
            <div className="flex gap-4 mt-2 text-xs font-mono">
              <span className="text-text-muted">
                Billed: <span className="text-danger">₹{Number(d.billed_amount).toLocaleString('en-IN')}</span>
              </span>
              <span className="text-text-muted">
                Correct: <span className="text-accent">₹{Number(d.correct_amount).toLocaleString('en-IN')}</span>
              </span>
            </div>
          )}

          {d.action && (
            <p className="mt-2 text-xs text-accent font-medium">
              Action: {d.action}
            </p>
          )}
        </motion.div>
      ))}
    </div>
  );
}
