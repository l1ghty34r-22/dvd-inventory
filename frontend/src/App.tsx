import type { MediaType } from "./api";
import { useAuth } from "./auth";
import { SiteHeader } from "./components/SiteHeader";
import { DashboardPage } from "./pages/DashboardPage";
import { DiscPage } from "./pages/DiscPage";
import { HomePage } from "./pages/HomePage";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { LoginPage } from "./pages/LoginPage";
import { PrivacyPage } from "./pages/PrivacyPage";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SignupPage } from "./pages/SignupPage";
import { TitlePage } from "./pages/TitlePage";
import { VerifyEmailPage } from "./pages/VerifyEmailPage";
import { HOME_TAB, Redirect, usePath } from "./router";

const TABS = {
  "/dashboard/explore": "explore",
  "/dashboard/collection": "collection",
  "/dashboard/profile": "profile",
} as const;

function Page({ path }: { path: string }) {
  const { user } = useAuth();

  // The home page is for visitors; once logged in, Explore is home.
  if (path === "/") return user ? <Redirect to={HOME_TAB} /> : <HomePage />;
  if (path === "/login") {
    if (user) return <Redirect to={HOME_TAB} />;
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
  if (path === "/signup") return user ? <Redirect to={HOME_TAB} /> : <SignupPage />;
  if (path === "/settings") return user ? <SettingsPage /> : <Redirect to="/login" />;
  if (path.startsWith("/dashboard")) {
    if (!user) return <Redirect to="/login" />;
    // A title's own page: /dashboard/title/movie/603 or /dashboard/title/tv/1396
    const title = path.match(/^\/dashboard\/title\/(movie|tv)\/(\d+)$/);
    if (title) {
      const [, mediaType, id] = title;
      return <TitlePage key={path} mediaType={mediaType as MediaType} tmdbId={Number(id)} />;
    }
    // A disc on your shelf: /dashboard/disc/42
    const disc = path.match(/^\/dashboard\/disc\/(\d+)$/);
    if (disc) return <DiscPage key={path} itemId={Number(disc[1])} />;
    const tab = TABS[path as keyof typeof TABS];
    return tab ? <DashboardPage tab={tab} /> : <Redirect to={HOME_TAB} />;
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
