import { useAuth } from "./auth";
import { SiteHeader } from "./components/SiteHeader";
import { DashboardPage } from "./pages/DashboardPage";
import { HomePage } from "./pages/HomePage";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { LoginPage } from "./pages/LoginPage";
import { PrivacyPage } from "./pages/PrivacyPage";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SignupPage } from "./pages/SignupPage";
import { VerifyEmailPage } from "./pages/VerifyEmailPage";
import { Redirect, usePath } from "./router";

const TABS = {
  "/dashboard/collection": "collection",
  "/dashboard/explore": "explore",
  "/dashboard/profile": "profile",
} as const;

function Page({ path }: { path: string }) {
  const { user } = useAuth();

  if (path === "/") return <HomePage />;
  if (path === "/login") {
    if (user) return <Redirect to="/dashboard/collection" />;
    // Old links to the sign-up form used /login?mode=register.
    if (new URLSearchParams(window.location.search).get("mode") === "register") {
      return <Redirect to="/signup" />;
    }
    return <LoginPage />;
  }
  if (path === "/privacy") return <PrivacyPage />;
  if (path === "/verify-email") return <VerifyEmailPage />;
  if (path === "/forgot-password") return <ForgotPasswordPage />;
  if (path === "/reset-password") return <ResetPasswordPage />;
  if (path === "/signup") return user ? <Redirect to="/dashboard/collection" /> : <SignupPage />;
  if (path === "/settings") return user ? <SettingsPage /> : <Redirect to="/login" />;
  if (path.startsWith("/dashboard")) {
    if (!user) return <Redirect to="/login" />;
    const tab = TABS[path as keyof typeof TABS];
    return tab ? <DashboardPage tab={tab} /> : <Redirect to="/dashboard/collection" />;
  }
  return <Redirect to="/" />;
}

export function App() {
  const { loading } = useAuth();
  const path = usePath();

  return (
    <div className="site">
      <SiteHeader path={path} />
      {loading ? <p className="muted center">Loading…</p> : <Page path={path} />}
    </div>
  );
}
