import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";
import { AuthLayout } from "../components/AuthLayout";
import { Icon } from "../components/Icon";

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await register(email, password, name);
      navigate("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not register. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout>
      <form className="auth-form" data-reveal onSubmit={handleSubmit}>
        <span className="eyebrow eyebrow--accent">Create your account</span>
        <h1>Design the room you live in.</h1>
        <p className="auth-form__subtitle">Free to use. Start your first design in a couple of minutes.</p>
        {error && (
          <div className="auth-form__error auth-form__error--shake" role="alert">
            <Icon name="alert" size={16} />
            {error}
          </div>
        )}
        <label className="float-field">
          <input placeholder=" " type="text" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} required />
          <span className="float-field__label">Name</span>
        </label>
        <label className="float-field">
          <input placeholder=" " type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <span className="float-field__label">Email</span>
        </label>
        <label className="float-field">
          <input placeholder=" "
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={8}
            required
            aria-describedby="password-hint"
          />
          <span className="float-field__label">Password</span>
          <span id="password-hint" className="field__hint">At least 8 characters.</span>
        </label>
        <button type="submit" className="button-primary button--lg" disabled={submitting} aria-busy={submitting}>
          {submitting && <span className="spinner" aria-hidden="true" />}
          {submitting ? "Creating account…" : "Create account"}
        </button>
        <p className="auth-form__switch">
          Already have an account? <Link to="/login">Log in</Link>
        </p>
      </form>
    </AuthLayout>
  );
}
