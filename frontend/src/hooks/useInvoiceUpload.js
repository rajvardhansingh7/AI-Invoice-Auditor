import { useState, useCallback } from 'react';
import { invoiceApi } from '../lib/api';

export default function useInvoiceUpload() {
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  const upload = useCallback(async (files) => {
    setUploading(true);
    setProgress(0);
    setResult(null);
    setError(null);

    try {
      const response = await invoiceApi.upload(files, (event) => {
        if (event.total) {
          setProgress(Math.round((event.loaded / event.total) * 100));
        }
      });
      setResult(response.data);
      return response.data;
    } catch (err) {
      const message =
        err.response?.data?.detail || err.message || 'Upload failed';
      setError(message);
      throw err;
    } finally {
      setUploading(false);
    }
  }, []);

  const reset = useCallback(() => {
    setUploading(false);
    setProgress(0);
    setResult(null);
    setError(null);
  }, []);

  return { upload, uploading, progress, result, error, reset };
}
