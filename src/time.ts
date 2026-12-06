/** The alarms and the clock's arithmetic: no device calls here (tools/DESIGN.md sections 5, 9, 10). */

/** An alarm as saved: [hour, minute, days, sound, on]. */
export type Alarm = { h: number; m: number; days: number; sound: number; on: boolean };

/** The four choices of days; `weekdays` are `getDay()` numbers, Sunday 0. */
export const DAYS = [
  { value: "DAILY", card: "DAILY", weekdays: [0, 1, 2, 3, 4, 5, 6] },
  { value: "MON-FRI", card: "MO-FR", weekdays: [1, 2, 3, 4, 5] },
  { value: "SAT-SUN", card: "SA-SU", weekdays: [0, 6] },
  { value: "ONCE", card: "ONCE", weekdays: [0, 1, 2, 3, 4, 5, 6] },
];
export const ONCE = 3;

export const DOW = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];

export const pad2 = (n: number) => (n < 10 ? `0${n}` : String(n));

/** The first moment after `now` that this alarm is due, in ms; 0 if none in the next 8 days (never happens). */
export function nextDue(a: Alarm, now: number): number {
  const d = new Date(now);
  const weekdays = DAYS[a.days]!.weekdays;
  for (let add = 0; add < 8; add++) {
    const at = new Date(d.getFullYear(), d.getMonth(), d.getDate() + add, a.h, a.m, 0, 0);
    if (at.getTime() > now && weekdays.includes(at.getDay())) return at.getTime();
  }
  return 0;
}

/** The hour as the clock shows it: 0..23, or 1..12 on a 12-hour clock. */
export const shownHour = (h: number, clock24: boolean) => (clock24 ? h : h % 12 || 12);

/** `07:30`, or `7:30A` / `12:30P` on a 12-hour clock. */
export const shortTime = (h: number, m: number, clock24: boolean) =>
  clock24 ? `${pad2(h)}:${pad2(m)}` : `${shownHour(h, true) % 12 || 12}:${pad2(m)}${h < 12 ? "A" : "P"}`;

export const amPm = (h: number) => (h < 12 ? "AM" : "PM");

/** Whole minutes from the minute shown on the clock now to `at`. */
const minutesUntil = (at: number, now: number) => Math.max(0, Math.round((at - Math.floor(now / 60000) * 60000) / 60000));

/** The front, just after an alarm is switched on: `5H 32M`, `45 MIN`, `1D 4H`. */
export function untilShort(at: number, now: number): string {
  const mins = Math.max(1, minutesUntil(at, now));
  if (mins < 60) return `${mins} MIN`;
  if (mins < 1440) return mins % 60 === 0 ? `${Math.floor(mins / 60)} HOUR${mins === 60 ? "" : "S"}` : `${Math.floor(mins / 60)}H ${mins % 60}M`;
  const h = Math.floor((mins % 1440) / 60);
  return h === 0 ? `${Math.floor(mins / 1440)} DAY${mins < 2880 ? "" : "S"}` : `${Math.floor(mins / 1440)}D ${h}H`;
}

/** The back display: `10 H 15 MIN`, `45 MIN`, `4 D 11 H`. */
export function untilWords(at: number, now: number): string {
  const mins = minutesUntil(at, now);
  if (mins < 60) return `${mins} MIN`;
  if (mins < 1440) return mins % 60 === 0 ? `${Math.floor(mins / 60)} H` : `${Math.floor(mins / 60)} H ${mins % 60} MIN`;
  const h = Math.floor((mins % 1440) / 60);
  return h === 0 ? `${Math.floor(mins / 1440)} D` : `${Math.floor(mins / 1440)} D ${h} H`;
}

/** `SAT 5 DEC`. */
export function dateWords(now: number): string {
  const d = new Date(now);
  return `${DOW[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]}`;
}

/** `SUN 09:00`: the day and time of a moment. */
export function dayAndTime(at: number, clock24: boolean): string {
  const d = new Date(at);
  return `${DOW[d.getDay()]} ${shortTime(d.getHours(), d.getMinutes(), clock24)}`;
}

/** Night hours by the setting: from..to, from > to wraps over midnight; from == to is never. */
export function isNight(hour: number, from: number, to: number): boolean {
  if (from === to) return false;
  return from < to ? hour >= from && hour < to : hour >= from || hour < to;
}
