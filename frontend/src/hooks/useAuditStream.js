import { useState, useEffect, useCallback, useRef } from 'react';
import { auditStreamUrl } from '../lib/api';

const STAGE_LABELS = {
  calculation_check: 'Calculation Verification',
  gst_validation: 'GST / HSN Validation',
  rate_card_comparison: 'Rate Card Comparison',
  duplicate_detection: 'Duplicate Detection',
  surcharge_detection: 'Surcharge Detection',
  ai_anomaly_analysis: 'AI Anomaly Analysis',
  done: 'Complete',
  error: 'Error',
};

const ALL_STAGES = [
  'calculation_check',
  'gst_validation',
  'rate_card_comparison',
  'duplicate_detection',
  'surcharge_detection',
  'ai_anomaly_analysis',
];

export default function useAuditStream(invoiceId) {
  const [stages, setStages] = useState(() =>
    ALL_STAGES.map((key) => ({
      key,
      label: STAGE_LABELS[key],
      status: 'pending',
    }))
  );
  const [isComplete, setIsComplete] = useState(false);
  const [error, setError] = useState(null);
  const esRef = useRef(null);

  const connect = useCallback(() => {
    if (!invoiceId) return;

    setStages(
      ALL_STAGES.map((key) => ({
        key,
        label: STAGE_LABELS[key],
        status: 'pending',
      }))
    );
    setIsComplete(false);
    setError(null);

    const es = new EventSource(auditStreamUrl(invoiceId));
    esRef.current = es;

    es.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        const { stage, status } = data;

        if (stage === 'done') {
          setIsComplete(true);
          es.close();
          return;
        }

        if (stage === 'error') {
          setError(data.error || 'Audit failed');
          es.close();
          return;
        }

        setStages((prev) =>
          prev.map((s) =>
            s.key === stage ? { ...s, status } : s
          )
        );
      } catch {
        // ignore malformed events
      }
    };

    es.onerror = () => {
      setError('Connection lost. The audit may still be running.');
      es.close();
    };
  }, [invoiceId]);

  useEffect(() => {
    return () => {
      esRef.current?.close();
    };
  }, []);

  return { stages, isComplete, error, connect };
}
