import { createClient } from "@supabase/supabase-js";
const url = process.env.NEXT_PUBLIC_SUPABASE_URL,
  key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
export const auth = url && key ? createClient(url, key) : null;
export async function api<T>(
  path: string,
  method = "GET",
  data?: unknown,
  key?: string,
): Promise<T> {
  const token = (await auth?.auth.getSession())?.data.session?.access_token;
  const response = await fetch("/api/v1/" + path, {
    method,
    cache: "no-store",
    headers: {
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(data ? { "Content-Type": "application/json" } : {}),
      ...(key ? { "Idempotency-Key": key } : {}),
    },
    body: data ? JSON.stringify(data) : undefined,
  });
  const result = await response.json().catch(() => null);
  if (!response.ok)
    throw new Error(
      result?.error?.message || "Service unavailable. Try again.",
    );
  return result as T;
}
export interface Ref {
  id: string;
  name: string;
}
export interface Lot {
  id: string;
  commodity_id: string;
  quantity: string;
  quantity_unit: string;
  quality_notes: string;
  public_location_label: string;
  availability_from: string;
  status: string;
  version: number;
}
export interface Offer {
  id: string;
  listing_id: string;
  quantity: string;
  quantity_unit: string;
  offered_price: string;
  price_unit: string;
  terms: string;
  status: string;
  validity_until: string;
  estimated_net?: number;
  excluded_unknown_costs?: string[];
}
export interface Observation {
  observation_id: string;
  observation_date: string;
  market: Ref;
  commodity: Ref;
  variety: string | null;
  grade: string | null;
  min_price: string | null;
  modal_price: string | null;
  max_price: string | null;
  source: string;
  retrieved_at: string;
  freshness: string;
  price_unit: string;
  currency: string;
}
