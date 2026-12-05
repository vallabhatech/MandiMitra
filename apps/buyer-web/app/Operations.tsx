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
  const [events, setEvents] = useState<
    {
      resource: string;
      action: string;
      target_id: string;
      created_at: string;
    }[]
  >([]);
  useEffect(() => {
    api<Snapshot>("admin/operations")
      .then(setS)
      .catch(() => setError("Operations unavailable."));
  }, []);
  return (
    <section>
      <h2>Operations</h2>
      <details>
        <summary>Reference correction</summary>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            try {
              await api(
                "admin/references/" + f.get("kind") + "/" + f.get("id"),
                "PATCH",
                { name: f.get("name"), reason: f.get("reason") },
              );
              setError("Reference updated");
            } catch {
              setError("Reference correction failed");
            }
          }}
        >
          <label>
            Reference type
            <select name="kind">
              <option>markets</option>
              <option>commodities</option>
              <option>varieties</option>
            </select>
          </label>
          <label>
            Reference UUID
            <input name="id" required />
          </label>
          <label>
            Corrected name
            <input name="name" required />
          </label>
          <label>
            Reason
            <input name="reason" required />
          </label>
          <button type="submit">Record correction</button>
        </form>
      </details>
      <details
        onToggle={async (e) => {
          if (e.currentTarget.open)
            try {
              setEvents(await api("admin/audit"));
            } catch {
              setError("Audit history unavailable");
            }
        }}
      >
        <summary>Audit history</summary>
        <ul>
          {events.map((v, i) => (
            <li key={i}>
              {v.created_at} · {v.resource} · {v.action} · {v.target_id}
            </li>
          ))}
        </ul>
      </details>
      <output>{error}</output>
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
