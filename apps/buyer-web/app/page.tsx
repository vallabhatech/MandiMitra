"use client";
import { numberFor, dateFor } from "../lib/format";
import { useLanguage } from "../lib/language";
import { FormEvent, useEffect, useState } from "react";
import { VoiceMitra } from "./VoiceMitra";
import { Operations } from "./Operations";
import { Privacy } from "./Privacy";
import { ListingPhotos } from "./ListingPhotos";
import { Outlook } from "./Outlook";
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
  const { t } = useLanguage();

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
  const { t } = useLanguage();

  return (
    <label>
      {label}
      <select name={name} required={!optional}>
        <option value="">{optional ? t("All") : t("Choose")}</option>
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
  const { t } = useLanguage();

  return (
    <label>
      {t("Unit")}{" "}
      <select name={name}>
        <option>kg</option>
        <option>quintal</option>
      </select>
    </label>
  );
}
export default function Home() {
  const { t, locale, setLocale } = useLanguage();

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
  const [factor, setFactor] = useState("");
  const [lastSearch, setLastSearch] = useState("");
  const [saved, setSaved] = useState<string[]>([]);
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
    if (session && auth) {
      const factors = await auth.auth.mfa.listFactors();
      if (factors.error) throw new Error("Cannot verify account factors");
      const totp = factors.data.totp[0];
      if (totp) {
        const assurance = await auth.auth.mfa.getAuthenticatorAssuranceLevel();
        if (assurance.data?.currentLevel !== "aal2") {
          setFactor(totp.id);
          setPanel("Account");
          setProfile(null);
          return;
        }
      }
    }
    setFactor("");
    const who = session ? await api<Profile>("me") : null;
    setProfile(who);
    const stored = session
      ? localStorage.getItem("mandi-searches-" + session.user.id)
      : null;
    setSaved(stored ? JSON.parse(stored) : []);

    const linkedOffer = new URLSearchParams(window.location.search).get(
      "offer",
    );
    if (linkedOffer && !who) {
      setPanel("Account");
    }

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
    if (linkedOffer && who) {
      const b = await api<Offer>("bids/" + encodeURIComponent(linkedOffer));
      setPanel("Trade");
      setOffers([b]);
      window.history.replaceState(null, "", window.location.pathname);
    }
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
      <h1>{t(panel)}</h1>
      <label>
        English / తెలుగు / हिन्दी
        <select
          value={locale}
          onChange={(e) => setLocale(e.target.value as "en" | "te" | "hi")}
        >
          <option value="en">English</option>
          <option value="te">తెలుగు</option>
          <option value="hi">हिन्दी</option>
        </select>
      </label>
      <nav aria-label={t("Workspace")}>
        {(["Market prices", "Trade", "Messages", "Account"] as Panel[]).map(
          (p) => (
            <button
              key={t(p)}
              aria-current={panel === p ? "page" : undefined}
              onClick={() => navigate(p)}
            >
              {t(p)}
            </button>
          ),
        )}
      </nav>
      <VoiceMitra
        crops={crops}
        markets={markets}
        trade={() => navigate("Trade")}
        search={(q) => {
          setPanel("Market prices");
          setPriceQuery(q);
          void run(() => loadPrices(q));
        }}
      />
      <output aria-live="polite">{t(status)}</output>
      {error && (
        <p className="error" role="alert">
          {t(error)}{" "}
          <button
            onClick={() =>
              void run(async () => {
                await refresh();
                await loadPrices(priceQuery);
              })
            }
          >
            {t("Retry")}{" "}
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
              label={t("Crop")}
              rows={crops}
              optional
            />
            <References
              name="market_id"
              label={t("Mandi")}
              rows={markets}
              optional
            />
            <Input name="state" label={t("State")} required={false} />
            <Input name="district" label={t("District")} required={false} />
            <Input name="variety" label={t("Variety")} required={false} />
            <Input name="grade" label={t("Grade")} required={false} />
            <Input name="from" label={t("From")} type="date" required={false} />
            <Input name="to" label={t("To")} type="date" required={false} />
            <button type="submit">{t("Find observed prices")} </button>
          </form>
          {!status && !prices.length && (
            <p>{t("No observations match these filters.")} </p>
          )}
          {prices.map((p) => (
            <article key={p.observation_id}>
              <h3>
                {p.commodity.name} · {p.market.name}
              </h3>
              <p>
                {dateFor(locale, p.observation_date)} ·{" "}
                {p.variety || "Variety unavailable"} ·{" "}
                {p.grade || "Grade unavailable"}
              </p>
              <strong>
                {t("Observed modal price")}{" "}
                {p.modal_price === null
                  ? t("Unavailable")
                  : numberFor(locale, p.modal_price)}{" "}
                {p.currency}/{p.price_unit}
              </strong>
              <p>
                {t("Minimum")}{" "}
                {p.min_price === null
                  ? t("Unavailable")
                  : numberFor(locale, p.min_price)}{" "}
                {t("· Maximum")}{" "}
                {p.max_price === null
                  ? t("Unavailable")
                  : numberFor(locale, p.max_price)}
              </p>
              <small>
                {p.source} · {t(p.freshness)} {t("· Retrieved")}{" "}
                {dateFor(locale, p.retrieved_at)}
              </small>
              <Outlook row={p} markets={markets} />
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
              {t("Earlier observations")}{" "}
            </button>
          )}
          <MarketHistory rows={prices} />
        </>
      )}
      {factor && panel === "Account" && (
        <form
          onSubmit={(e) => {
            const d = values(e);
            void run(async () => {
              const r = await auth!.auth.mfa.challengeAndVerify({
                factorId: factor,
                code: d.code,
              });
              if (r.error) throw new Error("Verification failed");
              await refresh();
            });
          }}
        >
          <Input name="code" label="Authenticator code" />
          <button type="submit">Verify sign-in</button>
        </form>
      )}
      {!factor &&
        panel === "Account" &&
        (!profile ? (
          <form onSubmit={authForm}>
            <Input name="email" label={t("Email")} type="email" />
            <Input
              name="password"
              label={t("Password")}
              type="password"
              required={false}
            />
            <button type="submit" value="login">
              {t("Sign in")}{" "}
            </button>
            <button value="register">{t("Register")} </button>
            <button value="recover">{t("Recover account")} </button>
          </form>
        ) : (
          <>
            <p>
              {t("Account role ·")} {profile.role}
            </p>
            {profile.role === "member" && (
              <form
                onSubmit={(e) => {
                  const d = values(e);
                  void run(() => mutate("me/enroll", d));
                }}
              >
                <label>
                  {t("Choose your role")}{" "}
                  <select name="role">
                    <option value="farmer">{t("farmer")}</option>
                    <option value="buyer">{t("buyer")}</option>
                  </select>
                </label>
                <button type="submit">{t("Confirm role")} </button>
              </form>
            )}
            <form
              onSubmit={(e) => {
                const d = values(e);
                void run(() => mutate("me", d, "PATCH"));
              }}
            >
              <Input name="display_name" label={t("Display name")} />
              <Input name="district" label={t("District")} />
              <button type="submit">{t("Save profile")} </button>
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
              <Input
                name="password"
                label={t("New password")}
                type="password"
              />
              <button type="submit">{t("Update password")} </button>
            </form>
            <button
              onClick={() =>
                void run(async () => {
                  await auth?.auth.signOut();
                  await refresh();
                })
              }
            >
              {t("Sign out")}{" "}
            </button>
            <form
              onSubmit={(e) => {
                const d = values(e);
                void run(async () => {
                  await mutate("me/language", d, "PUT");
                  setLocale(d.language as "te" | "hi" | "en");
                });
              }}
            >
              <label>
                {t("Preferred language")}{" "}
                <select name="language" defaultValue={profile.language}>
                  <option value="en">English</option>
                  <option value="te">తెలుగు</option>
                  <option value="hi">हिन्दी</option>
                </select>
              </label>
              <button type="submit">{t("Save preference")} </button>
            </form>
            <details>
              <summary>{t("Privacy and support")}</summary>
              <button
                onClick={() =>
                  void run(async () => {
                    const data = await api("me/export");
                    const u = URL.createObjectURL(
                      new Blob([JSON.stringify(data, null, 2)], {
                        type: "application/json",
                      }),
                    );
                    const a = document.createElement("a");
                    a.href = u;
                    a.download = "mandimitra-account.json";
                    a.click();
                    setTimeout(() => URL.revokeObjectURL(u), 1000);
                  })
                }
              >
                Export my data
              </button>
              <form
                onSubmit={(e) => {
                  const d = values(e);
                  if (confirm(t("Confirm this action?")))
                    void run(async () => {
                      await mutate("me/requests/" + d.kind, {
                        resolution: d.reason,
                      });
                      window.alert("Request recorded for review");
                    });
                }}
              >
                <label>
                  Account request
                  <select name="kind">
                    <option value="deletion">Deletion request</option>
                    <option value="appeal">Appeal</option>
                  </select>
                </label>
                <Input name="reason" label={t("Decision and reason")} />
                <button type="submit">Submit request</button>
              </form>
            </details>
            <h2>{t("Notifications")} </h2>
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
                  {t("Open offer")}{" "}
                </button>{" "}
                {!n.read_at && (
                  <button
                    onClick={() =>
                      void run(() => mutate("notifications/" + n.id + "/read"))
                    }
                  >
                    {t("Mark read")}{" "}
                  </button>
                )}
              </article>
            ))}
            {profile.role === "admin" && (
              <>
                <Operations />
                <h2>{t("Report queue")} </h2>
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
                        <Input
                          name="resolution"
                          label={t("Decision and reason")}
                        />
                        <button type="submit">{t("Resolve")} </button>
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
              setLastSearch(q.toString());
              void run(async () =>
                setLots((await api<{ data: Lot[] }>("listings?" + q)).data),
              );
            }}
          >
            <References
              name="commodity_id"
              label={t("Crop")}
              rows={crops}
              optional
            />
            <Input
              name="location"
              label={t("District or location")}
              required={false}
            />
            <Input
              name="available_by"
              label={t("Available by")}
              type="date"
              required={false}
            />
            <Input
              name="min_quantity"
              label={t("Minimum quantity")}
              type="number"
              required={false}
            />
            <Unit name="quantity_unit" />
            <button type="submit">{t("Find lots")} </button>
          </form>
          {profile?.role === "buyer" && (
            <div className="actions">
              {lastSearch && (
                <button
                  onClick={() =>
                    void run(async () => {
                      const uid = (await auth!.auth.getSession()).data.session
                        ?.user.id;
                      if (!uid) return;
                      const list = [...new Set([...saved, lastSearch])].slice(
                        -20,
                      );
                      localStorage.setItem(
                        "mandi-searches-" + uid,
                        JSON.stringify(list),
                      );
                      setSaved(list);
                    })
                  }
                >
                  {t("Save search")}
                </button>
              )}
              {saved.map((q) => (
                <button
                  key={q}
                  onClick={() =>
                    void run(async () => {
                      setLots(
                        (await api<{ data: Lot[] }>("listings?" + q)).data,
                      );
                      setLastSearch(q);
                    })
                  }
                >
                  {t("Saved search")} ·{" "}
                  {Array.from(new URLSearchParams(q).values()).join(" · ")}
                </button>
              ))}
            </div>
          )}
          {profile?.role === "farmer" && (
            <details>
              <summary>{t("Create a lot")} </summary>
              <form
                onSubmit={(e) => {
                  const d = values(e);
                  void run(() => mutate("listings", d));
                }}
              >
                <References
                  name="commodity_id"
                  label={t("Crop")}
                  rows={crops}
                />
                <Input name="quantity" label={t("Quantity")} type="number" />
                <Unit name="quantity_unit" />
                <Input
                  name="quality_notes"
                  label={t("Quality notes")}
                  required={false}
                />
                <Input
                  name="public_location_label"
                  label={t("Public location")}
                />
                <Input
                  name="availability_from"
                  label={t("Available from")}
                  type="date"
                />
                <button type="submit">{t("Save draft")} </button>
              </form>
            </details>
          )}
          <h2>{t("Published lots")} </h2>
          {!lots.length && <p>{t("No published lots match.")} </p>}
          {lots.map((l) => (
            <article key={l.id}>
              <h3>
                {crop(l.commodity_id)} · {numberFor(locale, l.quantity)}{" "}
                {l.quantity_unit}
              </h3>
              <p>
                {l.public_location_label} {t("· Available")}{" "}
                {dateFor(locale, l.availability_from)} · {l.quality_notes}
              </p>
              <ListingPhotos id={l.id} />
              {profile?.role === "buyer" && (
                <button onClick={() => setSelected(l)}>
                  {t("Prepare bid")}{" "}
                </button>
              )}
              {profile && (
                <button
                  onClick={() => {
                    const category = prompt(t("Reason for reporting this lot"));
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
                  {t("Report lot")}{" "}
                </button>
              )}
            </article>
          ))}
          {profile?.role === "buyer" && selected && (
            <form
              onSubmit={(e) => {
                const d = values(e);
                if (confirm(t("Submit this offer for the full lot?")))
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
                {t("Bid for")} {numberFor(locale, selected.quantity)}{" "}
                {selected.quantity_unit}
              </h2>
              <Input
                name="offered_price"
                label={"INR per " + selected.quantity_unit}
                type="number"
              />
              <Input
                name="validity_until"
                label={t("Valid until")}
                type="datetime-local"
              />
              <Input name="terms" label={t("Offer terms")} />
              <Input
                name="transport_cost"
                label={t("Known transport cost (INR)")}
                type="number"
                required={false}
              />
              <Input
                name="handling_cost"
                label={t("Known handling cost (INR)")}
                type="number"
                required={false}
              />
              <button type="submit">{t("Review and submit")} </button>
            </form>
          )}
          {mine.length > 0 && <h2>{t("My lots")} </h2>}
          {mine.map((l) => (
            <article key={l.id}>
              <h3>
                {crop(l.commodity_id)} · {t(l.status)}
              </h3>
              <p>
                {numberFor(locale, l.quantity)} {l.quantity_unit} ·{" "}
                {l.public_location_label}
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
                    {t("Edit notes")}{" "}
                  </button>
                )}
                {l.status === "draft" && (
                  <label>
                    {t("Add photo")}{" "}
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
                    key={t(a)}
                    onClick={() => {
                      if (confirm(t(a) + " · " + t("Confirm this action?")))
                        void run(() => mutate("listings/" + l.id + "/" + a));
                    }}
                  >
                    {t(a)}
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
                  {t("Compare offers")}{" "}
                </button>
              </div>
            </article>
          ))}
          {offers.length > 0 && <h2>{t("Offers")} </h2>}
          {offers.map((o) => (
            <article key={o.id}>
              <h3>
                {numberFor(locale, o.offered_price)} INR/{o.price_unit} ·{" "}
                {t(o.status)}
              </h3>
              <p>
                {numberFor(locale, o.quantity)} {o.quantity_unit} · {o.terms}{" "}
                {t("· Valid until")} {dateFor(locale, o.validity_until)}
              </p>
              {o.estimated_net !== undefined && (
                <p>
                  {t("Estimated net ₹")} {numberFor(locale, o.estimated_net)}{" "}
                  {t("· Unknown costs excluded:")}{" "}
                  {o.excluded_unknown_costs?.join(", ") || "none declared"}
                </p>
              )}
              {o.buyer_verification && (
                <p>
                  {t("Checked:")} {o.buyer_verification.check_label} ·{" "}
                  {o.buyer_verification.reviewer_label} ·{" "}
                  {o.buyer_verification.reviewed_at}
                </p>
              )}
              {profile?.role === "buyer" && o.status === "active" && (
                <button
                  onClick={() => {
                    const offered_price = prompt(
                      "Revised price in INR per " + o.price_unit,
                      String(o.offered_price),
                    );
                    if (offered_price)
                      void run(() =>
                        mutate(
                          "bids/" + o.id,
                          {
                            offered_price,
                            price_unit: o.price_unit,
                            currency: "INR",
                            quantity: o.quantity,
                            quantity_unit: o.quantity_unit,
                            terms: o.terms,
                            validity_until: o.validity_until,
                            transport_cost: o.transport_cost,
                            handling_cost: o.handling_cost,
                          },
                          "PATCH",
                        ),
                      );
                  }}
                >
                  {t("Revise price")}{" "}
                </button>
              )}
              {o.status === "active" &&
                (profile?.role === "buyer"
                  ? ["withdraw"]
                  : ["accept", "decline"]
                ).map((a) => (
                  <button
                    key={t(a)}
                    onClick={() => {
                      if (confirm(t(a) + " · " + t("Confirm this action?")))
                        void run(() => mutate("bids/" + o.id + "/" + a));
                    }}
                  >
                    {t(a)}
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
              {t("Lot")} {c.listing_id}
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
                {t("Block participant")}{" "}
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
                      {t("Report")}{" "}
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
                <Input name="body" label={t("Message")} />
                <button type="submit">{t("Send")} </button>
              </form>
            </>
          )}
        </>
      )}
      <Privacy />
    </>
  );
}
