import { useLanguage } from "../lib/language";
export function Privacy() {
  const { t, locale, setLocale } = useLanguage();

  const support = process.env.NEXT_PUBLIC_SUPPORT_EMAIL;
  return (
    <details>
      <summary>{t("Privacy and support")} </summary>
      <p>
        Your published lot shows the public district or market, quantity,
        availability, quality notes and photos you choose to share. Leave
        private contact details and pickup coordinates out of these fields.
      </p>
      <p>
        Account details, messages and offers are restricted to the relevant
        account or participants. Authorized moderators review reports. Use the
        report controls on a listing or message. The pilot operator must publish
        retention periods and an appeal route before collecting real-user data.
      </p>
      {support && (
        <p>
          {t("Account access, deletion and appeals:")}{" "}
          <a href={"mailto:" + support}>{support}</a>
        </p>
      )}
    </details>
  );
}
