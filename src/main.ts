import { device } from "@shared/device";
import { loadValues, type SettingsValues } from "@shared/settings";
import manifest from "./appmeta/manifest.json";
import { countdown, createScreen, errorText, image, rect, text, type Element } from "./screen";
import {
  DAYS,
  DOW,
  ONCE,
  amPm,
  dateWords,
  dayAndTime,
  isNight,
  nextDue,
  pad2,
  shortTime,
  shownHour,
  untilShort,
  untilWords,
  type Alarm,
} from "./time";

/**
 * Five More: a minimal alarm clock. The clock, three alarms in a ring under the wheel, a ring that gets louder,
 * any key snoozes, a held Start or OK switches off. The design and every number here is tools/DESIGN.md (the
 * section numbers below are its) and tools/clock.json.
 */

const APP = manifest.id;
const STORE_KEY = "alarm";

/** Section 14, Times. */
const TICK_MS = 1000;
const LATE_MS = 300000;
const CARD_IDLE_MS = 10000;
const EDIT_IDLE_MS = 20000;
const AWAKE_MS = 10000;
const LEAVE_MS = 4000;
const DONE_MS = 3000;
const ARMED_MS = 3000;
const SNOOZE_VIEW_MS = 3000;
const SAVE_AFTER_MS = 1000;
const PREVIEW_AFTER_MS = 350;
const WHEEL_BURST_MS = 600;
const WHEEL_AFTER_OK_MS = 200;
const START_GUARD_MS = 500;
const PRESS_TIMEOUT_MS = 1500;
const STOP_REPEATS = 4;
const LED_EVERY_MS = 6000;
const AUDIO_GUARD_MS = 60;
/** Section 18: the seconds are drawn this long after each full second. */
const SECOND_AFTER_MS = 30;
/** Section 18: where the day of the month starts after each weekday's name. */
const DAY_X = [17, 17, 16, 17, 16, 14, 16];

/** Section 6. */
const STAGES = [
  { from: 0, loud: false, every: 4000, section: "ring" },
  { from: 20000, loud: false, every: 2000, section: "ring" },
  { from: 40000, loud: true, every: 2000, section: "ring_loud" },
  { from: 80000, loud: true, every: 1000, section: "ring_loud" },
];
const RING_MS = 180000;
const ROUNDS = 3;

/** Section 7. */
const SNOOZE_STEPS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60];
const SNOOZE_MAX_S = 3599;

/** Section 14, Sounds: the tones and their lengths (AudioStop only while one plays). */
const TONES = [
  { key: "chime", label: "CHIME", soft: 750, loud: 750, width: 34 },
  { key: "birds", label: "BIRDS", soft: 650, loud: 750, width: 32 },
  { key: "beeps", label: "BEEPS", soft: 560, loud: 560, width: 32 },
  { key: "rise", label: "RISE", soft: 750, loud: 750, width: 24 },
];
/** The bold widths of the days' values, for the cursor (section 14, Widths). */
const DAYS_WIDTH = [31, 46, 46, 27];

let ANIM = "animations/alarm.anim";
let PREFIX = "";
const GREETINGS = [
  { from: 18, words: "GOOD EVENING" },
  { from: 12, words: "GOOD AFTERNOON" },
  { from: 4, words: "GOOD MORNING" },
];

/** Section 11. */
const C = {
  white: "#FFF1D6FF",
  amber: "#FFB000FF",
  dim: "#8C7C6CFF",
  night: "#D02000FF",
  blue: "#6EA8FFFF",
  cursor: "#FFFFFFFF",
  bright: "#FFFFFFFF",
  plain: "#AAAAAAFF",
  quiet: "#777777FF",
};
const LED = { ring: "#FFB000FF", snooze: "#3060FFFF", done: "#FFD23FFF", armed: "#00FF60FF" };

/** Section 17: the colour themes, from tools/clock.json. Night and the dim grey are the same in every theme. */
const THEMES: Record<string, { prefix: string; anim: string; time: string; accent: string; snooze: string; cursor: string; ring: string; ledSnooze: string; done: string }> = {
  classic: {prefix: "", anim: "animations/alarm.anim", time: "#FFF1D6FF", accent: "#FFB000FF", snooze: "#6EA8FFFF", cursor: "#FFFFFFFF", ring: "#FFB000FF", ledSnooze: "#3060FFFF", done: "#FFD23FFF"},
  ice: {prefix: "ice_", anim: "animations/alarm_ice.anim", time: "#E4F3FFFF", accent: "#35D0FFFF", snooze: "#A98BFFFF", cursor: "#FFFFFFFF", ring: "#35D0FFFF", ledSnooze: "#A98BFFFF", done: "#FFF3B0FF"},
  mint: {prefix: "mint_", anim: "animations/alarm_mint.anim", time: "#EAFFE6FF", accent: "#4DFF88FF", snooze: "#6EC6FFFF", cursor: "#FFFFFFFF", ring: "#4DFF88FF", ledSnooze: "#6EC6FFFF", done: "#FFE27AFF"},
  rose: {prefix: "rose_", anim: "animations/alarm_rose.anim", time: "#FFEDEAFF", accent: "#FF5FA2FF", snooze: "#A98BFFFF", cursor: "#FFFFFFFF", ring: "#FF5FA2FF", ledSnooze: "#A98BFFFF", done: "#FFC46BFF"},
  grape: {prefix: "grape_", anim: "animations/alarm_grape.anim", time: "#F0E6FFFF", accent: "#B56BFFFF", snooze: "#3DE0C8FF", cursor: "#FFFFFFFF", ring: "#B56BFFFF", ledSnooze: "#3DE0C8FF", done: "#FFD86BFF"},
};
/** Pictures drawn in the theme's colours (the rest are shared). */
const THEMED = /^(d[was]\d|c[wa]|bell_on|bell_s)$/;
/** `images/<name>.png`, with the theme's prefix if the picture is themed. */
const pic = (name: string) => `images/${THEMED.test(name) ? PREFIX : ""}${name}.png`;

function applyTheme(key: string): void {
  const t = THEMES[key] ?? THEMES["classic"]!;
  PREFIX = t.prefix;
  ANIM = t.anim;
  Object.assign(C, { white: t.time, amber: t.accent, blue: t.snooze, cursor: t.cursor });
  Object.assign(LED, { ring: t.ring, snooze: t.ledSnooze, done: t.done });
}

/** `at` was less than `ms` before `now` (a clock set back does not stretch it). */
const within = (at: number, ms: number, now: number) => at > 0 && now >= at && now - at < ms;

const NIGHTS: Record<string, [number, number]> = { "22-7": [22, 7], "20-8": [20, 8], always: [0, 24], never: [0, 0] };
const FIELD_WORDS = ["HOUR", "MINUTE", "DAYS", "SOUND"];

const DEFAULT_ALARMS: Alarm[] = [
  { h: 7, m: 0, days: 0, sound: 0, on: false },
  { h: 9, m: 0, days: 2, sound: 1, on: false },
  { h: 13, m: 0, days: 3, sound: 2, on: false },
];

// ------------------------------------------------------------------------------------------------- settings

type Settings = {
  clock24: boolean;
  snooze: number;
  night: [number, number];
  minStep: number;
  date: boolean;
  seconds: boolean;
  blink: boolean;
  nightBold: boolean;
};

function readSettings(v: SettingsValues | null): Settings {
  const snooze = Number(v?.snooze ?? 5);
  return {
    clock24: v?.clock24 !== false,
    snooze: SNOOZE_STEPS.includes(snooze) ? snooze : 5,
    night: NIGHTS[String(v?.night ?? "22-7")] ?? NIGHTS["22-7"]!,
    minStep: Number(v?.min_step) === 1 ? 1 : 5,
    date: v?.date === true,
    seconds: v?.seconds === true,
    blink: v?.blink === true,
    nightBold: v?.night_bold === true,
  };
}

// ------------------------------------------------------------------------------------------------- saved

/** Section 13: one key. */
type Save = { v: 1; a: number[][]; card: number; sn: number; si: number; sr: number };

function loadSave(): { alarms: Alarm[]; card: number; sn: number; si: number; sr: number } {
  const fresh = { alarms: DEFAULT_ALARMS.map((a) => ({ ...a })), card: 0, sn: 0, si: 0, sr: 0 };
  try {
    const raw = JSON.parse(localStorage.getItem(STORE_KEY) ?? "null") as Partial<Save> | null;
    if (!raw || raw.v !== 1 || !Array.isArray(raw.a) || raw.a.length !== 3) return fresh;
    const int = (x: unknown, lo: number, hi: number, fallback: number) =>
      typeof x === "number" && Number.isInteger(x) && x >= lo && x <= hi ? x : fallback;
    const alarms = raw.a.map((r, i) => {
      const d = DEFAULT_ALARMS[i]!;
      const row = Array.isArray(r) ? r : [];
      return { h: int(row[0], 0, 23, d.h), m: int(row[1], 0, 59, d.m), days: int(row[2], 0, 3, d.days), sound: int(row[3], 0, 3, d.sound), on: row[4] === 1 };
    });
    return { alarms, card: int(raw.card, 0, 2, 0), sn: int(raw.sn, 0, 4e9, 0), si: int(raw.si, 0, 2, 0), sr: int(raw.sr, 0, 9, 0) };
  } catch {
    return fresh;
  }
}

// ------------------------------------------------------------------------------------------------- the app

type Mode = "clock" | "card" | "edit" | "ring" | "snooze" | "done" | "leave";

function main(): void {
  const screen = createScreen(APP);
  let settings = readSettings(null);
  let ready = false;
  let stopped = false;

  const saved = loadSave();
  const alarms = saved.alarms;
  /** Section 5: the next moment each alarm is due, in ms; 0 when it is off or being edited. */
  const next = [0, 0, 0];

  let mode: Mode = "clock";
  /** The card shown (also the alarm being edited). */
  let card = saved.card;
  let field = 0;
  let lastKeyAt = Date.now();
  let lastOkPressAt = 0;
  /** When the Start that closed an edit came. */
  let editClosedAt = 0;
  let armedIdx = -1;
  let armedAt = 0;
  /** After a ring nobody answered three times: the back display's first line until a key. */
  let noAnswer = "";
  let lastMinute = Math.floor(Date.now() / 60000);

  /** The ring (section 6). */
  let ringIdx = 0;
  let t0 = 0;
  let ringRun = 0;
  let ringSection = "ring";
  let ringStage = -1;
  let lastLedAt = 0;
  let playStart = 0;
  let playMs = 0;
  /** A key went down on the ring: it is silent and waits for the rest of the stroke. */
  let silenced = false;
  /** A held Start or OK (RING or SNOOZE): the `hold` section shows; `repeats` counts to STOP_REPEATS. */
  let hold = false;
  let repeats = 0;
  /** Section 3: wheel steps after the one that snoozed are ignored until WHEEL_BURST_MS after `wheelFreeAt`. */
  let wheelBlocked = false;
  let wheelFreeAt = 0;

  /** The snooze (section 7): its end in whole seconds, 0 for none. */
  let snoozeEndS = saved.sn;
  let snoozeIdx = saved.si;
  let rounds = saved.sr;
  let stepIdx = SNOOZE_STEPS.indexOf(5);
  let viewAt = 0;

  /** LEAVE: the state it came from. */
  let leaveFrom: Mode = "clock";

  /** The edit's sound preview. */
  let previewStart = 0;
  let previewMs = 0;

  const report = (err: unknown) => console.error(`${APP}: ${errorText(err)}`);
  const log = (msg: string) => console.log(`${APP}: ${msg}`);

  // --------------------------------------------------------------------------------------------- timers

  /** Named one-shot timers: a fired one leaves the map (clearing a fired timer is an error on the bar). */
  const timers = new Map<string, ReturnType<typeof setTimeout>>();
  function later(name: string, ms: number, fn: () => void): void {
    cancel(name);
    const id = setTimeout(() => {
      if (timers.get(name) === id) timers.delete(name);
      if (!stopped) fn();
    }, Math.max(0, ms));
    timers.set(name, id);
  }
  function cancel(name: string): void {
    const id = timers.get(name);
    if (id === undefined) return;
    timers.delete(name);
    clearTimeout(id);
  }

  // --------------------------------------------------------------------------------------------- sound and saving

  /** A stop still on its way: the next play waits for it, so the stop cannot land after the play and cut it. */
  let stopping: Promise<void> = Promise.resolve();
  function play(path: string): Promise<void> {
    return stopping.then(() => device.AudioPlay({ application_name: APP, path } as never)).then(
      () => undefined,
      (err: unknown) => report(err),
    );
  }
  function stopAudio(): void {
    // Fails ("Expected a function") when nothing plays: only called inside a sound's length, and caught anyway.
    stopping = device.AudioStop().then(
      () => undefined,
      () => undefined,
    );
  }

  function store(): void {
    const save: Save = {
      v: 1,
      a: alarms.map((a) => [a.h, a.m, a.days, a.sound, a.on ? 1 : 0]),
      card,
      sn: snoozeEndS,
      si: snoozeIdx,
      sr: rounds,
    };
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify(save));
    } catch (err) {
      report(err);
    }
  }

  function computeNext(i: number, now: number): void {
    const a = alarms[i]!;
    next[i] = a.on && !(mode === "edit" && i === card) ? nextDue(a, now) : 0;
  }
  function computeAll(now: number): void {
    for (let i = 0; i < 3; i++) computeNext(i, now);
  }
  /** The alarm that rings next, or -1. */
  function soonest(): number {
    let best = -1;
    for (let i = 0; i < 3; i++) if (next[i]! > 0 && (best < 0 || next[i]! < next[best]!)) best = i;
    return best;
  }

  // --------------------------------------------------------------------------------------------- drawing

  const B = { display: "back" };
  const Z1 = { z_index: 1 };

  /** The four digits and the colon (section 9): `hs` the hour's set, `ms` the minute's, `cs` the colon's. */
  function digits(out: Element[], h: number, m: number, hs: string, ms: string, cs: string): void {
    const hh = shownHour(h, settings.clock24);
    if (settings.clock24 || hh >= 10) out.push(image("d0", pic(`d${hs}${Math.floor(hh / 10)}`), 0, 1, Z1));
    out.push(image("d1", pic(`d${hs}${hh % 10}`), 11, 1, Z1));
    out.push(image("col", pic(`c${cs}`), 22, 1, Z1));
    out.push(image("d2", pic(`d${ms}${Math.floor(m / 10)}`), 26, 1, Z1));
    out.push(image("d3", pic(`d${ms}${m % 10}`), 37, 1, Z1));
  }
  const nightSet = () => (settings.nightBold ? "r" : "n");

  /** Section 18: the clock with its side column, both in the middle of the display. */
  function clockFront(out: Element[], d: Date, night: boolean, next: Alarm | null): void {
    const h = d.getHours();
    const m = d.getMinutes();
    const sec = d.getSeconds();
    const wd = d.getDay();
    const { clock24 } = settings;
    const alarm = next !== null;
    const ticking = settings.seconds && !night;
    const hasT = ticking || !clock24;
    const hasD = settings.date;
    const hasA = alarm || !night;
    const three = hasT && hasD && hasA;
    const side = hasD ? 24 : ticking ? (clock24 ? 24 : 21) : hasA ? (clock24 ? 17 : 21) : hasT ? 10 : 0;
    const timeW = clock24 || shownHour(h, false) >= 10 ? 46 : 35;
    const left = Math.floor((72 - timeW - (side ? 2 + side : 0)) / 2);
    const tx = left - (46 - timeW);
    const sx = tx + 48;
    const yT = -1;
    const yD = three ? 3 : hasT ? 7 : -1;
    const yA = three ? 9 : 7;
    const font = three ? "tiny" : "small";
    const quiet = night ? C.night : C.dim;

    const set = night ? nightSet() : "w";
    const hh = shownHour(h, clock24);
    if (clock24 || hh >= 10) out.push(image("d0", pic(`d${set}${Math.floor(hh / 10)}`), tx, 1, Z1));
    out.push(image("d1", pic(`d${set}${hh % 10}`), tx + 11, 1, Z1));
    const dark = settings.blink && !night && sec % 2 === 1;
    out.push(image("col", pic(`c${set}`), tx + 22, 1, dark ? { opacity: 0, ...Z1 } : Z1));
    out.push(image("d2", pic(`d${set}${Math.floor(m / 10)}`), tx + 26, 1, Z1));
    out.push(image("d3", pic(`d${set}${m % 10}`), tx + 37, 1, Z1));

    if (ticking) out.push(text("sec", pad2(sec), font, C.white, sx, yT, Z1));
    if (!clock24) out.push(text("ap", amPm(h), font, quiet, sx + side - (three ? 9 : 10), yT, Z1));
    if (hasD) {
      out.push(text("dw", DOW[wd]!, "small", quiet, sx, yD, Z1));
      out.push(text("dn", String(d.getDate()), "small", quiet, sx + DAY_X[wd]!, yD, Z1));
    }
    if (hasA) {
      const words = next ? shortTime(next.h, next.m, clock24) : "OFF";
      const color = night ? C.night : alarm ? C.amber : C.dim;
      if (!hasD && !ticking) {
        out.push(night ? image("bell", pic("bell_n"), sx + 1, 1, Z1) : image("bell", pic(alarm ? "bell_on" : "bell_off"), sx, 0, Z1));
        out.push(text("nx", words, "small", color, sx, yA, Z1));
      } else if (clock24 || !alarm) {
        out.push(image("bell", pic(night ? "bell_n" : alarm ? "bell_s" : "bell_soff"), sx, yA + 2, Z1));
        out.push(text("nx", words, "small", color, sx + 7, yA, Z1));
      } else out.push(text("nx", words, "small", color, sx, yA, Z1));
    }
  }

  /** Section 18: a draw just after every full second, only while seconds or the blink are on. */
  function everySecond(): void {
    later("sec", 1000 - (Date.now() % 1000) + SECOND_AFTER_MS, () => {
      if (mode === "clock") void render();
      everySecond();
    });
  }

  const anim = (section: string, loop: boolean): Element => ({
    id: `an_${section}`,
    type: "animation",
    path: ANIM,
    section,
    loop,
    x: 0,
    y: 0,
    z_index: 0,
  });

  function nightNow(now: number): boolean {
    return !within(lastKeyAt, AWAKE_MS, now) && isNight(new Date(now).getHours(), settings.night[0], settings.night[1]);
  }

  function front(now: number): Element[] {
    const out: Element[] = [];
    const d = new Date(now);
    const h = d.getHours();
    const m = d.getMinutes();
    if (mode === "clock") {
      const s = soonest();
      clockFront(out, d, nightNow(now), s >= 0 ? alarms[s]! : null);
      return out;
    }
    if (mode === "card" && armedIdx === card && within(armedAt, ARMED_MS, now) && next[card]! > 0) {
      // Just switched on: how long until it rings, in words, then the card again.
      out.push(text("cap", "RINGS IN", "small", C.dim, 0, -1, Z1));
      out.push(text("val", untilShort(next[card]!, now), "bold", C.amber, 0, 5, Z1));
      out.push(image("bell", pic("bell_on"), 60, 0, Z1));
      out.push(text("ix", String(card + 1), "small", C.amber, 69, -1, Z1));
      return out;
    }
    if (mode === "card" || (mode === "edit" && field < 2)) {
      const a = alarms[card]!;
      const on = mode === "edit" || a.on;
      const color = on ? C.amber : C.dim;
      if (mode === "card") {
        const set = a.on ? "a" : "d";
        digits(out, a.h, a.m, set, set, set);
      } else {
        digits(out, a.h, a.m, field === 0 ? "a" : "d", field === 1 ? "a" : "d", "a");
        out.push(rect("cur", field === 0 ? 0 : 26, 15, 20, 1, C.cursor, Z1));
      }
      const bell = on ? pic("bell_on") : pic("bell_off");
      if (settings.clock24) {
        out.push(image("bell", bell, 48, 0, Z1));
        out.push(text("ix", String(card + 1), "small", color, 57, -1, Z1));
      } else {
        // 12-hour: the number first and the bell between, AM or PM in gray, so "1" and "PM" never read as "1PM".
        out.push(text("ix", String(card + 1), "small", color, 48, -1, Z1));
        out.push(image("bell", bell, 52, 0, Z1));
        out.push(text("ap", amPm(a.h), "small", C.dim, 72, -1, { align: "top_right", ...Z1 }));
      }
      out.push(text("nx", DAYS[a.days]!.card, "small", color, 48, 7, Z1));
      return out;
    }
    if (mode === "edit") {
      const a = alarms[card]!;
      const value = field === 2 ? DAYS[a.days]!.value : TONES[a.sound]!.label;
      const width = field === 2 ? DAYS_WIDTH[a.days]! : TONES[a.sound]!.width;
      out.push(text("cap", field === 2 ? "DAYS" : "SOUND", "small", C.dim, 0, -2, Z1));
      out.push(text("val", value, "bold", C.amber, 0, 5, Z1));
      out.push(image("bell", pic("bell_on"), 60, 0, Z1));
      out.push(text("ix", String(card + 1), "small", C.amber, 69, -1, Z1));
      out.push(rect("cur", 0, 15, width, 1, C.cursor, Z1));
      return out;
    }
    if (mode === "leave") {
      out.push(text("cap", "CLOSE?", "bold", C.amber, 0, -2, Z1));
      out.push(text("val", "ALARMS WON'T RING", "small", C.white, 0, 7, Z1));
      out.push(image("bell", pic("bell_off"), 65, 0, Z1));
      return out;
    }
    if (mode === "snooze" && !hold) {
      if (within(viewAt, SNOOZE_VIEW_MS, now)) {
        const mins = SNOOZE_STEPS[stepIdx]!;
        if (mins >= 10) out.push(image("d0", pic(`ds${Math.floor(mins / 10)}`), 0, 1, Z1));
        out.push(image("d1", pic(`ds${mins % 10}`), 11, 1, Z1));
        out.push(text("min", "MIN", "bold", C.blue, 23, 5, Z1));
      } else {
        const set = nightNow(now) ? nightSet() : "w";
        digits(out, h, m, set, set, set);
      }
      out.push(anim("snooze", true));
      out.push(countdown("cd", snoozeEndS, C.blue, 48, 7, Z1));
      return out;
    }
    // RING, a hold, DONE: the time in white and the animation.
    digits(out, h, m, "w", "w", "w");
    if (hold) out.push(anim("hold", false));
    else if (mode === "done") out.push(anim("done", false));
    else out.push(anim(ringSection, true));
    return out;
  }

  function back(now: number): Element[] {
    const out: Element[] = [];
    const t = (id: string, s: string, font: string, color: string, x: number, y: number, extra: object = {}) =>
      out.push(text(id, s, font, color, x, y, { ...B, ...extra }));
    const backPic = (name: string) => out.push(image("b_pic", `images/${name}.png`, 0, 0, B));
    const keys = (k0: string, k1: string, k2: string, c0: string, c1: string, c2: string) => {
      if (k0) t("b_k0", k0, "small", c0, 0, 48);
      if (k1) t("b_k1", k1, "small", c1, 0, 59);
      if (k2) t("b_k2", k2, "small", c2, 0, 70);
    };
    const nextLine = () => {
      const s = soonest();
      return s >= 0 ? `NEXT: IN ${untilWords(next[s]!, now)}` : "NO ALARM IS ON";
    };
    if (mode === "clock") {
      t("b_t", dateWords(now), "bold", C.bright, 0, 0);
      alarms.forEach((a, i) => {
        const c = a.on ? C.bright : C.quiet;
        const y = [14, 25, 36][i]!;
        t(`b_n${i}`, String(i + 1), "normal", c, 0, y);
        t(`b_h${i}`, shortTime(a.h, a.m, settings.clock24), "normal", c, 12, y);
        t(`b_d${i}`, DAYS[a.days]!.value, "normal", c, 56, y);
        t(`b_s${i}`, a.on ? "ON" : "OFF", "normal", c, 137, y, { align: "top_right" });
      });
      keys(noAnswer || nextLine(), "WHEEL = THE ALARMS", "LEAVE IT OPEN TO RING", C.plain, C.quiet, C.quiet);
      return out;
    }
    if (mode === "card" || mode === "edit") {
      const a = alarms[card]!;
      backPic("back_bell");
      t("b_t", `ALARM ${card + 1}`, "bold", C.bright, 40, 0);
      if (mode === "card") t("b_r", a.on ? "ON" : "OFF", "bold", C.bright, 137, 0, { align: "top_right" });
      t("b_l1", `${shortTime(a.h, a.m, settings.clock24)}  ${DAYS[a.days]!.value}`, "normal", C.plain, 40, 12);
      t("b_l2", TONES[a.sound]!.label, "normal", C.plain, 40, 23);
      if (mode === "card") keys("START = ON / OFF", "OK = SET THE TIME", "WHEEL = OTHER ALARMS", C.quiet, C.quiet, C.quiet);
      else
        keys(
          `WHEEL = THE ${FIELD_WORDS[field]}`,
          field < 3 ? `OK = NEXT: ${FIELD_WORDS[field + 1]}` : "OK = DONE",
          "START = DONE",
          C.plain,
          C.plain,
          C.plain,
        );
      return out;
    }
    if (mode === "ring") {
      const a = alarms[ringIdx]!;
      backPic("back_bell");
      t("b_t", "WAKE UP", "bold", C.bright, 40, 0);
      t("b_l1", shortTime(a.h, a.m, settings.clock24), "normal", C.plain, 40, 12);
      keys("", `ANY KEY = SNOOZE ${settings.snooze} MIN`, "HOLD START OR OK = OFF", C.bright, C.bright, C.bright);
      return out;
    }
    if (mode === "snooze") {
      backPic("back_zz");
      t("b_t", "SNOOZE", "bold", C.bright, 40, 0);
      out.push(countdown("b_cd", snoozeEndS, C.plain, 40, 12, B));
      keys("", "WHEEL = MORE OR LESS", "HOLD START OR OK = OFF", C.bright, C.bright, C.bright);
      return out;
    }
    if (mode === "done") {
      const hour = new Date(now).getHours();
      backPic("back_sun");
      t("b_t", (GREETINGS.find((g) => hour >= g.from) ?? GREETINGS[0]!).words, "bold", C.bright, 40, 0);
      const s = soonest();
      keys("", s >= 0 ? `NEXT: ${dayAndTime(next[s]!, settings.clock24)}` : "NO ALARM IS ON", "", C.plain, C.plain, C.plain);
      return out;
    }
    // LEAVE
    t("b_t", "CLOSE?", "bold", C.bright, 0, 0);
    keys("A CLOSED APP CANNOT RING", "BACK AGAIN = CLOSE", "ANY OTHER KEY = STAY", C.plain, C.plain, C.plain);
    return out;
  }

  function render(led?: string): Promise<void> {
    if (stopped) return Promise.resolve();
    const now = Date.now();
    return screen.show([...front(now), ...back(now)], led);
  }

  // --------------------------------------------------------------------------------------------- states

  function toClock(): void {
    mode = "clock";
    hold = false;
    render();
  }

  function toCard(i: number): void {
    card = i;
    mode = "card";
    render();
  }

  function switchOn(i: number, now: number): void {
    alarms[i]!.on = true;
    computeNext(i, now);
    armedIdx = i;
    armedAt = now;
    later("armed", ARMED_MS + 50, () => render());
    void play("sounds/on.snd");
  }

  function toggle(): void {
    const now = Date.now();
    const a = alarms[card]!;
    if (a.on) {
      a.on = false;
      computeNext(card, now);
      log(`alarm ${card + 1} off`);
      render();
      void play("sounds/off.snd");
    } else {
      switchOn(card, now);
      log(`alarm ${card + 1} on, next ${new Date(next[card]!).toString()}`);
      render(LED.armed);
    }
    store();
  }

  // The edit (section 4).

  function startEdit(): void {
    mode = "edit";
    field = 0;
    next[card] = 0;
    render();
  }

  function playPreview(): void {
    if (mode !== "edit" || field !== 3) return;
    const tone = TONES[alarms[card]!.sound]!;
    previewStart = Date.now();
    previewMs = tone.soft;
    void play(`sounds/${tone.key}_soft.snd`);
  }
  function stopPreview(): void {
    cancel("preview");
    if (previewStart > 0 && Date.now() < previewStart + previewMs - AUDIO_GUARD_MS) stopAudio();
    previewStart = 0;
  }

  /** Leaves the edit, saved. `on`: "done" switches the alarm on and shows its card; else (idle, a ring) as it is. */
  function finishEdit(on: boolean): void {
    if (mode !== "edit") return;
    stopPreview();
    const now = Date.now();
    mode = "card";
    if (on) {
      switchOn(card, now);
      log(`alarm ${card + 1} set ${shortTime(alarms[card]!.h, alarms[card]!.m, true)} ${DAYS[alarms[card]!.days]!.value} ${TONES[alarms[card]!.sound]!.key}`);
    } else computeNext(card, now);
    store();
  }

  function editWheel(delta: number): void {
    const a = alarms[card]!;
    if (field === 0) a.h = (a.h + delta + 24) % 24;
    else if (field === 1) {
      const step = settings.minStep;
      let m = a.m;
      if (m % step !== 0) m = delta > 0 ? Math.ceil(m / step) * step : Math.floor(m / step) * step;
      else m += delta * step;
      a.m = (m + 60) % 60;
    } else if (field === 2) a.days = (a.days + delta + 4) % 4;
    else {
      a.sound = (a.sound + delta + 4) % 4;
      later("preview", PREVIEW_AFTER_MS, playPreview);
    }
    render();
  }

  function editOk(): void {
    if (field === 3) {
      finishEdit(true);
      render(LED.armed);
      return;
    }
    field++;
    render();
    if (field === 3) playPreview();
  }

  // The ring (section 6).

  function stageOf(elapsed: number): number {
    let s = 0;
    for (let i = 0; i < STAGES.length; i++) if (elapsed >= STAGES[i]!.from) s = i;
    return s;
  }

  function startRing(i: number): void {
    if (mode === "edit") finishEdit(false);
    for (const name of ["leave", "done", "view", "press", "ring", "saveSnooze", "armed"]) cancel(name);
    const now = Date.now();
    if (snoozeEndS > 0) {
      snoozeEndS = 0;
      store();
    }
    mode = "ring";
    ringIdx = i;
    t0 = now;
    ringRun++;
    ringSection = "ring";
    ringStage = -1;
    silenced = false;
    hold = false;
    lastLedAt = now;
    log(`ring alarm ${i + 1} (${TONES[alarms[i]!.sound]!.key}), unanswered before: ${rounds}`);
    void render(LED.ring);
    phrase(ringRun);
  }

  /** One phrase of the ring and the timer to the next: the chain carries its ring's number. */
  function phrase(run: number): void {
    if (run !== ringRun || mode !== "ring" || stopped) return;
    const now = Date.now();
    const elapsed = now - t0;
    if (elapsed >= RING_MS) {
      log(`no answer after ${Math.round(elapsed / 1000)} s`);
      toSnooze(false, true);
      return;
    }
    const s = stageOf(elapsed);
    const stage = STAGES[s]!;
    const tone = TONES[alarms[ringIdx]!.sound]!;
    const path = `sounds/${tone.key}_${stage.loud ? "loud" : "soft"}.snd`;
    if (s !== ringStage) {
      ringStage = s;
      log(`stage ${s + 1} at ${Math.round(elapsed / 1000)} s: ${path} every ${stage.every} ms, ${stage.section}`);
    }
    let led: string | undefined;
    if (now - lastLedAt >= LED_EVERY_MS) {
      lastLedAt = now;
      led = LED.ring;
    }
    if (stage.section !== ringSection || led) {
      ringSection = stage.section;
      void render(led);
    }
    playStart = now;
    playMs = stage.loud ? tone.loud : tone.soft;
    void play(path).then(() => {
      if (run !== ringRun || mode !== "ring") return;
      later("ring", now + stage.every - Date.now(), () => phrase(run));
    });
  }

  /** A key went down: no more phrases, and the one playing is cut. */
  function silence(): void {
    ringRun++;
    cancel("ring");
    if (playStart > 0 && Date.now() < playStart + playMs - AUDIO_GUARD_MS) {
      log("silence: the phrase is cut");
      stopAudio();
    }
    playStart = 0;
  }

  // The snooze (section 7).

  function snoozeLengthS(idx: number): number {
    return Math.min(SNOOZE_STEPS[idx]! * 60, SNOOZE_MAX_S);
  }

  /** RING -> SNOOZE. `byWheel`: the rest of the stroke is ignored; `auto`: nobody answered. */
  function toSnooze(byWheel: boolean, auto = false): void {
    ringRun++;
    for (const name of ["ring", "press"]) cancel(name);
    hold = false;
    silenced = false;
    const now = Date.now();
    if (auto) {
      rounds++;
      if (rounds >= ROUNDS) {
        const a = alarms[ringIdx]!;
        noAnswer = `RANG AT ${shortTime(a.h, a.m, settings.clock24)}: NO ANSWER`;
        log(`gave up after ${rounds} rings nobody answered`);
        rounds = 0;
        snoozeEndS = 0;
        store();
        toClock();
        return;
      }
    } else rounds = 0;
    mode = "snooze";
    snoozeIdx = ringIdx;
    stepIdx = SNOOZE_STEPS.indexOf(settings.snooze);
    snoozeEndS = Math.floor(now / 1000) + snoozeLengthS(stepIdx);
    viewAt = now;
    later("view", SNOOZE_VIEW_MS + 50, () => render());
    store();
    log(`snooze ${SNOOZE_STEPS[stepIdx]} min${auto ? " (by itself)" : ""}${byWheel ? " (wheel)" : ""}`);
    if (byWheel) wheelBlocked = true;
    void render(LED.snooze);
    const drawn = screen.idle();
    const played = play("sounds/snooze.snd");
    void Promise.all([drawn, played]).then(() => {
      if (byWheel) {
        wheelBlocked = false;
        wheelFreeAt = Date.now();
      }
    });
  }

  function snoozeWheel(delta: number): void {
    const now = Date.now();
    stepIdx = Math.max(0, Math.min(SNOOZE_STEPS.length - 1, stepIdx + delta));
    snoozeEndS = Math.floor(now / 1000) + snoozeLengthS(stepIdx);
    viewAt = now;
    later("view", SNOOZE_VIEW_MS + 50, () => render());
    later("saveSnooze", SAVE_AFTER_MS, store);
    render();
  }

  function showLength(): void {
    viewAt = Date.now();
    later("view", SNOOZE_VIEW_MS + 50, () => render());
    render();
  }

  function toDone(): void {
    ringRun++;
    for (const name of ["ring", "press", "view", "saveSnooze"]) cancel(name);
    hold = false;
    silenced = false;
    mode = "done";
    snoozeEndS = 0;
    rounds = 0;
    store();
    log(`alarm ${ringIdx + 1} switched off`);
    void render(LED.done);
    void play("sounds/stop.snd");
    later("done", DONE_MS, toClock);
  }

  // LEAVE (section 2).

  function toLeave(): void {
    leaveFrom = mode === "snooze" ? "snooze" : "clock";
    cancel("done");
    hold = false;
    mode = "leave";
    screen.reset();
    later("leave", LEAVE_MS, backFromLeave);
    render();
  }
  function backFromLeave(): void {
    if (mode !== "leave") return;
    cancel("leave");
    mode = leaveFrom === "snooze" && snoozeEndS > 0 ? "snooze" : "clock";
    screen.reset();
    render();
  }

  // --------------------------------------------------------------------------------------------- the tick

  function tick(): void {
    if (!ready || stopped) return;
    const now = Date.now();
    // 1 and 2: the due alarms get their new `next` (a ONCE alarm switches off) before anything else.
    let due = -1;
    let changed = false;
    for (let i = 0; i < 3; i++) {
      const a = alarms[i]!;
      if (!a.on || next[i] === 0 || next[i]! > now) continue;
      const late = now - next[i]! > LATE_MS;
      if (late) log(`alarm ${i + 1} skipped: found ${Math.round((now - next[i]!) / 1000)} s late`);
      if (!late && a.days === ONCE) {
        a.on = false;
        next[i] = 0;
        changed = true;
      } else next[i] = nextDue(a, now);
      if (!late && due < 0) due = i;
    }
    // A snooze that ran out rings its alarm again; one found long after its end (the clock jumped) is dropped.
    if (due < 0 && snoozeEndS > 0 && mode !== "ring" && !hold && now >= snoozeEndS * 1000) {
      if (now - snoozeEndS * 1000 <= LATE_MS) due = snoozeIdx;
      else {
        snoozeEndS = 0;
        changed = true;
        if (mode === "snooze") mode = "clock";
      }
    }
    if (changed) store();
    if (due >= 0 && mode !== "ring") startRing(due);
    // 3: a new minute: every `next` again (a changed clock is picked up), and the screen.
    const minute = Math.floor(now / 60000);
    if (minute !== lastMinute) {
      lastMinute = minute;
      computeAll(now);
    }
    if (mode === "card" && !within(lastKeyAt, CARD_IDLE_MS, now)) mode = "clock";
    if (mode === "edit" && !within(lastKeyAt, EDIT_IDLE_MS, now)) {
      finishEdit(false);
      mode = "clock";
    }
    // Only what changed is sent: in most ticks nothing.
    void render();
  }

  // --------------------------------------------------------------------------------------------- input

  let interval: ReturnType<typeof setInterval> | undefined;

  function quit(): void {
    stopped = true;
    ringRun++;
    stopPreview();
    for (const name of [...timers.keys()]) cancel(name);
    if (interval !== undefined) clearInterval(interval);
    setTimeout(unbind, 0);
  }

  function ringInput(key: string, action: string): void {
    if (key === "encoder") {
      if (hold) return;
      silence();
      toSnooze(true);
      return;
    }
    if (action === "press") {
      if (!silenced) {
        silence();
        silenced = true;
        later("press", PRESS_TIMEOUT_MS, () => mode === "ring" && !hold && toSnooze(false));
      }
      return;
    }
    if (action === "long" && key !== "back" && silenced && !hold) {
      cancel("press");
      hold = true;
      repeats = 0;
      render();
      return;
    }
    if (action === "repeat" && hold) {
      if (++repeats >= STOP_REPEATS) toDone();
      return;
    }
    if (action === "short" || action === "release") {
      if (!silenced) silence();
      // A Back that does not quit: firmware 1.3.1 has cleared the screen (section 3).
      if (key === "back") screen.reset();
      toSnooze(false);
    }
  }

  function snoozeInput(key: string, action: string, now: number): void {
    if (key === "encoder") {
      if (hold || wheelBlocked || within(wheelFreeAt, WHEEL_BURST_MS, now)) return;
      snoozeWheel(action === "clockwise" ? 1 : -1);
      return;
    }
    if (key === "back") {
      if (action === "short" && !hold) toLeave();
      return;
    }
    if (action === "long" && !hold) {
      hold = true;
      repeats = 0;
      render();
      return;
    }
    if (action === "repeat" && hold) {
      if (++repeats >= STOP_REPEATS) toDone();
      return;
    }
    if (action === "release" && hold) {
      // Released early: the snooze goes on.
      hold = false;
      render();
      return;
    }
    if (action === "short" && !hold) showLength();
  }

  const unbind = listen("input", (event) => {
    if (stopped || !ready) return;
    const now = Date.now();
    const key = event.key;
    const action = key === "encoder" ? (event.delta > 0 ? "clockwise" : "counterclockwise") : event.action;
    const delta = key === "encoder" ? (event.delta > 0 ? 1 : -1) : 0;
    lastKeyAt = now;
    if (key === "ok" && action === "press") lastOkPressAt = now;
    // The click of OK may turn the wheel a step (section 3).
    if (key === "encoder" && within(lastOkPressAt, WHEEL_AFTER_OK_MS, now)) return;
    if (noAnswer && mode !== "ring") noAnswer = "";

    if (mode === "ring") return ringInput(key, action);
    if (mode === "snooze") return snoozeInput(key, action, now);
    if (mode === "done") {
      if (key === "back" && action === "short") alarms.some((a) => a.on) ? toLeave() : quit();
      return;
    }
    if (mode === "leave") {
      if (key === "back") {
        if (action === "short") quit();
      } else if (key === "encoder" || action === "short") backFromLeave();
      return;
    }
    if (key === "encoder") {
      if (mode === "clock") toCard(delta > 0 ? 0 : 2);
      else if (mode === "card") {
        const pos = (card + 1 + delta + 4) % 4;
        if (pos === 0) toClock();
        else toCard(pos - 1);
      } else editWheel(delta);
      return;
    }
    if (action !== "short") {
      // Nothing else uses a hold here; a repaint shows the day's colors at night.
      if (action === "press") render();
      return;
    }
    if (mode === "clock") {
      if (key === "back") alarms.some((a) => a.on) ? toLeave() : quit();
      else {
        const s = soonest();
        toCard(s >= 0 ? s : card);
      }
      return;
    }
    if (mode === "card") {
      if (key === "ok") startEdit();
      else if (key === "start") {
        if (!within(editClosedAt, START_GUARD_MS, now)) toggle();
      } else {
        screen.reset();
        toClock();
      }
      return;
    }
    // EDIT
    if (key === "ok") editOk();
    else {
      if (key === "back") screen.reset();
      else editClosedAt = now;
      finishEdit(true);
      render(LED.armed);
    }
  });

  void loadValues()
    .catch((err: unknown) => {
      report(err);
      return null;
    })
    .then((values) => {
      if (stopped) return;
      settings = readSettings(values);
      applyTheme(String(values?.theme ?? "classic"));
      const now = Date.now();
      computeAll(now);
      stepIdx = SNOOZE_STEPS.indexOf(settings.snooze);
      ready = true;
      log(`start: ${alarms.map((a, i) => `${i + 1} ${shortTime(a.h, a.m, true)} ${a.on ? "on" : "off"}`).join(", ")}`);
      // Section 5: a saved snooze that still runs goes on; one that ran out just now rings.
      if (snoozeEndS > 0) {
        const end = snoozeEndS * 1000;
        if (now < end) {
          mode = "snooze";
          ringIdx = snoozeIdx;
          const left = Math.ceil((end - now) / 60000);
          const i = SNOOZE_STEPS.findIndex((s) => s >= left);
          stepIdx = i < 0 ? SNOOZE_STEPS.length - 1 : i;
          log(`snooze goes on: ${Math.round((end - now) / 1000)} s left`);
        } else if (now - end <= LATE_MS) {
          startRing(snoozeIdx);
        } else {
          snoozeEndS = 0;
          store();
        }
      }
      void render();
      interval = setInterval(tick, TICK_MS);
      if (settings.seconds || settings.blink) everySecond();
    });
}

main();
