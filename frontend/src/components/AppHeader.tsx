import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export function AppHeader() {
  const { user, logout } = useAuth();
  if (!user) return null;

  return (
    <header className="app-header">
      <Link to="/dashboard" className="app-header__brand">
        VisionDecor
      </Link>
      <div className="app-header__user">
        <span>{user.name}</span>
        <button type="button" className="button-secondary" onClick={() => logout()}>
          Log out
        </button>
      </div>
    </header>
  );
}
