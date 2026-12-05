import { useLanguage } from "../lib/language";
import type { Observation } from "../lib/api";
export function MarketHistory({ rows }: { rows: Observation[] }) {
  const { t, locale, setLocale } = useLanguage();

  const groups = new Map<string, Observation[]>();
  for (const r of rows) {
    const key = JSON.stringify([
      r.market.id,
      r.commodity.id,
      r.variety,
      r.grade,
      r.price_unit,
      r.currency,
      r.source,
    ]);
    groups.set(key, [...(groups.get(key) || []), r]);
  }
  return (
    <>
      {Array.from(groups.entries()).map(([key, group]) => {
        const points = group
          .filter((r) => r.modal_price !== null)
          .map((r) => ({
            day: Date.parse(r.observation_date),
            price: Number(r.modal_price),
            date: r.observation_date,
          }))
          .sort((a, b) => a.day - b.day);
        if (points.length < 2) return null;
        const low = Math.min(...points.map((p) => p.price)),
          high = Math.max(...points.map((p) => p.price)),
          start = points[0].day,
          end = points[points.length - 1].day;
        const row = group[0],
          unit = row.currency + "/" + row.price_unit;
        return (
          <figure key={key}>
            <figcaption>
              {row.commodity.name} · {row.market.name}{" "}
              {t("· Observed modal price (")} {unit})
            </figcaption>
            <svg
              viewBox="0 0 420 120"
              role="img"
              aria-label={points
                .map((p) => p.date + " " + p.price + " " + unit)
                .join(", ")}
            >
              {points.map((p, i) => (
                <circle
                  key={i}
                  cx={16 + (380 * (p.day - start)) / (end - start || 1)}
                  cy={90 - (68 * (p.price - low)) / (high - low || 1)}
                  r="4"
                  fill="#205a42"
                >
                  <title>
                    {p.date} · {p.price} {unit}
                  </title>
                </circle>
              ))}
            </svg>
            <small>
              {points[0].date} — {points[points.length - 1].date} · {low}–{high}{" "}
              {unit}
            </small>
          </figure>
        );
      })}
    </>
  );
}
