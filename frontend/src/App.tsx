import { useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { DashboardPage } from "./pages/DashboardPage";
import { NewDesignPage } from "./pages/NewDesignPage";
import { DesignDetailPage } from "./pages/DesignDetailPage";
import { CompareDesignsPage } from "./pages/CompareDesignsPage";
import { HomePage } from "./pages/HomePage";
import "./App.css";

/** "/" is the public front door: the static landing page for visitors, the
 * dashboard for anyone already signed in. landing.html lives in public/ and
 * is served by the dev server and any static host as-is. */
function RootRoute() {
  const { user, loading } = useAuth();
  useEffect(() => {
    if (!loading && !user) window.location.replace("/landing.html");
  }, [loading, user]);
  if (loading || !user) return <div className="page-loading">Loading…</div>;
  return <Navigate to="/dashboard" replace />;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<RootRoute />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <DashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/designs/new"
            element={
              <ProtectedRoute>
                <NewDesignPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/designs/:id"
            element={
              <ProtectedRoute>
                <DesignDetailPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/designs/:id/compare"
            element={
              <ProtectedRoute>
                <CompareDesignsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/homes/:id"
            element={
              <ProtectedRoute>
                <HomePage />
              </ProtectedRoute>
            }
          />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
