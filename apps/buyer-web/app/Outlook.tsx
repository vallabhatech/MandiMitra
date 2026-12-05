import { useLanguage } from "../lib/language";
import { useState } from "react";
import { api, Observation, Ref } from "../lib/api";
type Forecast = {
  target_date: string;
  estimate: string;
  lower_bound: string;
  upper_bound: string;
  currency: string;
  price_unit: string;
  model_name: string;
  model_version: string;
  generated_at: string;
  data_through_date: string;
  explanation: string;
  disclaimer: string;
};
export function Outlook({
  row,
  markets,
}: {
  row: Observation;
  markets: Ref[];
}) {
  const { t, locale, setLocale } = useLanguage();

  const [result, setResult] = useState<Forecast | null>(null),
    [state, setState] = useState(""),
    [comparison, setComparison] = useState<Observation[]>([]);
  async function outlook(horizon: string) {
    setState("Loading…");
    setResult(null);
    try {
      const params = new URLSearchParams({
        market_id: row.market.id,
        commodity_id: row.commodity.id,
        horizon_days: horizon,
        price_unit: row.price_unit,
      });
      if (row.variety_id) params.set("variety_id", row.variety_id);
      if (row.grade) params.set("grade", row.grade);
      const r = await api<{ data: Forecast | null; reason?: string }>(
        "forecasts?" + params,
      );
      setResult(r.data);
      setState(r.reason || "");
    } catch {
      setState("Price outlook unavailable. Try again.");
    }
  }
  return (
    <details>
      <summary>{t("Price outlook and market comparison")} </summary>
      <label>
        {t("Estimate horizon")}{" "}
        <select defaultValue="" onChange={(e) => void outlook(e.target.value)}>
          <option value="" disabled>
            {t("Choose days ahead")}{" "}
          </option>
          {[1, 3, 7].map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
      </label>
      <output>{state}</output>
      {result && (
        <p>
          {t("Estimated modal price on")} {result.target_date}:{" "}
          {result.estimate} {result.currency}/{result.price_unit}
          {t(", range")} {result.lower_bound}–{result.upper_bound}
          {t(". Data through")} {result.data_through_date}. {result.explanation}{" "}
          {result.disclaimer} {t("Model")} {result.model_name} ·{" "}
          {result.model_version} {t("· Generated")} {result.generated_at}
        </p>
      )}
      {row.variety_id && row.grade ? (
        <label>
          {t("Compare same grade, variety, date and unit")}{" "}
          <select
            defaultValue=""
            onChange={async (e) => {
              const other = e.target.value;
              setComparison([]);
              setState("Loading…");
              try {
                const q = new URLSearchParams({
                  commodity_id: row.commodity.id,
                  on: row.observation_date,
                  variety_id: row.variety_id!,
                  grade: row.grade!,
                  price_unit: row.price_unit,
                });
                q.append("market_id", row.market.id);
                q.append("market_id", other);
                const r = await api<
                  { market_id: string; observations: Observation[] }[]
                >("markets/compare?" + q);
                const rows =
                  r.find((x) => x.market_id === other)?.observations || [];
                setComparison(rows);
                setState(rows.length ? "" : "No compatible observation.");
              } catch {
                setState("Comparison unavailable.");
              }
            }}
          >
            <option value="" disabled>
              {t("Choose another mandi")}{" "}
            </option>
            {markets
              .filter((m) => m.id !== row.market.id)
              .map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
          </select>
        </label>
      ) : (
        <p>{t("Comparison needs a known variety and grade.")} </p>
      )}
      {comparison.map((p) => (
        <p key={p.observation_id}>
          {p.market.name} · {p.modal_price ?? "Unavailable"} {p.currency}/
          {p.price_unit} · {p.source} · {p.freshness}
        </p>
      ))}
    </details>
  );
}
