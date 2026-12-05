"use client";
import { FormEvent, useEffect, useState } from "react";
import { MarketHistory } from "./MarketHistory";
import { api, auth, Ref, Observation, Lot, Offer } from "../lib/api";
type Panel = "Market prices" | "Trade" | "Messages" | "Account";
type Profile = {
  role: string;
  language: string;
  display_name: string;
  district: string;
};
type Chat = {
  id: string;
  listing_id: string;
  buyer_id: string;
  seller_id: string;
};
type Notice = {
  id: string;
  event: string;
  target_id: string;
  read_at: string | null;
};
function values(e: FormEvent<HTMLFormElement>) {
  e.preventDefault();
  return Object.fromEntries(new FormData(e.currentTarget)) as Record<
    string,
    string
  >;
}
function Input({
  name,
  label,
  type = "text",
  required = true,
}: {
  name: string;
  label: string;
  type?: string;
  required?: boolean;
}) {
  return (
    <label>
      {label}
      <input
        name={name}
        type={type}
        required={required}
        step={type === "number" ? "any" : undefined}
      />
    </label>
  );
}
function References({
  name,
  label,
  rows,
  optional = false,
}: {
  name: string;
  label: string;
  rows: Ref[];
  optional?: boolean;
}) {
  return (
    <label>
      {label}
      <select name={name} required={!optional}>
        <option value="">{optional ? "All" : "Choose"}</option>
        {rows.map((r) => (
          <option key={r.id} value={r.id}>
            {r.name}
          </option>
        ))}
      </select>
    </label>
  );
}
function Unit({ name }: { name: string }) {
  return (
    <label>
      Unit
      <select name={name}>
        <option>kg</option>
        <option>quintal</option>
      </select>
    </label>
  );
}
export default function Home() {
  const [panel, setPanel] = useState<Panel>("Market prices"),
    [status, setStatus] = useState("Loading…"),
    [error, setError] = useState(""),
    [profile, setProfile] = useState<Profile | null>(null);
  const [crops, setCrops] = useState<Ref[]>([]),
    [markets, setMarkets] = useState<Ref[]>([]),
    [prices, setPrices] = useState<Observation[]>([]),
    [lots, setLots] = useState<Lot[]>([]),
    [mine, setMine] = useState<Lot[]>([]),
    [offers, setOffers] = useState<Offer[]>([]),
    [selected, setSelected] = useState<Lot | null>(null);
  const [chats, setChats] = useState<Chat[]>([]),
    [chat, setChat] = useState(""),
    [messages, setMessages] = useState<{ id: string; body: string }[]>([]),
    [notices, setNotices] = useState<Notice[]>([]),
    [cases, setCases] = useState<
      {
        id: string;
        category: string;
        description: string;
        resolution: string | null;
      }[]
    >([]);
  const [priceQuery, setPriceQuery] = useState(""),
    [next, setNext] = useState<string | null>(null);
  async function run(fn: () => Promise<void>) {
    setError("");
    setStatus("Loading…");
    try {
      await fn();
      setStatus("");
    } catch (e) {
      setStatus("");
      setError(e instanceof Error ? e.message : "Request failed");
    }
  }
  async function loadPrices(q: string, append = false) {
    const page = await api<{
      data: Observation[];
      page: { next_cursor: string | null };
    }>("prices?" + q);
    setPrices((old) => (append ? [...old, ...page.data] : page.data));
    setNext(page.page.next_cursor);
  }
  async function refresh() {
    const session = (await auth?.auth.getSession())?.data.session;
    const who = session ? await api<Profile>("me") : null;
    setProfile(who);
    const [c, m, l] = await Promise.all([
      api<Ref[]>("commodities"),
      api<Ref[]>("markets"),
      api<{ data: Lot[] }>("listings"),
    ]);
    setCrops(c);
    setMarkets(m);
    setLots(l.data);
    setMine(who?.role === "farmer" ? await api<Lot[]>("me/listings") : []);
    setOffers(who?.role === "buyer" ? await api<Offer[]>("me/bids") : []);
    setChats(who ? await api<Chat[]>("conversations") : []);
    setNotices(who ? await api<Notice[]>("me/notifications") : []);
    setCases(who?.role === "admin" ? await api("admin/reports") : []);
  }
  useEffect(() => {
    void run(async () => {
      await refresh();
      await loadPrices("");
    });
  }, []);
  useEffect(() => {
    if (!chat || panel !== "Messages") return;
    let active = true;
    async function poll() {
      try {
        const rows = await api<{ id: string; body: string }[]>(
          "conversations/" + chat + "/messages",
        );
        if (active) setMessages(rows.reverse());
      } catch {
        if (active) setError("Message history unavailable. Retrying…");
      }
    }
    void poll();
    const timer = setInterval(poll, 5000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [chat, panel]);
  const crop = (id: string) => crops.find((c) => c.id === id)?.name || id;
  const navigate = (p: Panel) => {
    setSelected(null);
    setChat("");
    setMessages([]);
    setPanel(p);
    void run(refresh);
  };
  async function mutate(path: string, body?: unknown, method = "POST") {
    await api(path, method, body, crypto.randomUUID());
    setSelected(null);
    await refresh();
  }
  const authForm = (e: FormEvent<HTMLFormElement>) => {
    const d = values(e);
    const action = (
      (e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement
    ).value;
    void run(async () => {
      if (!auth)
        throw new Error("Sign-in needs a configured identity provider.");
      const res =
        action === "register"
          ? await auth.auth.signUp({ email: d.email, password: d.password })
          : action === "recover"
            ? await auth.auth.resetPasswordForEmail(d.email)
            : await auth.auth.signInWithPassword({
                email: d.email,
                password: d.password,
              });
      if (res.error) throw new Error("Account request could not be completed.");
      await refresh();
      if (action !== "login")
        window.alert("Check your email for the next step if eligible.");
    });
  };
  return (
    <>
      <h1>{panel}</h1>
      <nav aria-label="Workspace">
        {(["Market prices", "Trade", "Messages", "Account"] as Panel[]).map(
          (p) => (
            <button
              key={p}
              aria-current={panel === p ? "page" : undefined}
              onClick={() => navigate(p)}
            >
              {p}
            </button>
          ),
        )}
      </nav>
      <output aria-live="polite">{status}</output>
      {error && (
        <p className="error" role="alert">
          {error}{" "}
          <button
            onClick={() =>
              void run(async () => {
                await refresh();
                await loadPrices(priceQuery);
              })
            }
          >
            Retry
          </button>
        </p>
      )}
      {panel === "Market prices" && (
        <>
          <form
            onSubmit={(e) => {
              const q = new URLSearchParams(
                Object.entries(values(e)).filter(([, v]) => v),
              ).toString();
              setPriceQuery(q);
              void run(() => loadPrices(q));
            }}
          >
            <References
              name="commodity_id"
              label="Crop"
              rows={crops}
              optional
            />
            <References
              name="market_id"
              label="Mandi"
              rows={markets}
              optional
            />
            <Input name="from" label="From" type="date" required={false} />
            <Input name="to" label="To" type="date" required={false} />
            <button type="submit">Find observed prices</button>
          </form>
          {!status && !prices.length && (
            <p>No observations match these filters.</p>
          )}
          {prices.map((p) => (
            <article key={p.observation_id}>
              <h3>
                {p.commodity.name} · {p.market.name}
              </h3>
              <p>
                {p.observation_date} · {p.variety || "Variety unavailable"} ·{" "}
                {p.grade || "Grade unavailable"}
              </p>
              <strong>
                Observed modal price {p.modal_price ?? "unavailable"}{" "}
                {p.currency}/{p.price_unit}
              </strong>
              <p>
                Minimum {p.min_price ?? "unavailable"} · Maximum{" "}
                {p.max_price ?? "unavailable"}
              </p>
              <small>
                {p.source} · {p.freshness} · Retrieved {p.retrieved_at}
              </small>
            </article>
          ))}
          {next && (
            <button
              onClick={() =>
                void run(() =>
                  loadPrices(
                    priceQuery + "&cursor=" + encodeURIComponent(next),
                    true,
                  ),
                )
              }
            >
              Earlier observations
            </button>
          )}
          <MarketHistory rows={prices} />
          <p>Price outlook unavailable until a model passes evaluation.</p>
        </>
      )}
      {panel === "Account" &&
        (!profile ? (
          <form onSubmit={authForm}>
            <Input name="email" label="Email" type="email" />
            <Input
              name="password"
              label="Password"
              type="password"
              required={false}
            />
            <button type="submit" value="login">
              Sign in
            </button>
            <button value="register">Register</button>
            <button value="recover">Recover account</button>
          </form>
        ) : (
          <>
            <p>Account role · {profile.role}</p>
            {profile.role === "member" && (
              <form
                onSubmit={(e) => {
                  const d = values(e);
                  void run(() => mutate("me/enroll", d));
                }}
              >
                <label>
                  Choose your role
                  <select name="role">
                    <option>farmer</option>
                    <option>buyer</option>
                  </select>
                </label>
                <button type="submit">Confirm role</button>
              </form>
            )}
            <form
              onSubmit={(e) => {
                const d = values(e);
                void run(() => mutate("me", d, "PATCH"));
              }}
            >
              <Input name="display_name" label="Display name" />
              <Input name="district" label="District" />
              <button type="submit">Save profile</button>
            </form>
            <form
              onSubmit={(e) => {
                const d = values(e);
                void run(async () => {
                  const r = await auth!.auth.updateUser({
                    password: d.password,
                  });
                  if (r.error) throw new Error("Password update failed");
                  window.alert("Password updated");
                });
              }}
            >
              <Input name="password" label="New password" type="password" />
              <button type="submit">Update password</button>
            </form>
            <button
              onClick={() =>
                void run(async () => {
                  await auth?.auth.signOut();
                  await refresh();
                })
              }
            >
              Sign out
            </button>
            <form
              onSubmit={(e) => {
                const d = values(e);
                void run(() => mutate("me/language", d, "PUT"));
              }}
            >
              <label>
                Preferred language
                <select name="language" defaultValue={profile.language}>
                  <option value="en">English</option>
                  <option value="te">తెలుగు</option>
                  <option value="hi">हिन्दी</option>
                </select>
              </label>
              <button type="submit">Save preference</button>
            </form>
            <h2>Notifications</h2>
            {notices.map((n) => (
              <article key={n.id}>
                {n.event} · {n.target_id}{" "}
                <button
                  onClick={() =>
                    void run(async () => {
                      const b = await api<Offer>("bids/" + n.target_id);
                      setPanel("Trade");
                      setSelected(null);
                      setOffers([b]);
                    })
                  }
                >
                  Open offer
                </button>{" "}
                {!n.read_at && (
                  <button
                    onClick={() =>
                      void run(() => mutate("notifications/" + n.id + "/read"))
                    }
                  >
                    Mark read
                  </button>
                )}
              </article>
            ))}
            {profile.role === "admin" && (
              <>
                <h2>Report queue</h2>
                {cases.map((c) => (
                  <article key={c.id}>
                    {c.category} · {c.description}
                    {c.resolution || (
                      <form
                        onSubmit={(e) => {
                          const d = values(e);
                          void run(() =>
                            mutate("admin/reports/" + c.id + "/resolve", d),
                          );
                        }}
                      >
                        <Input name="resolution" label="Decision and reason" />
                        <button type="submit">Resolve</button>
                      </form>
                    )}
                  </article>
                ))}
              </>
            )}
          </>
        ))}
      {panel === "Trade" && (
        <>
          <form
            onSubmit={(e) => {
              const q = new URLSearchParams(
                Object.entries(values(e)).filter(([, v]) => v),
              );
              void run(async () =>
                setLots((await api<{ data: Lot[] }>("listings?" + q)).data),
              );
            }}
          >
            <References
              name="commodity_id"
              label="Crop"
              rows={crops}
              optional
            />
            <Input
              name="location"
              label="District or location"
              required={false}
            />
            <Input
              name="available_by"
              label="Available by"
              type="date"
              required={false}
            />
            <Input
              name="min_quantity"
              label="Minimum quantity"
              type="number"
              required={false}
            />
            <Unit name="quantity_unit" />
            <button type="submit">Find lots</button>
          </form>
          {profile?.role === "farmer" && (
            <details>
              <summary>Create a lot</summary>
              <form
                onSubmit={(e) => {
                  const d = values(e);
                  void run(() => mutate("listings", d));
                }}
              >
                <References name="commodity_id" label="Crop" rows={crops} />
                <Input name="quantity" label="Quantity" type="number" />
                <Unit name="quantity_unit" />
                <Input
                  name="quality_notes"
                  label="Quality notes"
                  required={false}
                />
                <Input name="public_location_label" label="Public location" />
                <Input
                  name="availability_from"
                  label="Available from"
                  type="date"
                />
                <button type="submit">Save draft</button>
              </form>
            </details>
          )}
          <h2>Published lots</h2>
          {!lots.length && <p>No published lots match.</p>}
          {lots.map((l) => (
            <article key={l.id}>
              <h3>
                {crop(l.commodity_id)} · {l.quantity} {l.quantity_unit}
              </h3>
              <p>
                {l.public_location_label} · Available {l.availability_from} ·{" "}
                {l.quality_notes}
              </p>
              {profile?.role === "buyer" && (
                <button onClick={() => setSelected(l)}>Prepare bid</button>
              )}
              {profile && (
                <button
                  onClick={() => {
                    const category = prompt("Reason for reporting this lot");
                    if (category)
                      void run(() =>
                        mutate("reports", {
                          target_id: l.id,
                          target_type: "listing",
                          category,
                        }),
                      );
                  }}
                >
                  Report lot
                </button>
              )}
            </article>
          ))}
          {profile?.role === "buyer" && selected && (
            <form
              onSubmit={(e) => {
                const d = values(e);
                if (confirm("Submit this offer for the full lot?"))
                  void run(() =>
                    mutate("listings/" + selected.id + "/bids", {
                      ...d,
                      transport_cost: d.transport_cost || null,
                      handling_cost: d.handling_cost || null,
                      quantity: selected.quantity,
                      quantity_unit: selected.quantity_unit,
                      price_unit: selected.quantity_unit,
                      currency: "INR",
                      validity_until: new Date(d.validity_until).toISOString(),
                    }),
                  );
              }}
            >
              <h2>
                Bid for {selected.quantity} {selected.quantity_unit}
              </h2>
              <Input
                name="offered_price"
                label={"INR per " + selected.quantity_unit}
                type="number"
              />
              <Input
                name="validity_until"
                label="Valid until"
                type="datetime-local"
              />
              <Input name="terms" label="Offer terms" />
              <Input
                name="transport_cost"
                label="Known transport cost (INR)"
                type="number"
                required={false}
              />
              <Input
                name="handling_cost"
                label="Known handling cost (INR)"
                type="number"
                required={false}
              />
              <button type="submit">Review and submit</button>
            </form>
          )}
          {mine.length > 0 && <h2>My lots</h2>}
          {mine.map((l) => (
            <article key={l.id}>
              <h3>
                {crop(l.commodity_id)} · {l.status}
              </h3>
              <p>
                {l.quantity} {l.quantity_unit} · {l.public_location_label}
              </p>
              <div className="actions">
                {["draft", "published", "paused"].includes(l.status) && (
                  <button
                    onClick={() => {
                      const notes = prompt(
                        "Update quality notes",
                        l.quality_notes,
                      );
                      if (notes !== null)
                        void run(() =>
                          mutate(
                            "listings/" + l.id,
                            {
                              commodity_id: l.commodity_id,
                              quantity: l.quantity,
                              quantity_unit: l.quantity_unit,
                              quality_notes: notes,
                              public_location_label: l.public_location_label,
                              availability_from: l.availability_from,
                              version: l.version,
                              ...("market_id" in l
                                ? { market_id: l.market_id }
                                : {}),
                              ...("variety_id" in l
                                ? { variety_id: l.variety_id }
                                : {}),
                            },
                            "PATCH",
                          ),
                        );
                    }}
                  >
                    Edit notes
                  </button>
                )}
                {l.status === "draft" && (
                  <label>
                    Add photo
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file)
                          void run(async () => {
                            const token = (await auth?.auth.getSession())?.data
                              .session?.access_token;
                            const response = await fetch(
                              "/api/v1/listings/" + l.id + "/media",
                              {
                                method: "POST",
                                headers: { Authorization: "Bearer " + token },
                                body: file,
                              },
                            );
                            if (!response.ok)
                              throw new Error(
                                "Photo upload failed. Your draft is saved.",
                              );
                            window.alert("Photo saved");
                          });
                      }}
                    />
                  </label>
                )}
                {(l.status === "draft" || l.status === "paused"
                  ? ["publish", "close"]
                  : l.status === "published"
                    ? ["pause", "close"]
                    : l.status === "awarded"
                      ? ["close"]
                      : []
                ).map((a) => (
                  <button
                    key={a}
                    onClick={() => {
                      if (confirm(a + " this lot?"))
                        void run(() => mutate("listings/" + l.id + "/" + a));
                    }}
                  >
                    {a}
                  </button>
                ))}
                <button
                  onClick={() =>
                    void run(async () =>
                      setOffers(
                        await api("listings/" + l.id + "/offer-comparison"),
                      ),
                    )
                  }
                >
                  Compare offers
                </button>
              </div>
            </article>
          ))}
          {offers.length > 0 && <h2>Offers</h2>}
          {offers.map((o) => (
            <article key={o.id}>
              <h3>
                {o.offered_price} INR/{o.price_unit} · {o.status}
              </h3>
              <p>
                {o.quantity} {o.quantity_unit} · {o.terms} · Valid until{" "}
                {o.validity_until}
              </p>
              {o.estimated_net !== undefined && (
                <p>
                  Estimated net ₹{o.estimated_net} · Unknown costs excluded:{" "}
                  {o.excluded_unknown_costs?.join(", ") || "none declared"}
                </p>
              )}
              {o.status === "active" &&
                (profile?.role === "buyer"
                  ? ["withdraw"]
                  : ["accept", "decline"]
                ).map((a) => (
                  <button
                    key={a}
                    onClick={() => {
                      if (confirm(a + " offer?"))
                        void run(() => mutate("bids/" + o.id + "/" + a));
                    }}
                  >
                    {a}
                  </button>
                ))}
            </article>
          ))}
        </>
      )}
      {panel === "Messages" && (
        <>
          {!chats.length && (
            <p>
              {profile
                ? "No listing conversations yet."
                : "Sign in to view your conversations."}
            </p>
          )}
          {chats.map((c) => (
            <button
              key={c.id}
              onClick={() => {
                setMessages([]);
                setChat(c.id);
              }}
            >
              Lot {c.listing_id}
            </button>
          ))}
          {chat && (
            <>
              <button
                onClick={() => {
                  const c = chats.find((c) => c.id === chat);
                  if (c && confirm("Block messages from this participant?"))
                    void run(() =>
                      mutate(
                        "blocks/" +
                          (profile?.role === "buyer"
                            ? c.seller_id
                            : c.buyer_id),
                        undefined,
                        "PUT",
                      ),
                    );
                }}
              >
                Block participant
              </button>
              <ul>
                {messages.map((m) => (
                  <li key={m.id}>
                    {m.body}{" "}
                    <button
                      onClick={() => {
                        const category = prompt(
                          "Reason for reporting this message",
                        );
                        if (category)
                          void run(() =>
                            mutate("reports", {
                              target_type: "message",
                              target_id: m.id,
                              category,
                            }),
                          );
                      }}
                    >
                      Report
                    </button>
                  </li>
                ))}
              </ul>
              <form
                onSubmit={(e) => {
                  const form = e.currentTarget;
                  const d = values(e);
                  void run(async () => {
                    await api(
                      "conversations/" + chat + "/messages",
                      "POST",
                      d,
                      crypto.randomUUID(),
                    );
                    form.reset();
                    setMessages(
                      (
                        await api<{ id: string; body: string }[]>(
                          "conversations/" + chat + "/messages",
                        )
                      ).reverse(),
                    );
                  });
                }}
              >
                <Input name="body" label="Message" />
                <button type="submit">Send</button>
              </form>
            </>
          )}
        </>
      )}
    </>
  );
}
