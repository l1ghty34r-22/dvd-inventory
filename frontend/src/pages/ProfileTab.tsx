import { useQuery } from "@tanstack/react-query";

import { api } from "../api";
import { useAuth } from "../auth";
import { Avatar } from "../components/Avatar";
import { StatTiles } from "../components/StatTiles";
import { Link } from "../router";

/** You, and the headline numbers of your collection. Kept deliberately simple. */
export function ProfileTab() {
  const { user } = useAuth();
  const profile = useQuery({ queryKey: ["inventory", "profile"], queryFn: api.profile });
  const stats = useQuery({ queryKey: ["inventory", "stats"], queryFn: api.stats });

  if (profile.isPending) return <p className="muted">Loading your profile…</p>;
  if (profile.isError) {
    return <p className="error">Could not load your profile: {profile.error.message}</p>;
  }

  const p = profile.data;
  const memberSince = new Date(p.member_since).toLocaleDateString(undefined, {
    month: "long",
    year: "numeric",
  });

  return (
    <>
      <div className="section-head">
        <div className="profile-id">
          {user && <Avatar user={user} className="avatar profile-avatar" />}
          <div>
            <h1>{p.email}</h1>
            <p className="muted">Collecting since {memberSince}</p>
            {user?.bio ? (
              <p className="profile-bio">{user.bio}</p>
            ) : (
              <Link to="/settings" className="text-button small-note">
                Add a bio and picture
              </Link>
            )}
          </div>
        </div>
      </div>

      <StatTiles
        tiles={[
          { label: "Discs", value: p.total_discs },
          { label: "Films", value: p.films },
          { label: "TV shows", value: p.tv_shows },
          { label: "Hours of film", value: Math.round(p.film_minutes / 60) },
          { label: "Added this month", value: stats.data?.added_this_month ?? "–" },
        ]}
      />

      {p.total_discs === 0 && (
        <section className="empty">
          <h2>Your numbers fill in as you add discs</h2>
          <p className="muted">Find films and TV shows you own on Explore and put them on your shelf.</p>
          <Link to="/dashboard/explore" className="button primary">
            Go to Explore
          </Link>
        </section>
      )}
    </>
  );
}
