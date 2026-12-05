import { useEffect, useState } from "react";
import { api } from "../lib/api";
type Snapshot = {
  open_reports: number;
  last_observation: string | null;
  failed_push: number;
  pending_push: number;
  feed_runs: { source: string; started_at: string; status: string }[];
};
export function Operations() {
  const [s, setS] = useState<Snapshot | null>(null),
    [error, setError] = useState("");
  useEffect(() => {
    api<Snapshot>("admin/operations")
      .then(setS)
      .catch(() => setError("Operations unavailable."));
  }, []);
  return (
    <section>
      <h2>Operations</h2>
      {s ? (
        <>
          <p>
            Open reports {s.open_reports} · Latest observation{" "}
            {s.last_observation || "Unavailable"} · Pending push{" "}
            {s.pending_push} · Failed deliveries {s.failed_push}
          </p>
          <ul>
            {s.feed_runs.map((r, i) => (
              <li key={i}>
                {r.started_at} · {r.source} · {r.status}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <output>{error || "Loading…"}</output>
      )}
    </section>
  );
}
