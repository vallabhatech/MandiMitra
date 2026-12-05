import { useLanguage } from "../lib/language";
import { useState } from "react";
import { api } from "../lib/api";
export function ListingPhotos({ id }: { id: string }) {
  const { t, locale, setLocale } = useLanguage();

  const [photos, setPhotos] = useState<{ id: string }[]>([]),
    [message, setMessage] = useState("");
  return (
    <details
      onToggle={async (e) => {
        if (!e.currentTarget.open) return;
        setMessage("Loading…");
        try {
          const data = await api<{ id: string }[]>("listings/" + id + "/media");
          setPhotos(data);
          setMessage(data.length ? "" : "No photos added.");
        } catch {
          setMessage("Photos unavailable.");
        }
      }}
    >
      <summary>{t("Listing photos")} </summary>
      <output>{message}</output>
      {photos.map((p, i) => (
        <img
          key={p.id}
          src={"/api/v1/media/" + p.id}
          loading="lazy"
          width="180"
          alt={"Seller’s produce photo " + (i + 1)}
        />
      ))}
    </details>
  );
}
