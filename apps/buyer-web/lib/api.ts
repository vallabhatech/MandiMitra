import { createClient } from "@supabase/supabase-js";
const url = process.env.NEXT_PUBLIC_SUPABASE_URL,
  key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
export const auth = url && key ? createClient(url, key) : null;
const pendingKeys = new Map<string, string>();
export async function api<T>(
  path: string,
  method = "GET",
  data?: unknown,
  key?: string,
): Promise<T> {
  const session = (await auth?.auth.getSession())?.data.session;
  const token = session?.access_token;
  const body = data ? JSON.stringify(data) : undefined;
  const fingerprint = key
    ? JSON.stringify([session?.user.id, method, path, body])
    : "";
  if (key) {
    key = pendingKeys.get(fingerprint) || key;
    pendingKeys.set(fingerprint, key);
  }

  const response = await fetch("/api/v1/" + path, {
    method,
    cache: "no-store",
    headers: {
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(data ? { "Content-Type": "application/json" } : {}),
      ...(key ? { "Idempotency-Key": key } : {}),
    },
    body,
  });
  const result = await response.json().catch(() => null);
  if (
    key &&
    (response.ok ||
      (response.status >= 400 &&
        response.status < 500 &&
        response.status !== 429))
  )
    pendingKeys.delete(fingerprint);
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
  buyer_verification?: {
    check_label: string;
    reviewer_label: string;
    reviewed_at: string;
  };
  transport_cost?: string | null;
  handling_cost?: string | null;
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
  variety_id: string | null;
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
