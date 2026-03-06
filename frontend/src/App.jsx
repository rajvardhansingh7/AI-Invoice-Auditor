import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Navbar from './components/Navbar';
import Dashboard from './pages/Dashboard';
import Upload from './pages/Upload';
import AuditDetail from './pages/AuditDetail';
import VendorProfile from './pages/VendorProfile';

export default function App() {
  return (
    <BrowserRouter>
      <div className="min-h-screen bg-primary">
        <Navbar />
        <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/upload" element={<Upload />} />
            <Route path="/invoices/:id" element={<AuditDetail />} />
            <Route path="/vendors" element={<VendorProfile />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
