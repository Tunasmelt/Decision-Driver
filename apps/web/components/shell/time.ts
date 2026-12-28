export const browserTimeZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;

/** Shows a UTC time in the person's time zone. */
export const showTime = (utc: string, timeZone: string) =>
  new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone }).format(new Date(utc));

/** Every time zone to choose from. Some browsers list only old names, so today's are added, and the saved one. */
export const timeZones = (saved: string) =>
  [...new Set([...Intl.supportedValuesOf("timeZone"), "Asia/Kolkata", "Europe/Berlin", "UTC", saved])].sort();
