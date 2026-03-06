import { motion } from 'framer-motion';

const RISK_CONFIG = {
  low: { bg: 'bg-accent/15', text: 'text-accent', label: 'Low Risk' },
  medium: { bg: 'bg-warning/15', text: 'text-warning', label: 'Medium Risk' },
  high: { bg: 'bg-danger/15', text: 'text-danger', label: 'High Risk' },
};

function getRiskLevel(score) {
  if (score <= 30) return 'low';
  if (score <= 60) return 'medium';
  return 'high';
}

export default function RiskBadge({ score, showLabel = false, size = 'md' }) {
  const level = getRiskLevel(score);
  const config = RISK_CONFIG[level];
  const sizeClasses = size === 'sm' ? 'text-xs px-2 py-0.5' : 'text-sm px-3 py-1';

  return (
    <motion.span
      initial={{ scale: 0.8, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }}
      className={`inline-flex items-center gap-1.5 rounded-full font-mono font-semibold ${config.bg} ${config.text} ${sizeClasses}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${config.text === 'text-accent' ? 'bg-accent' : config.text === 'text-warning' ? 'bg-warning' : 'bg-danger'}`} />
      {score}
      {showLabel && <span className="font-body font-normal ml-1">{config.label}</span>}
    </motion.span>
  );
}
