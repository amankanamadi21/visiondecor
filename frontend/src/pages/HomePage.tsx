import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { DesignSession, Home, HomeRoom, Job, Recommendation } from "../api/types";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { HomeForm, type HomeFields } from "../components/HomeForm";
import { Icon } from "../components/Icon";
import { JobProgress } from "../components/JobProgress";
import { downloadCsv } from "../components/ShoppingList";
import { Skeleton } from "../components/Skeleton";
import { STATUS_LABEL, formatMoney, roomIcon, roomLabel } from "../components/roomTypes";

const roomName = (r: DesignSession) => r.title ?? `${roomLabel(r.room_type)} design`;

/** Whole-home planning (2026-11-11): rooms, one budget split by floor area,
 * a shared style, and one shopping list across every room. */
export function HomePage() {
  const { id } = useParams();
  const homeId = Number(id);
  const navigate = useNavigate();
  const [home, setHome] = useState<Home | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [designs, setDesigns] = useState<DesignSession[]>([]);
  const [lists, setLists] = useState<Record<number, Recommendation>>({});
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [regenerating, setRegenerating] = useState<{ roomId: number; jobId: number } | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get<{ home: Home }>(`/api/homes/${homeId}`);
      setHome(res.home);
      const ready = res.home.rooms.filter((r) => r.status === "ready");
      const recs = await Promise.all(
        ready.map((r) => api.get<{ recommendation: Recommendation }>(`/api/sessions/${r.id}/recommendation`).catch(() => null))
      );
      setLists(Object.fromEntries(ready.flatMap((r, i) => (recs[i] ? [[r.id, recs[i]!.recommendation]] : []))));
    } catch {
      setNotFound(true);
      return;
    }
    // Only feeds "Add an existing design": its failure isn't a missing home.
    api.get<{ sessions: DesignSession[] }>("/api/sessions").then((r) => setDesigns(r.sessions)).catch(() => {});
  }, [homeId]);

  useEffect(() => {
    load();
  }, [load]);

  async function act(path: string, body: unknown, done: string, method: "post" | "patch" | "delete" = "post"): Promise<boolean> {
    setError(null);
    setNotice(null);
    try {
      const res = await (method === "delete" ? api.delete<{ home: Home }>(path) : api[method]<{ home: Home; skipped_room_ids?: number[] }>(path, body));
      setHome(res.home);
      const skipped = (res as { skipped_room_ids?: number[] }).skipped_room_ids?.length;
      setNotice(skipped ? `${done} ${skipped} room${skipped === 1 ? " has" : "s have"} no dimensions yet, so kept their own budget.` : done);
      return true;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "That didn't work. Please try again.");
      return false;
    }
  }

  async function save(fields: HomeFields) {
    // Keep the form (and the typed edits) open when the save failed.
    if (await act(`/api/homes/${homeId}`, fields, "Home saved.", "patch")) setEditing(false);
  }

  async function deleteHome() {
    setConfirmDelete(false);
    try {
      await api.delete(`/api/homes/${homeId}`);
      navigate("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete this home.");
    }
  }

  async function regenerate(room: HomeRoom) {
    setError(null);
    try {
      setRegenerating({ roomId: room.id, jobId: (await api.post<{ job_id: number }>(`/api/sessions/${room.id}/generate`)).job_id });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not regenerate this room.");
    }
  }

  function exportList() {
    if (!home) return;
    const rows: (string | number)[][] = [["Room", "Item", "Category", `Price (${home.currency})`, "Product link"]];
    for (const room of home.rooms) {
      for (const item of lists[room.id]?.items ?? []) {
        rows.push([roomName(room), item.catalog_item.name, item.catalog_item.category, item.catalog_item.price, item.catalog_item.product_url ?? ""]);
      }
    }
    rows.push(["Total", "", "", home.total_spend, ""]);
    downloadCsv(rows, home.name);
  }

  if (notFound) {
    return (
      <div className="dashboard-page">
        <div className="empty-state">
          <h2>This home could not be found</h2>
          <Link to="/dashboard" className="button-primary">Back to your designs</Link>
        </div>
      </div>
    );
  }
  if (!home) {
    return (
      <div className="dashboard-page" aria-busy="true">
        <Skeleton className="skeleton--title" />
        <Skeleton className="skeleton--block" />
      </div>
    );
  }

  const left = home.budget != null ? home.budget - home.total_spend : null;
  const looseDesigns = designs.filter((d) => d.home_id === null);
  const anyList = home.rooms.some((r) => lists[r.id]);

  return (
    <div className="dashboard-page home-page">
      <Link to="/dashboard" className="link-back">
        <Icon name="arrow-left" size={16} />
        Your designs
      </Link>
      <div className="detail-head">
        <div>
          <span className="eyebrow">Home</span>
          <h1>{home.name}</h1>
          <div className="detail-head__meta">
            <span className="badge badge--plain num">{home.rooms.length} {home.rooms.length === 1 ? "room" : "rooms"}</span>
            {home.preferred_style && <span className="badge badge--plain">{home.preferred_style}</span>}
          </div>
        </div>
        <div className="page-head__actions">
          <button type="button" className="button-secondary" onClick={() => setEditing((v) => !v)} aria-expanded={editing}>
            Edit home
          </button>
          <button type="button" className="icon-button" onClick={() => setConfirmDelete(true)} aria-label="Delete this home" title="Delete home">
            <Icon name="trash" size={17} />
          </button>
        </div>
      </div>

      {editing && <HomeForm initial={home} submitLabel="Save home" onSubmit={save} onCancel={() => setEditing(false)} />}
      {error && (
        <div className="auth-form__error" role="alert">
          <Icon name="alert" size={16} />
          {error}
        </div>
      )}
      {notice && (
        <div className="notice notice--info" role="status">
          <Icon name="check" size={16} />
          <span>{notice}</span>
        </div>
      )}

      <div className="stat-row">
        <div className="stat">
          <div className="stat__label">Spent across rooms</div>
          <div className="stat__value num">{formatMoney(home.currency, home.total_spend)}</div>
          <div className="stat__sub">latest design of each room</div>
        </div>
        <div className="stat">
          <div className="stat__label">Home budget</div>
          <div className="stat__value num">{home.budget != null ? formatMoney(home.currency, home.budget) : "Not set"}</div>
          <div className="stat__sub">split across rooms by floor area</div>
        </div>
        <div className="stat">
          <div className="stat__label">{left == null || left >= 0 ? "Left" : "Over"}</div>
          <div className={`stat__value num ${left == null ? "" : left >= 0 ? "within-budget" : "over-budget"}`}>
            {left == null ? "—" : formatMoney(home.currency, Math.abs(left))}
          </div>
          <div className="stat__sub">{left == null ? "set a home budget to track" : "against the home budget"}</div>
        </div>
      </div>

      <section className="home-section" data-reveal aria-labelledby="rooms-title">
        <div className="shopping-list__head">
          <div>
            <h2 id="rooms-title">Rooms</h2>
            <p>Suggested budgets are each room's share of the home budget by its entered floor area.</p>
          </div>
          <div className="shopping-list__actions">
            {home.budget != null && home.rooms.length > 0 && (
              <button type="button" className="button-secondary" onClick={() => act(`/api/homes/${homeId}/split-budget`, undefined, "Room budgets updated from the floor-area split. Regenerate a room to use its new budget.")}>
                <Icon name="ruler" size={16} />
                Apply budget split
              </button>
            )}
            {home.preferred_style && home.rooms.length > 0 && (
              <button type="button" className="button-secondary" onClick={() => act(`/api/homes/${homeId}/apply-style`, undefined, `${home.preferred_style} applied to every room. Regenerate a room to see it.`)}>
                <Icon name="sparkle" size={16} />
                Apply {home.preferred_style} to all rooms
              </button>
            )}
          </div>
        </div>

        {home.rooms.length === 0 && <p className="wizard-step__hint">No rooms yet. Add a new room or one of your existing designs below.</p>}
        <ul className="home-rooms">
          {home.rooms.map((room) => (
            <li key={room.id} className="home-room">
              <span className="design-card__icon">
                <Icon name={roomIcon(room.room_type)} size={20} />
              </span>
              <div className="home-room__main">
                <Link to={`/designs/${room.id}`} className="home-room__name">{roomName(room)}</Link>
                <span className="home-room__meta">
                  <span className={`badge badge--${room.status}`}>{STATUS_LABEL[room.status]}</span>
                  <span className="num">{room.area_m2 != null ? `${room.area_m2} m²` : "No dimensions"}</span>
                  {room.preferred_style && <span>{room.preferred_style}</span>}
                </span>
              </div>
              <dl className="home-room__money">
                <div><dt>Budget</dt><dd className="num">{room.budget != null ? formatMoney(home.currency, room.budget) : "—"}</dd></div>
                <div><dt>Suggested</dt><dd className="num">{room.suggested_budget != null ? formatMoney(home.currency, room.suggested_budget) : "—"}</dd></div>
                <div><dt>Spent</dt><dd className="num">{room.spend != null ? formatMoney(home.currency, room.spend) : "—"}</dd></div>
              </dl>
              <div className="home-room__actions">
                {regenerating?.roomId === room.id ? (
                  <div style={{ minWidth: 200 }}>
                    <JobProgress
                      jobId={regenerating.jobId}
                      onDone={(_job: Job) => { setRegenerating(null); load(); }}
                      onError={(job: Job) => { setRegenerating(null); setError(job.error_message ?? "Regeneration failed."); }}
                    />
                  </div>
                ) : (
                  room.preferred_style && room.budget != null && (
                    <button type="button" className="button-secondary" onClick={() => regenerate(room)} disabled={regenerating !== null}>
                      <Icon name="refresh" size={16} />
                      Regenerate
                    </button>
                  )
                )}
                <button type="button" className="icon-button" onClick={() => act(`/api/homes/${homeId}/rooms/${room.id}`, undefined, `${roomName(room)} removed from this home.`, "delete")} aria-label={`Remove ${roomName(room)} from this home`} title="Remove from home">
                  <Icon name="x" size={17} />
                </button>
              </div>
            </li>
          ))}
        </ul>

        <div className="home-add">
          <Link to={`/designs/new?home=${homeId}`} className="button-primary">
            <Icon name="plus" size={16} />
            Add a new room
          </Link>
          {looseDesigns.length > 0 && (
            <label className="home-add__existing">
              <span className="visually-hidden">Add an existing design</span>
              <select
                value=""
                onChange={(e) => e.target.value && act(`/api/homes/${homeId}/rooms`, { session_id: Number(e.target.value) }, "Design added to this home.").then(load)}
              >
                <option value="">Add an existing design…</option>
                {looseDesigns.map((d) => (
                  <option key={d.id} value={d.id}>{roomName(d)}</option>
                ))}
              </select>
            </label>
          )}
        </div>
      </section>

      {anyList && (
        <section className="home-section" data-reveal aria-labelledby="home-list-title">
          <div className="shopping-list__head">
            <div>
              <h2 id="home-list-title">Shopping list for the whole home</h2>
              <p>Every room's latest recommendations, with real retailer prices.</p>
            </div>
            <button type="button" className="button-secondary" onClick={exportList}>
              <Icon name="download" size={16} />
              CSV
            </button>
          </div>
          <div className="table-scroll">
            <table className="shopping-table">
              <thead>
                <tr><th scope="col">Item</th><th scope="col" className="num-col">Price</th><th scope="col">Buy</th></tr>
              </thead>
              {home.rooms.filter((r) => lists[r.id]).map((room) => (
                <tbody key={room.id}>
                  <tr className="shopping-table__group"><th colSpan={3} scope="rowgroup">{roomName(room)}</th></tr>
                  {lists[room.id].items.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <span className="shopping-table__name">{item.catalog_item.name}</span>
                        <span className="shopping-table__cat">{item.catalog_item.category}</span>
                      </td>
                      <td className="num-col num">{formatMoney(home.currency, item.catalog_item.price)}</td>
                      <td>
                        {item.catalog_item.product_url ? (
                          <a href={item.catalog_item.product_url} target="_blank" rel="noopener noreferrer">
                            Retailer <Icon name="external" size={14} />
                            <span className="visually-hidden">(opens in a new tab)</span>
                          </a>
                        ) : "No link"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              ))}
              <tfoot>
                <tr><th scope="row">Total</th><td className="num-col num">{formatMoney(home.currency, home.total_spend)}</td><td /></tr>
              </tfoot>
            </table>
          </div>
        </section>
      )}

      <ConfirmDialog
        open={confirmDelete}
        title="Delete this home?"
        message={`"${home.name}" will be deleted. Its rooms stay in your designs as standalone designs.`}
        confirmLabel="Delete home"
        onConfirm={deleteHome}
        onCancel={() => setConfirmDelete(false)}
      />
    </div>
  );
}
