import { useState, useCallback, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import useInvoiceUpload from '../hooks/useInvoiceUpload';
import useAuditStream from '../hooks/useAuditStream';
import AuditTimeline from '../components/AuditTimeline';
import { invoiceApi } from '../lib/api';

const ACCEPT = '.pdf,.png,.jpg,.jpeg,.tiff,.tif';
const ACCEPT_TYPES = ['application/pdf', 'image/png', 'image/jpeg', 'image/tiff'];

function FilePreview({ file, onRemove }) {
  const isPdf = file.type === 'application/pdf';
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.9 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.9 }}
      className="bg-surface border border-border rounded-lg p-3 flex items-center gap-3"
    >
      <div className="w-10 h-10 rounded-lg bg-accent/10 flex items-center justify-center text-accent text-lg font-bold">
        {isPdf ? 'PDF' : 'IMG'}
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-sm text-text-primary truncate">{file.name}</p>
        <p className="text-xs text-text-muted">{(file.size / 1024).toFixed(0)} KB</p>
      </div>
      <button onClick={onRemove} className="text-text-muted hover:text-danger transition-colors p-1">
        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
        </svg>
      </button>
    </motion.div>
  );
}

export default function Upload() {
  const navigate = useNavigate();
  const fileInputRef = useRef(null);
  const [files, setFiles] = useState([]);
  const [dragOver, setDragOver] = useState(false);
  const [phase, setPhase] = useState('select'); // select | uploading | processing | done
  const [activeInvoiceId, setActiveInvoiceId] = useState(null);

  const { upload, uploading, progress, result, error: uploadError } = useInvoiceUpload();
  const { stages, isComplete, error: streamError, connect } = useAuditStream(activeInvoiceId);

  const addFiles = useCallback((incoming) => {
    const valid = Array.from(incoming).filter((f) => ACCEPT_TYPES.includes(f.type));
    setFiles((prev) => [...prev, ...valid]);
  }, []);

  const handleDrop = useCallback((e) => {
    e.preventDefault();
    setDragOver(false);
    addFiles(e.dataTransfer.files);
  }, [addFiles]);

  const removeFile = useCallback((idx) => {
    setFiles((prev) => prev.filter((_, i) => i !== idx));
  }, []);

  const handleUpload = useCallback(async () => {
    if (!files.length) return;

    setPhase('uploading');
    try {
      const data = await upload(files);
      const firstId = data.invoices?.[0]?.id;

      if (firstId) {
        setActiveInvoiceId(firstId);
        setPhase('processing');

        // Wait briefly for extraction to start, then trigger audit if extracted
        setTimeout(async () => {
          try {
            const inv = await invoiceApi.get(firstId);
            if (inv.data.status === 'extracted') {
              await invoiceApi.triggerAudit(firstId);
              connect();
            }
          } catch {
            // extraction still in progress — user can trigger audit later
          }
        }, 5000);
      } else {
        setPhase('done');
      }
    } catch {
      setPhase('select');
    }
  }, [files, upload, connect]);

  // When SSE reports done, switch to final phase
  if (isComplete && phase === 'processing') {
    setPhase('done');
  }

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold mb-1">Upload Invoice</h1>
        <p className="text-text-muted text-sm">
          Upload one or more invoices (PDF, PNG, JPG, TIFF) for AI-powered audit.
        </p>
      </div>

      <AnimatePresence mode="wait">
        {/* ── Phase: File Selection ── */}
        {phase === 'select' && (
          <motion.div key="select" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <div
              onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
              onDragLeave={() => setDragOver(false)}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              className={`border-2 border-dashed rounded-xl p-12 text-center cursor-pointer transition-all duration-300 ${
                dragOver
                  ? 'border-accent bg-accent/5 scale-[1.01]'
                  : 'border-border hover:border-text-muted'
              }`}
            >
              <motion.div
                animate={dragOver ? { scale: 1.1 } : { scale: 1 }}
                className="text-4xl mb-3"
              >
                📄
              </motion.div>
              <p className="text-text-primary font-medium mb-1">
                Drag & drop invoices here
              </p>
              <p className="text-text-muted text-sm">
                or click to browse — PDF, PNG, JPG, TIFF up to 50 MB
              </p>
              <input
                ref={fileInputRef}
                type="file"
                accept={ACCEPT}
                multiple
                onChange={(e) => addFiles(e.target.files)}
                className="hidden"
              />
            </div>

            {files.length > 0 && (
              <div className="mt-4 space-y-2">
                <AnimatePresence>
                  {files.map((f, i) => (
                    <FilePreview key={`${f.name}-${i}`} file={f} onRemove={() => removeFile(i)} />
                  ))}
                </AnimatePresence>

                {uploadError && (
                  <p className="text-danger text-sm mt-2">{uploadError}</p>
                )}

                <button
                  onClick={handleUpload}
                  className="w-full mt-4 bg-accent hover:bg-accent-dim text-primary font-semibold py-3 rounded-lg transition-colors"
                >
                  Upload {files.length} file{files.length > 1 ? 's' : ''}
                </button>
              </div>
            )}
          </motion.div>
        )}

        {/* ── Phase: Uploading ── */}
        {phase === 'uploading' && (
          <motion.div key="uploading" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            className="bg-surface rounded-xl border border-border p-8 text-center"
          >
            <motion.div
              animate={{ rotate: 360 }}
              transition={{ duration: 1.5, repeat: Infinity, ease: 'linear' }}
              className="w-12 h-12 border-3 border-accent border-t-transparent rounded-full mx-auto mb-4"
            />
            <p className="text-text-primary font-medium mb-2">Uploading...</p>
            <div className="w-full bg-white/5 rounded-full h-2 overflow-hidden">
              <motion.div
                className="h-full bg-accent rounded-full"
                initial={{ width: 0 }}
                animate={{ width: `${progress}%` }}
                transition={{ duration: 0.3 }}
              />
            </div>
            <p className="text-text-muted text-sm mt-2">{progress}%</p>
          </motion.div>
        )}

        {/* ── Phase: Processing (extraction + audit) ── */}
        {phase === 'processing' && (
          <motion.div key="processing" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            className="bg-surface rounded-xl border border-border p-6"
          >
            <h2 className="font-semibold mb-1">Processing Invoice</h2>
            <p className="text-text-muted text-sm mb-5">
              AI is extracting data and running audit checks...
            </p>

            {/* Extraction stage (always first) */}
            <div className="flex items-start gap-3 mb-1">
              <div className="flex flex-col items-center">
                <div className="w-6 h-6 rounded-full bg-accent/20 flex items-center justify-center">
                  {stages[0]?.status === 'pending' ? (
                    <motion.div
                      animate={{ rotate: 360 }}
                      transition={{ duration: 1, repeat: Infinity, ease: 'linear' }}
                      className="w-3.5 h-3.5 border-2 border-accent border-t-transparent rounded-full"
                    />
                  ) : (
                    <svg className="w-3.5 h-3.5 text-accent" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={3}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                    </svg>
                  )}
                </div>
                <div className="w-px h-4 bg-accent/40" />
              </div>
              <p className="text-sm font-medium text-accent pt-0.5">OCR Extraction</p>
            </div>

            <AuditTimeline stages={stages} />

            {streamError && (
              <p className="text-warning text-sm mt-3">{streamError}</p>
            )}
          </motion.div>
        )}

        {/* ── Phase: Done ── */}
        {phase === 'done' && (
          <motion.div key="done" initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }}
            className="bg-surface rounded-xl border border-accent/30 p-8 text-center"
          >
            <motion.div
              initial={{ scale: 0 }}
              animate={{ scale: 1 }}
              transition={{ type: 'spring', stiffness: 200 }}
              className="w-16 h-16 rounded-full bg-accent/15 flex items-center justify-center mx-auto mb-4"
            >
              <svg className="w-8 h-8 text-accent" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
              </svg>
            </motion.div>

            <h2 className="text-lg font-semibold text-accent mb-1">Audit Complete</h2>
            <p className="text-text-muted text-sm mb-6">
              {result?.uploaded || 1} invoice(s) processed successfully.
            </p>

            <div className="flex gap-3 justify-center">
              {activeInvoiceId && (
                <button
                  onClick={() => navigate(`/invoices/${activeInvoiceId}`)}
                  className="bg-accent hover:bg-accent-dim text-primary font-semibold px-6 py-2.5 rounded-lg transition-colors text-sm"
                >
                  View Full Audit Report
                </button>
              )}
              <button
                onClick={() => { setPhase('select'); setFiles([]); setActiveInvoiceId(null); }}
                className="bg-white/5 hover:bg-white/10 text-text-primary font-medium px-6 py-2.5 rounded-lg transition-colors text-sm"
              >
                Upload Another
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
