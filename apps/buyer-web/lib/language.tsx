"use client";
import { createContext, useContext, useEffect, useState } from "react";
import resources from "./translations.json";
export type Locale = "en" | "te" | "hi";
const dictionary: Record<string, { te: string; hi: string }> = resources;
const Context = createContext<{
  locale: Locale;
  setLocale: (value: Locale) => void;
  t: (text: string) => string;
} | null>(null);
export function useLanguage() {
  const value = useContext(Context);
  if (!value) throw new Error("Language provider missing");
  return value;
}
export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [locale, update] = useState<Locale>("en");
  const setLocale = (value: Locale) => {
    update(value);
    localStorage.setItem("mandi-language", value);
    document.documentElement.lang = value;
  };
  useEffect(() => {
    const value = localStorage.getItem("mandi-language");
    if (value === "te" || value === "hi") setLocale(value);
  }, []);
  return (
    <Context.Provider
      value={{
        locale,
        setLocale,
        t: (s) => (locale === "en" ? s : (dictionary[s]?.[locale] ?? s)),
      }}
    >
      {children}
    </Context.Provider>
  );
}
