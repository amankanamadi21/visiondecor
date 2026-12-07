import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";
import { AuthLayout } from "../components/AuthLayout";
import { Icon } from "../components/Icon";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not log in. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout>
      <form className="auth-form" data-reveal onSubmit={handleSubmit}>
        <span className="eyebrow eyebrow--accent">Welcome back</span>
        <h1>Your rooms are waiting.</h1>
        <p className="auth-form__subtitle">Log in to continue your designs.</p>
        {error && (
          <div className="auth-form__error auth-form__error--shake" role="alert">
            <Icon name="alert" size={16} />
            {error}
          </div>
        )}
        <label className="float-field">
          <input placeholder=" " type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <span className="float-field__label">Email</span>
        </label>
        <label className="float-field">
          <input placeholder=" "
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
          <span className="float-field__label">Password</span>
        </label>
        <button type="submit" className="button-primary button--lg" disabled={submitting} aria-busy={submitting}>
          {submitting && <span className="spinner" aria-hidden="true" />}
          {submitting ? "Logging in…" : "Log in"}
        </button>
        <p className="auth-form__switch">
          No account yet? <Link to="/register">Create one</Link>
        </p>
      </form>
    </AuthLayout>
  );
}
