import { useEffect, useRef, useState } from "react";
import { useLanguage } from "../lib/language";
import { api, Ref } from "../lib/api";

type Intent = "prices" | "history" | "nearby" | "list" | "offers" | "help";
type Recognizer = {
  lang: string;
  start(): void;
  abort(): void;
  onresult:
    | ((e: {
        results: { [i: number]: { [j: number]: { transcript: string } } };
      }) => void)
    | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
};
type VoiceBrowser = Window & {
  SpeechRecognition?: new () => Recognizer;
  webkitSpeechRecognition?: new () => Recognizer;
};
const terms: Record<Intent, RegExp> = {
  prices: /price|भाव|ధర/i,
  history: /history|previous|पिछल|इतिहास|గత|చరిత్ర/i,
  nearby: /nearby|near me|आसपास|नज़दीक|దగ్గర|సమీప/i,
  list: /list produce|sell|बेचना|बेचें|అమ్మ|విక్రయ/i,
  offers: /offer|bid|बोली|प्रस्ताव|ఆఫర్|బిడ్/i,
  help: /help|सहायता|मदद|సహాయం/i,
};
const names: Record<Intent, string> = {
  prices: "Market prices",
  history: "Earlier observations",
  nearby: "Nearby markets",
  list: "Create a lot",
  offers: "Compare offers",
  help: "Privacy and support",
};
export function VoiceMitra({
  crops,
  markets,
  search,
  trade,
}: {
  crops: Ref[];
  markets: Ref[];
  search: (q: string) => void;
  trade: () => void;
}) {
  const { t, locale } = useLanguage(),
    [text, setText] = useState(""),
    [intent, setIntent] = useState<Intent>("prices"),
    [crop, setCrop] = useState(""),
    [market, setMarket] = useState(""),
    [date, setDate] = useState(""),
    [feedback, setFeedback] = useState(""),
    [listening, setListening] = useState(false);
  const active = useRef<Recognizer | null>(null);
  useEffect(
    () => () => {
      active.current?.abort();
    },
    [],
  );
  function parse(value: string) {
    setText(value);
    setIntent(
      (Object.keys(terms) as Intent[]).find(
        (k) => k !== "prices" && terms[k].test(value),
      ) || "prices",
    );
    const match = (rows: Ref[]) =>
      [...rows]
        .sort((a, b) => b.name.length - a.name.length)
        .find((r) =>
          value.toLocaleLowerCase().includes(r.name.toLocaleLowerCase()),
        )?.id || "";
    setCrop(match(crops));
    setMarket(match(markets));
    setDate(value.match(/\b\d{4}-\d{2}-\d{2}\b/)?.[0] || "");
  }
  function dictate() {
    const w = window as VoiceBrowser,
      Recognition = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Recognition) {
      setFeedback(t("Type your query below."));
      return;
    }
    const r = new Recognition();
    active.current = r;
    r.lang = locale + "-IN";
    r.onresult = (e) => parse(e.results[0][0].transcript);
    r.onerror = () => {
      setFeedback(t("Type your query below."));
      setListening(false);
    };
    r.onend = () => setListening(false);
    try {
      r.start();
      setListening(true);
    } catch {
      setFeedback(t("Type your query below."));
    }
  }
  async function confirm() {
    setFeedback("");
    if (intent === "list" || intent === "offers") {
      trade();
      return;
    }
    if (intent === "help") {
      setFeedback(
        t(
          "Choose a crop and mandi for prices. Open Trade to save a draft or compare bids.",
        ),
      );
      return;
    }
    if (intent === "nearby") {
      if (!navigator.geolocation) {
        setFeedback(t("Select a mandi manually."));
        return;
      }
      navigator.geolocation.getCurrentPosition(
        async (pos) => {
          try {
            const p = new URLSearchParams({
              latitude: pos.coords.latitude.toFixed(2),
              longitude: pos.coords.longitude.toFixed(2),
            });
            const rows = await api<(Ref & { km: number })[]>(
              "markets/nearby?" + p,
            );
            setFeedback(
              rows.length
                ? rows
                    .map((r) => r.name + " · " + r.km.toFixed(1) + " km")
                    .join(", ")
                : t("No mapped markets nearby."),
            );
          } catch {
            setFeedback(t("Select a mandi manually."));
          }
        },
        () => setFeedback(t("Select a mandi manually.")),
        { enableHighAccuracy: false, timeout: 6000 },
      );
      return;
    }
    const q = new URLSearchParams();
    if (crop) q.set("commodity_id", crop);
    if (market) q.set("market_id", market);
    if (date) {
      q.set("to", date);
      if (intent === "prices") q.set("from", date);
    }
    search(q.toString());
  }
  return (
    <details>
      <summary>Voice Mitra</summary>
      <p>
        {t(
          "Your device may send speech to its speech provider. You can type instead.",
        )}
      </p>
      <button onClick={dictate} disabled={listening}>
        {t("Dictate")}
      </button>
      <label>
        {t("Query")}
        <input value={text} onChange={(e) => parse(e.target.value)} />
      </label>
      <label>
        {t("Action")}
        <select
          value={intent}
          onChange={(e) => setIntent(e.target.value as Intent)}
        >
          {(Object.keys(names) as Intent[]).map((k) => (
            <option key={k} value={k}>
              {t(names[k])}
            </option>
          ))}
        </select>
      </label>
      {(intent === "history" || intent === "prices") && (
        <>
          <label>
            {t("Crop")}
            <select value={crop} onChange={(e) => setCrop(e.target.value)}>
              <option value="">{t("All")}</option>
              {crops.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("Mandi")}
            <select value={market} onChange={(e) => setMarket(e.target.value)}>
              <option value="">{t("All")}</option>
              {markets.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("To")}
            <input
              type="date"
              value={date}
              onChange={(e) => setDate(e.target.value)}
            />
          </label>
        </>
      )}
      {intent === "nearby" && (
        <p>
          {t(
            "Allow approximate location to search public markets within 50 km, or select a mandi manually.",
          )}
        </p>
      )}
      <button onClick={() => void confirm()}>{t("Confirm action")}</button>
      <output>{feedback}</output>
    </details>
  );
}
