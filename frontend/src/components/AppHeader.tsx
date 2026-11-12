import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { Icon } from "./Icon";

type Theme = "light" | "dark";

function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(currentTheme);

  function toggle() {
    const next: Theme = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("vd-theme", next);
    } catch {
      // Private mode or blocked storage: the choice still applies to this visit.
    }
    setTheme(next);
  }

  return (
    <button
      type="button"
      className="icon-button"
      onClick={toggle}
      aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
      title={theme === "dark" ? "Light theme" : "Dark theme"}
    >
      <Icon name={theme === "dark" ? "sun" : "moon"} />
    </button>
  );
}

export function BrandLink({ to }: { to: string }) {
  return (
    <Link to={to} className="app-header__brand">
      <span className="mark" aria-hidden="true">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
          <path d="M5 5l7 14 7-14" />
        </svg>
      </span>
      VisionDecor
    </Link>
  );
}

export function AppHeader() {
  const { user, logout } = useAuth();
  const { pathname } = useLocation();
  if (!user) return null;

  return (
    <header className="app-header">
      <BrandLink to="/dashboard" />
      <nav className="app-header__nav" aria-label="Main">
        <Link to="/dashboard" className="app-header__link" aria-current={pathname === "/dashboard" ? "page" : undefined}>
          Designs
        </Link>
        <Link to="/designs/new" className="app-header__link" aria-current={pathname === "/designs/new" ? "page" : undefined}>
          New design
        </Link>
      </nav>
      <div className="app-header__user">
        <span className="app-header__name">{user.name}</span>
        <ThemeToggle />
        <button type="button" className="icon-button" onClick={() => logout()} aria-label="Log out" title="Log out">
          <Icon name="logout" />
        </button>
      </div>
    </header>
  );
}
