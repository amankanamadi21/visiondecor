import { useState, type MouseEvent as ReactMouseEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { Icon } from "./Icon";
import { useToast } from "./Toast";

type Theme = "light" | "dark";

function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(currentTheme);

  function toggle(e: ReactMouseEvent<HTMLButtonElement>) {
    const next: Theme = theme === "dark" ? "light" : "dark";
    const apply = () => {
      document.documentElement.dataset.theme = next;
      document.querySelector('meta[name="theme-color"]')?.setAttribute("content", next === "dark" ? "#1a1816" : "#f6f2ec");
      setTheme(next);
    };
    try {
      localStorage.setItem("vd-theme", next);
    } catch {
      // Private mode or blocked storage: the choice still applies to this visit.
    }
    // The new theme spreads out from the toggle as a circle (View Transitions
    // API); browsers without it, and reduced motion, just switch instantly.
    const doc = document as Document & { startViewTransition?: (cb: () => void) => unknown };
    if (!doc.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches) return apply();
    const r = e.currentTarget.getBoundingClientRect();
    document.documentElement.style.setProperty("--vt-x", `${r.left + r.width / 2}px`);
    document.documentElement.style.setProperty("--vt-y", `${r.top + r.height / 2}px`);
    doc.startViewTransition(apply);
  }

  return (
    <button
      type="button"
      className="icon-button theme-toggle"
      onClick={toggle}
      aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
      title={theme === "dark" ? "Light theme" : "Dark theme"}
    >
      <Icon key={theme} name={theme === "dark" ? "sun" : "moon"} className="theme-toggle__icon" />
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
  const toast = useToast();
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
        <button type="button" className="icon-button" onClick={() => logout().catch(() => toast("Could not log out. Check your connection and try again.", "error"))} aria-label="Log out" title="Log out">
          <Icon name="logout" />
        </button>
      </div>
    </header>
  );
}
