import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { PageTransition } from "./motion/motion";
import { ToastProvider } from "./components/Toast";
import "./styles/tokens.css";
import "./App.css";
import "./styles/motion.css";
import "./styles/signature.css";

// Route pages load on demand, so the first screen ships less JavaScript.
const LoginPage = lazy(() => import("./pages/LoginPage").then((m) => ({ default: m.LoginPage })));
const RegisterPage = lazy(() => import("./pages/RegisterPage").then((m) => ({ default: m.RegisterPage })));
const DashboardPage = lazy(() => import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const NewDesignPage = lazy(() => import("./pages/NewDesignPage").then((m) => ({ default: m.NewDesignPage })));
const DesignDetailPage = lazy(() => import("./pages/DesignDetailPage").then((m) => ({ default: m.DesignDetailPage })));
const CompareDesignsPage = lazy(() => import("./pages/CompareDesignsPage").then((m) => ({ default: m.CompareDesignsPage })));
const HomePage = lazy(() => import("./pages/HomePage").then((m) => ({ default: m.HomePage })));

function RouteFallback() {
  return (
    <div className="page-loading" aria-busy="true">
      <span className="loader-dots" aria-hidden="true"><i /><i /><i /></span>
      <span className="visually-hidden">Loading…</span>
    </div>
  );
}

/** "/" is the public front door: the static landing page for visitors, the
 * dashboard for anyone already signed in. landing.html lives in public/ and
 * is served by the dev server and any static host as-is. */
function RootRoute() {
  const { user, loading } = useAuth();
  useEffect(() => {
    if (!loading && !user) window.location.replace("/landing.html");
  }, [loading, user]);
  if (loading || !user) return <RouteFallback />;
  return <Navigate to="/dashboard" replace />;
}

export default function App() {
  return (
    <AuthProvider>
      <ToastProvider>
      <BrowserRouter>
        <Suspense fallback={<RouteFallback />}>
        <PageTransition>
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
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </PageTransition>
        </Suspense>
      </BrowserRouter>
      </ToastProvider>
    </AuthProvider>
  );
}
