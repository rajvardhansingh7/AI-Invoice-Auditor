import { motion, useMotionValue, useTransform, animate } from 'framer-motion';
import { useEffect, useRef } from 'react';

function AnimatedCounter({ value, prefix = '', suffix = '', decimals = 0 }) {
  const count = useMotionValue(0);
  const rounded = useTransform(count, (v) =>
    decimals > 0 ? v.toFixed(decimals) : Math.round(v).toLocaleString('en-IN')
  );
  const nodeRef = useRef(null);

  useEffect(() => {
    const controls = animate(count, value, {
      duration: 1.8,
      ease: [0.25, 0.46, 0.45, 0.94],
    });
    return controls.stop;
  }, [value, count]);

  useEffect(() => {
    const unsubscribe = rounded.on('change', (v) => {
      if (nodeRef.current) nodeRef.current.textContent = `${prefix}${v}${suffix}`;
    });
    return unsubscribe;
  }, [rounded, prefix, suffix]);

  return <span ref={nodeRef}>{prefix}0{suffix}</span>;
}

const STAT_CARDS = [
  {
    key: 'total_invoices',
    label: 'Total Invoices Processed',
    icon: '📄',
    field: 'total_invoices',
  },
  {
    key: 'total_billed',
    label: 'Total Billed Amount',
    icon: '💰',
    field: 'total_billed_amount',
    prefix: '₹',
  },
  {
    key: 'overcharges',
    label: 'Overcharges Found',
    icon: '🔍',
    field: 'total_overcharges_found',
    prefix: '₹',
  },
  {
    key: 'recovery',
    label: 'Recovery Rate',
    icon: '📈',
    field: 'recovery_rate_percent',
    suffix: '%',
    decimals: 1,
  },
];

export default function SummaryStats({ data }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {STAT_CARDS.map((card, i) => (
        <motion.div
          key={card.key}
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: i * 0.1, duration: 0.5 }}
          whileHover={{ scale: 1.02, boxShadow: '0 0 30px rgba(0,212,170,0.08)' }}
          className="bg-surface rounded-xl p-5 border border-border hover:border-border-strong transition-all duration-300"
        >
          <div className="flex items-center justify-between mb-3">
            <span className="text-text-muted text-sm">{card.label}</span>
            <span className="text-xl">{card.icon}</span>
          </div>
          <div className="font-mono text-2xl font-bold text-text-primary">
            <AnimatedCounter
              value={data?.[card.field] ?? 0}
              prefix={card.prefix || ''}
              suffix={card.suffix || ''}
              decimals={card.decimals || 0}
            />
          </div>
        </motion.div>
      ))}
    </div>
  );
}
