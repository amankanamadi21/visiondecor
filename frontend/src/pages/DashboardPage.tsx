import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { Skeleton } from "../components/Skeleton";
import { Icon } from "../components/Icon";
import { STATUS_LABEL, formatMoney, roomIcon, roomLabel } from "../components/roomTypes";
import type { DesignSession, Home } from "../api/types";
import { HomeForm, type HomeFields } from "../components/HomeForm";

function designName(s: DesignSession): string {
  return s.title ?? `${roomLabel(s.room_type)} design`;
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function DashboardPage() {
  const [sessions, setSessions] = useState<DesignSession[] | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [pendingDelete, setPendingDelete] = useState<DesignSession | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [homes, setHomes] = useState<Home[]>([]);
  const [creatingHome, setCreatingHome] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    api
      .get<{ sessions: DesignSession[] }>("/api/sessions")
      .then((res) => setSessions(res.sessions))
      .catch(() => setLoadError(true));
    api.get<{ homes: Home[] }>("/api/homes").then((res) => setHomes(res.homes)).catch(() => {});
  }, []);

  async function createHome(fields: HomeFields) {
    try {
      navigate(`/homes/${(await api.post<{ home: Home }>("/api/homes", fields)).home.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create the home.");
    }
  }

  async function confirmDelete() {
    const session = pendingDelete;
    if (!session) return;
    setPendingDelete(null);
    setError(null);
    setDeletingId(session.id);
    try {
      await api.delete(`/api/sessions/${session.id}`);
      setSessions((prev) => prev?.filter((s) => s.id !== session.id) ?? null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete this design.");
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="dashboard-page">
      <div className="page-head">
        <div>
          <h1>Your designs</h1>
          <p className="page-head__sub">
            {sessions && sessions.length > 0
              ? `${sessions.length} ${sessions.length === 1 ? "design" : "designs"}, newest first.`
              : "Each design is one room: its photo, your preferences, and every refinement."}
          </p>
        </div>
        <div className="page-head__actions">
          <button type="button" className="button-secondary" onClick={() => setCreatingHome((v) => !v)} aria-expanded={creatingHome}>
            <Icon name="home" />
            New home
          </button>
          <Link to="/designs/new" className="button-primary">
            <Icon name="plus" />
            New design
          </Link>
        </div>
      </div>

      {creatingHome && <HomeForm submitLabel="Create home" onSubmit={createHome} onCancel={() => setCreatingHome(false)} />}

      {homes.length > 0 && (
        <section className="dashboard-homes" aria-labelledby="homes-title">
          <h2 id="homes-title">Homes</h2>
          <ul className="home-cards">
            {homes.map((h) => (
              <li key={h.id}>
                <Link to={`/homes/${h.id}`} className="home-card">
                  <span className="design-card__icon"><Icon name="home" size={20} /></span>
                  <span className="home-card__body">
                    <strong>{h.name}</strong>
                    <span className="num">
                      {h.rooms.length} {h.rooms.length === 1 ? "room" : "rooms"} · {formatMoney(h.currency, h.total_spend)}
                      {h.budget != null && ` of ${formatMoney(h.currency, h.budget)}`}
                    </span>
                  </span>
                  <Icon name="arrow-right" size={16} />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {error && (
        <div className="auth-form__error" role="alert">
          <Icon name="alert" size={16} />
          {error}
        </div>
      )}
      {loadError && (
        <div className="auth-form__error" role="alert">
          <Icon name="alert" size={16} />
          Your designs couldn't be loaded. Check that the backend is running, then refresh.
        </div>
      )}

      {sessions === null && !loadError && (
        <div className="design-grid" aria-busy="true" aria-label="Loading designs">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="skeleton--card" />
          ))}
        </div>
      )}

      {sessions?.length === 0 && (
        <div className="empty-state">
          <div className="empty-state__icon">
            <Icon name="layers" size={26} />
          </div>
          <h2>No designs yet</h2>
          <p>Upload a photo of your room, or start from a built-in sample room, and get furniture picked for your style and budget.</p>
          <Link to="/designs/new" className="button-primary">
            <Icon name="plus" />
            Start your first design
          </Link>
        </div>
      )}

      {sessions && sessions.length > 0 && (
        <ul className="design-grid">
          {sessions.map((s, i) => (
            <li key={s.id} className="design-card" style={{ ["--i" as string]: i }}>
              <div className="design-card__top">
                <span className="design-card__icon">
                  <Icon name={roomIcon(s.room_type)} size={22} />
                </span>
                <span className={`badge badge--${s.status}`}>{STATUS_LABEL[s.status]}</span>
              </div>
              <div>
                <h2 className="design-card__title">
                  <Link to={`/designs/${s.id}`}>{designName(s)}</Link>
                </h2>
                <div className="design-card__meta">
                  <span>{s.preferred_style ?? "No style set"}</span>
                  {s.budget != null && <span className="num">{formatMoney(s.currency, s.budget)}</span>}
                </div>
              </div>
              <div className="design-card__foot">
                <span>Updated {formatDate(s.updated_at)}</span>
                <button
                  type="button"
                  className="icon-button"
                  onClick={() => setPendingDelete(s)}
                  disabled={deletingId === s.id}
                  aria-label={`Delete ${designName(s)}`}
                  title="Delete design"
                >
                  <Icon name="trash" size={17} />
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      <ConfirmDialog
        open={pendingDelete !== null}
        title="Delete this design?"
        message={`"${pendingDelete ? designName(pendingDelete) : ""}" and its photos, recommendations and layouts will be removed permanently.`}
        confirmLabel="Delete design"
        onConfirm={confirmDelete}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}
