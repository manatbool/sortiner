// The API sends ISO strings in plant time, so reading the text keeps plant time on any device.
const WEEKDAYS = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];

export const clock = (iso) => iso.slice(11, 16);

export const clockWithSeconds = (iso) => iso.slice(11, 19);

export function day(iso) {
  const [year, month, date] = iso.slice(0, 10).split("-").map(Number);
  const weekday = WEEKDAYS[new Date(Date.UTC(year, month - 1, date)).getUTCDay()];
  return `${weekday} ${String(date).padStart(2, "0")} ${MONTHS[month - 1]} ${year}`;
}
