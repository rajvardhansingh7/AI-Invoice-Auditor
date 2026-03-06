import { motion } from 'framer-motion';

function StatusIcon({ status }) {
  if (status === 'completed') {
    return (
      <motion.div
        initial={{ scale: 0 }}
        animate={{ scale: 1 }}
        className="w-6 h-6 rounded-full bg-accent/20 flex items-center justify-center"
      >
        <svg className="w-3.5 h-3.5 text-accent" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={3}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
        </svg>
      </motion.div>
    );
  }

  if (status === 'running') {
    return (
      <div className="w-6 h-6 rounded-full bg-accent/20 flex items-center justify-center">
        <motion.div
          animate={{ rotate: 360 }}
          transition={{ duration: 1, repeat: Infinity, ease: 'linear' }}
          className="w-3.5 h-3.5 border-2 border-accent border-t-transparent rounded-full"
        />
      </div>
    );
  }

  return (
    <div className="w-6 h-6 rounded-full bg-white/5 flex items-center justify-center">
      <div className="w-2 h-2 rounded-full bg-text-muted/40" />
    </div>
  );
}

export default function AuditTimeline({ stages }) {
  return (
    <div className="space-y-0">
      {stages.map((stage, i) => (
        <div key={stage.key} className="flex items-start gap-3">
          <div className="flex flex-col items-center">
            <StatusIcon status={stage.status} />
            {i < stages.length - 1 && (
              <div
                className={`w-px h-6 ${
                  stage.status === 'completed' ? 'bg-accent/40' : 'bg-white/5'
                }`}
              />
            )}
          </div>
          <div className="pt-0.5 pb-3">
            <p
              className={`text-sm font-medium ${
                stage.status === 'completed'
                  ? 'text-accent'
                  : stage.status === 'running'
                    ? 'text-text-primary'
                    : 'text-text-muted'
              }`}
            >
              {stage.label}
            </p>
          </div>
        </div>
      ))}
    </div>
  );
}
