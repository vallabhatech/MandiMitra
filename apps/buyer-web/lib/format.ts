import type { Locale } from "./language";
export function numberFor(locale: Locale, value: string | number) {
  return new Intl.NumberFormat(locale + "-IN", {
    maximumFractionDigits: 6,
  }).format(Number(value));
}
export function dateFor(locale: Locale, value: string) {
  const dayOnly = /^\d{4}-\d{2}-\d{2}$/.test(value);
  return new Intl.DateTimeFormat(locale + "-IN", {
    dateStyle: "medium",
    ...(dayOnly ? { timeZone: "UTC" } : { timeStyle: "short" }),
  }).format(new Date(value));
}
