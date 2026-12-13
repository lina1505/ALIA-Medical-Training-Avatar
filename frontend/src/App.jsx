import { BrowserRouter, Routes, Route } from "react-router-dom";

/* AUTH / LANDING */
import HomePage from "./pages/HomePage";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import RevisionCards from "./pages/RevisionCards";
/* DELEGATE FLOW */
import DelegateDashboard from "./pages/DelegateDashboard";
import AliaStage from "./components/AliaStage";

/* ADMIN / ANALYTICS */
import Dashboard from "./pages/Dashboard";
import Sessions from "./pages/Sessions";
import Delegates from "./pages/Delegates";
import ProductReport from "./pages/ProductReport";
import Users from "./pages/Users";

import ProductCatalog from "./pages/ProductCatalog";
import AliaExpertStage from "./components/AliaExpertStage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>

        {/* ===== PUBLIC ===== */}
        <Route path="/" element={<HomePage />} />
        <Route path="/login/:role" element={<LoginPage />} />
        <Route path="/register/:role" element={<RegisterPage />} />

        {/* ===== DELEGATE ===== */}
        <Route path="/delegate-dashboard" element={<DelegateDashboard />} />
        <Route path="/simulation" element={<AliaStage />} />

        {/* ===== ADMIN / ANALYTICS ===== */}
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/sessions" element={<Sessions />} />
        <Route path="/delegates" element={<Delegates />} />
        <Route path="/users" element={<Users />} />
        <Route path="/reports/products" element={<ProductReport />} />
        <Route path="/catalogue-produits" element={<ProductCatalog />} />
        <Route path="/expert-session" element={<AliaExpertStage />} />
        <Route path="/revision" element={<RevisionCards />} />

      </Routes>
    </BrowserRouter>
  );
}