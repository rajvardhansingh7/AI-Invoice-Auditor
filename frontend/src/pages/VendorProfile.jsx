import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { dashboardApi } from '../lib/api';
import RiskBadge from '../components/RiskBadge';

export default function VendorProfile() {
  const navigate = useNavigate();
  const [vendors, setVendors] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    dashboardApi.vendors({ page: 1, per_page: 50 })
      .then((res) => setVendors(res.data.vendors || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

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
      <h1 className="text-2xl font-bold">Vendors</h1>

      {vendors.length === 0 ? (
        <div className="bg-surface rounded-xl border border-border p-12 text-center">
          <p className="text-text-muted">No vendor data yet. Upload invoices to see vendor profiles.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {vendors.map((v, i) => (
            <motion.div
              key={v.vendor_name}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.05 }}
              whileHover={{ scale: 1.01 }}
              className="bg-surface rounded-xl border border-border p-5 cursor-pointer hover:border-border-strong transition-all"
              onClick={() => navigate(`/?vendor=${encodeURIComponent(v.vendor_name)}`)}
            >
              <div className="flex items-start justify-between mb-3">
                <div>
                  <h3 className="font-semibold text-text-primary">{v.vendor_name}</h3>
                  {v.vendor_gstin && (
                    <p className="text-xs font-mono text-text-muted mt-0.5">{v.vendor_gstin}</p>
                  )}
                </div>
                <RiskBadge score={Math.round(v.avg_risk_score)} size="sm" />
              </div>

              <div className="grid grid-cols-3 gap-3 text-center">
                <div>
                  <p className="font-mono text-lg font-bold text-text-primary">{v.invoice_count}</p>
                  <p className="text-text-muted text-xs">Invoices</p>
                </div>
                <div>
                  <p className="font-mono text-lg font-bold text-text-primary">
                    ₹{(v.total_billed / 1000).toFixed(0)}k
                  </p>
                  <p className="text-text-muted text-xs">Total Billed</p>
                </div>
                <div>
                  <p className="font-mono text-lg font-bold text-danger">
                    ₹{Number(v.total_overcharge).toLocaleString('en-IN')}
                  </p>
                  <p className="text-text-muted text-xs">Overcharges</p>
                </div>
              </div>
            </motion.div>
          ))}
        </div>
      )}
    </div>
  );
}
