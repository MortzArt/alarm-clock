# Five More: interaction, screens, art and sounds

A minimal alarm clock. The front display is a clock. Turn the wheel and you are at one of three alarms: **Start**
switches it on or off, **OK** sets it. When it rings, any key snoozes it and a held button switches it off. While
it snoozes, the wheel changes how long.

The name is a proposal ("five more minutes": the default snooze). The files and the saved data are named `alarm`,
so another name changes only `manifest.json`.

Every number, name and table here comes from `tools/make_art.py` and `tools/make_sounds.py`, which check them
(`../../.tools/venv/bin/python tools/make_art.py --spec` prints the tables of sections 14, 17 and 18 again). The same data is
in `tools/clock.json` for the code. `tools/sheets/mock-front.png` and `mock-back.png` show every screen described
here, drawn from the same element lists the code is to send; `tools/sheets/anim-<section>.png` show every frame,
`digits.png` the digits, `themes.png` the front display in each of the five color themes (section 17),
`mock-clock.png` the clock in every combination of its settings (section 18). The colors named in sections 1 to
16 are those of the default theme, `classic`.

Section 18 came last and changes one screen, the clock: the date, seconds, a blinking colon and bold night
digits can be switched on, and the clock stands in the middle of the display. Where sections 8 and 9 describe
the clock's side column, section 18 is the one to follow. Three older sentences hold only while `seconds` and
`blink` are off, as they are until someone switches them on: "nothing on a beat is drawn by JS" (section 1),
"one timer" (section 5) and "nothing moves on a clock at rest" (section 9). With either on, the code draws the
clock once a second from a second chain of timers, by day and in `CLOCK` only.

## 1. What the design is built around

- **No menus. Four places, in a ring under the wheel:** the clock, alarm 1, alarm 2, alarm 3. Every alarm is at
  most two wheel steps from the clock. There is nothing else to open.
- **The big button is the switch, the wheel's click is "set".** On an alarm, Start is on / off and OK sets the
  time. The usual change (hour, minute, out) is OK, turn, OK, turn, Start: three presses and no menu.
- **Hour and minute are two fields with fixed steps**, not one value with acceleration. On the bar the key events
  queue behind a draw (100 to 330 ms) and arrive in bunches, so speed cannot be measured. Any hour is at most 12
  steps away, any minute at most 6 (in steps of 5).
- **A digit is a picture at a fixed place.** The firmware's large fonts have a narrow `1`, so a time written as
  text jumps sideways when a `1` comes or goes. The clock has its own digits, 9x13, in five colors. A wheel step
  swaps one or two pictures in one `DisplayDraw`.
- **Half asleep, every mistake must end in "it rings again".** While an alarm rings, *every* key and the wheel
  snooze it, Back included. Only a button held for about a second switches it off. The sound stops at the
  `press`, before the bar knows whether it is a tap or a hold: silence comes first.
- **Tap and hold are told apart by the firmware** (`short`, `long`, `repeat`), never by `Date.now()`, which is off
  by up to 250 ms on the bar.
- **Nothing on a beat is drawn by JS.** The swinging bell, the Zs and the sun are sections of one animation; the
  snooze's countdown is the firmware's `countdown` element. While an alarm rings the code draws nothing but the
  minute when it changes.
- **Not glaring at night** means fewer lit pixels in one color, not a darker shade of white: at night the digits
  are thin (one px strokes, about half the pixels) and red only. On the LEDs a dark color is as good as off, so
  the night's red is still a bright red. The app never touches the bar's brightness or volume: both are global,
  and nothing would put them back when the firmware closes the app.
- **Everything is saved when it changes**, not when the app closes: a held Back or a BUSY session closes the app
  without telling it.

What is left out on purpose, against the alarm that was too complicated: no dawn light, no wind-down, no
profiles, no picker for single weekdays, no volume setting, no list to scroll.

### The three choices that were open

- **How many alarms: three.** One for workdays, one for the weekend, one spare (a nap, an early flight). Three
  fit the ring under the wheel without it becoming a list, and the clock's back display shows all three at once.
- **Days: one of four per alarm**, not seven switches: `DAILY`, `MON-FRI`, `SAT-SUN`, `ONCE`. It is the third
  field of the edit, so it costs nothing when you do not want it (Start leaves the edit from any field). It is
  what makes two alarms worth having: the workday alarm stays on all week and is silent on Saturday.
- **Sounds: four tones, one per alarm**, the fourth field of the edit: `CHIME`, `BIRDS`, `BEEPS`, `RISE`. Each
  alarm keeps its own, so you hear which alarm it is. The wheel plays each tone softly as you pass it. Each tone
  is two files (soft and loud), and the ring goes from one to the other (section 6). More tones would cost 115 KB
  each; four keep all sounds at 568 KB.

## 2. The states

| State | What it is | Ends when |
| --- | --- | --- |
| `CLOCK` | the time, and beside it the next alarm | a key |
| `CARD` (alarm 1, 2 or 3) | that alarm's time, days, on or off; for 3 s after it was switched on, `RINGS IN` and how long | a key; 10 s without one: `CLOCK` |
| `EDIT` (field hour, min, days or sound) | the same alarm, one field being set | OK after the last field, Start, Back; 20 s without a key: saved as it is, `CLOCK` |
| `RING` | an alarm rings | a key (`SNOOZE` or `DONE`); 180 s without one: `SNOOZE` by itself |
| `SNOOZE` | it will ring again; the wheel says when | the snooze runs out (`RING`); a held button (`DONE`) |
| `DONE` | the alarm was switched off: a sun, for 3 s | 3 s: `CLOCK` |
| `LEAVE` | Back was pressed while an alarm is on: "CLOSE?" | Back again: quit. Any other key, or 4 s: back where it was |

```
CLOCK <-wheel-> CARD 1 <-wheel-> CARD 2 <-wheel-> CARD 3 <-wheel-> CLOCK      (a ring)
CARD -OK-> EDIT hour -OK-> min -OK-> days -OK-> sound -OK-> CARD              (Start or Back: CARD from any field)
an alarm is due, from any state ------------> RING
RING -a tap, the wheel, 180 s-> SNOOZE -it runs out-> RING
RING or SNOOZE -a button held about 1 s-> DONE -3 s-> CLOCK
CLOCK or SNOOZE -Back-> quit, or LEAVE first when an alarm is on -Back-> quit
```

The app starts in `CLOCK`, or in `SNOOZE` when a saved snooze is still running (section 5).

## 3. Controls

| Input | `CLOCK` | `CARD` | `EDIT` | `RING` | `SNOOZE` | `LEAVE` |
| --- | --- | --- | --- | --- | --- | --- |
| **Wheel** step | to a card: clockwise alarm 1, the other way alarm 3 | the next place in the ring (after alarm 3 the clock) | changes the field | **snooze** | **the snooze is longer or shorter** | stay |
| **OK** `short` | to the card of the next alarm to ring (none on: the card last seen) | set it: `EDIT`, field hour | the next field; after sound: done | **snooze** | shows the snooze's length again | stay |
| **Start** `short` | as OK | **on / off** | done | **snooze** | shows the snooze's length again | stay |
| **Start** or **OK** held (`long` and 4 `repeat`s, about 0.9 s) | nothing | nothing | nothing | **the alarm is off** | **the alarm is off** | nothing |
| **Back** `short` | quit; `LEAVE` first when an alarm is on | `CLOCK` | done | **snooze** | `LEAVE` | **quit** |
| **Back** held | the firmware closes the app | | | | | |

"Done" saves the alarm, switches it **on**, plays `on.snd` and shows its card. Whatever was turned is kept: there
is no cancel, because what the display shows is what is set. An edit that is left alone for `edit_idle_ms` (20 s)
is saved too, but it does not switch the alarm on: an OK pressed by accident must not arm an alarm nobody set.

Rules that keep the keys apart:

- **`short` is the tap** in every state but `RING`, where the `press` already silences (section 6).
- **Click wobble:** OK is the wheel's own press, and a click may turn the wheel a step. A wheel step within
  `wheel_after_ok_ms` (200) after an OK `press` is ignored, in every state.
- **A stroke that snoozes does not also set the snooze.** The rest of the stroke arrives late: the step that
  snoozes sets off an `AudioStop`, a draw and an `AudioPlay`, up to a second of blocked loop, and the other steps
  are delivered after it. So wheel steps are ignored from that step until `wheel_burst_ms` (600) after the draw
  of `SNOOZE` and `snooze.snd` have both resolved, not for 600 ms from the step.
- **The Start that closes an edit does not switch the alarm off again:** on a card, a Start `short` within
  `start_guard_ms` (500) of leaving the edit is ignored.
- **Wheel steps make no sound and are never queued as draws.** Each step changes the value at once; one
  `DisplayDraw` is in flight at a time and the next one shows the latest value (`screen.ts` of Unglue does this).
- At night any key also lights the clock up for `awake_ms` (section 8), and does what it does.
- **A Back that does not quit** (in `CARD`, `EDIT`, `RING`, and the first one of `LEAVE`): on firmware 1.3.1 a
  short Back clears the app's screen, so the screen after it is drawn from nothing (`screen.reset()` in Unglue's
  `screen.ts`).

## 4. Setting an alarm

On a card, OK starts the edit at the hour. The field being set is amber with a white line under it; the other
field is dim.

| Field | The wheel | The display |
| --- | --- | --- |
| `hour` | one hour a step, 23 wraps to 0. The minute stays | the card itself, cursor under the hour |
| `min` | 5 minutes a step (setting `min_step`: 1), 55 wraps to 00. The hour stays. A minute that is not on a step first goes to the next step in that direction | the card itself, cursor under the minute |
| `days` | `DAILY`, `MON-FRI`, `SAT-SUN`, `ONCE`, around | `DAYS` and the choice in `bold`, section 9 |
| `sound` | `CHIME`, `BIRDS`, `BEEPS`, `RISE`, around. `preview_after_ms` (350) after the last step, and on entering the field, `<tone>_soft.snd` plays once | `SOUND` and the choice in `bold` |

- On a 12-hour clock the hour still goes through all 24: `AM` and `PM` in the side column change as it passes 12.
- Leaving the field `sound` stops a preview that is still playing (`AudioStop` only inside the file's length).
- `ONCE` rings the next time that time comes and then switches itself off.
- **Just switched on** (Start on a card, or done): `on.snd`, the LED blinks green once, and for `armed_ms` (3 s)
  the card gives way to a message: `RINGS IN` and under it how long, large: `10H 15M`, `45 MIN`, `3 HOURS`,
  `4D 11H` (section 9). Then the card is back. It is where a wrong AM / PM or a wrong day shows at once. A key
  during the message does what it does on the card. The back display says it in words all the time.
- Switched off: `off.snd`, the bell goes hollow, the digits dim.

## 5. Keeping time

An alarm is `[hour, minute, days, sound, on]`. For each alarm that is on, the code keeps `next`: the next moment
it is due, in ms, computed from local date fields.

```ts
// The first moment after `now` that this alarm is due.
function nextDue(alarm, now) {
  const d = new Date(now);
  for (let add = 0; add < 8; add++) {
    const at = new Date(d.getFullYear(), d.getMonth(), d.getDate() + add, alarm.hour, alarm.minute, 0, 0);
    if (at.getTime() > now && DAYS[alarm.days].weekdays.includes(at.getDay())) return at.getTime();
  }
}
```

(`weekdays` are in `clock.json`: `getDay()` numbers, Sunday 0. `ONCE` and `DAILY` take every day.)

**One timer, `tick_ms` (1000).** Each tick, in this order:

1. `now = Date.now()`. Every alarm that is on with `next <= now` is **due**. If `now - next > late_ms` (5 min) it
   is skipped, not rung: the clock was set or jumped. Otherwise it rings.
2. A due alarm gets its new `next` (or, for `ONCE`, is switched off and saved) before anything else happens.
3. If the minute changed since the last tick (`Math.floor(now / 60000)` is another number): `next` is computed
   again for every alarm (so a changed clock or time zone is picked up within a minute), and the screen is drawn
   again (the clock's digits, the back display's "NEXT" line). A tick in which it did not change draws nothing.

`next` is also computed when an alarm is switched on or leaves the edit, and for all alarms at the start.

| Case | What happens |
| --- | --- |
| Two alarms due in the same tick | the one with the lower number rings; the other only gets its new `next` |
| An alarm is due while another rings | it only gets its new `next`; the ring goes on |
| An alarm is due during a snooze | it rings now, with its own tone; the snooze is dropped |
| An alarm is due in `CARD`, `EDIT` or `LEAVE` | an edit is saved as the 20 s rule saves it (not switched on), then `RING` |
| The alarm being edited would be due | it is not: an alarm in `EDIT` has no `next` until the edit is left |
| The app was closed at the alarm's time | nothing rings and nothing is said: `next` is computed from now |
| The app starts and a saved snooze has not run out | `SNOOZE`, with the saved end |
| The app starts and a saved snooze ran out less than `late_ms` ago | `RING` now |
| The clock jumps forward past an alarm by more than `late_ms` | skipped |
| The clock jumps back | `next` is computed again within a minute; an alarm that already rang may ring again at its time |

**The app only rings while it is open.** A BUSY session closes it, and so does holding Back. The back display
says "LEAVE IT OPEN TO RING", and `LEAVE` asks before a Back closes it with an alarm on.

To try it in the emulator: set alarm 1 to 07:00, then `busy-emulator time set 06:59:50` and wait ten seconds.
`busy-emulator press start` snoozes, `press up --times 3` turns the snooze, `press ok --hold 1200` switches off.
`time advance 3m` while it rings shows the ring's stages and the snooze it takes by itself.

## 6. Ringing

`RING` starts at `t0`. The alarm's tone is two files, `<tone>_soft.snd` and `<tone>_loud.snd`; the bar cannot
turn one sound up, so the ring gets louder by leaving shorter gaps and then by switching files.

| Stage | From `t0` | File | A phrase every | Front animation |
| --- | --- | --- | --- | --- |
| 1 | 0 s | soft | 4 s | `ring` |
| 2 | 20 s | soft | 2 s | `ring` |
| 3 | 40 s | loud | 2 s | `ring_loud` |
| 4 | 80 s | loud | 1 s | `ring_loud` |

- **One chain of timers does all of it.** The first phrase plays at `t0`. After each `AudioPlay` resolves, the
  stage is looked up from `now - t0` and the next phrase is set `every_ms` after the *start* of this one. If the
  stage's section is not the one on the display, the screen is drawn (once, at 40 s). The LED is asked again in
  the same place (section 11). No other timer draws or plays while it rings; the tick only checks alarms and
  draws the minute.
- **The chain carries the number of its ring.** Silence raises that number and clears the timer. A play that was
  in flight at that moment resolves afterwards: it finds another number and sets no next phrase. Without this
  the alarm starts again in the middle of a hold.
- The files hold no silence: the gaps are the timer's. The longest phrase is 750 ms, the shortest gap 1000 ms.
- **Every ring starts at stage 1**, also after a snooze. It is loud within 40 s.
- **Nobody answers:** after `ring_s` (180 s) the alarm snoozes itself for the snooze's usual length. After the
  third ring nobody answered it gives up: `CLOCK`, and the back display's first line says
  `RANG AT 07:30: NO ANSWER` until a key is pressed. The alarm keeps its days.

### The keys while it rings

| Event | What the code does |
| --- | --- |
| `press` of Start, OK or Back | **silence**: the ring's timer is cleared, and `AudioStop` if a phrase is playing (`now < play start + its ms - audio_guard_ms`; catch its error anyway). Nothing is drawn. A timer of `press_timeout_ms` (1500) starts |
| `short` or `release` after that | `SNOOZE` |
| `long` of Start or OK | the section `hold` is drawn (the bell goes dark, a bar fills under the time); the count of `repeat`s starts at 0 |
| `repeat` number `stop_repeats` (4) | `DONE` |
| `release` before that | `SNOOZE` |
| `long` of Back | never arrives: the firmware closes the app |
| the press timer runs out with none of these | `SNOOZE` |
| a wheel step | silence as above, then `SNOOZE`; further steps are ignored until `wheel_burst_ms` after its draw and sound resolved (section 3) |

So a slap on anything snoozes, and a hold of Start or OK, the same on both, switches off. `DONE` plays
`stop.snd` and the section `done`; `SNOOZE` plays `snooze.snd`.

A held button in `SNOOZE` works the same way from `long` on (nothing to silence); released early, the snooze
goes on and its animation is drawn again.

## 7. Snooze

- A snooze lasts the setting `snooze` (5 min) unless the wheel says otherwise. The wheel changes **this** snooze
  only: the next one is 5 minutes again. (A snooze that stayed at 30 would be how to oversleep on Monday.)
- **The wheel:** one step along `1 2 3 4 5 6 7 8 9 10 15 20 25 30 35 40 45 50 55 60` minutes, no wrap. The new
  end is **now + that many minutes**: the number on the display is how long until it rings. Sixty minutes is
  3599 s (`max_s`): from a full hour on the firmware's countdown writes `01:00:00`, which is wider than the side
  column.
- The countdown is the same element drawn again with the new `timestamp`: it counts from the new end at once,
  up or down (checked on the emulator).
- **The display says the length first.** For `snooze_view_ms` (3 s) after the snooze begins and after every wheel
  step, the left of the display is the length in big blue digits and `MIN`. Then it is the clock again. The
  countdown beside it runs all the time, in the firmware's own element, so nothing is drawn per second.
- The end is saved (`sn`, in seconds) when the snooze begins and `save_after_ms` (1 s) after the last wheel step,
  so a restart of the app does not lose it.
- When it runs out: `RING`, stage 1.

## 8. Night

Setting `night`: `22:00 to 07:00` (default), `20:00 to 08:00`, `Always`, `Never`.

During those hours, and when no key was pressed for `awake_ms` (10 s), `CLOCK` and the clock view of `SNOOZE`
use the night's pictures: the digit set `n` (thin, `#D02000FF`; with the setting `night_bold` the set `r`, the
bold shapes in the same red), the 5x5 bell and the next alarm in the same red, and nothing else. With no alarm
on, the night clock is the time alone (and AM or PM, and the date when its setting is on: section 18). Nothing
moves at night: no seconds, and the colon does not blink. Any key brings the day's colors back
for 10 s. Cards, the edit, `RING`, `DONE` and `LEAVE` are never dimmed: they only show while someone is at the
bar, or has to wake up.

The night clock lights 167 pixels where the day clock lights 254, in one LED color instead of three.

## 9. Front display, 72x16

| Columns | Rows | Whose | What |
| --- | --- | --- | --- |
| 0..45 | 1..13 | code | the time: four digits and a colon, pictures |
| 0..45 | 15 | code in `EDIT`; animation in `RING`, hold and `DONE` | the cursor; the ring's line, the hold's bar |
| 46..47 | all | nobody | always dark |
| 48..71 | all | code in `CLOCK`, `CARD`, `EDIT`; animation in `RING`, hold, `DONE` | the side column |
| 48..71 | 0..6 | animation in `SNOOZE` | the Zs |
| 48..71 | 9..13 | code in `SNOOZE` | the countdown |

No frame of the animation lights a pixel of the time, and no two elements of any screen light the same pixel
(both asserted, for every hour, every field and every frame). So `z_index` does not matter; give the animation 0
and everything else 1.

### The time (`CLOCK`, `CARD`, `EDIT` hour and min, `RING`, `SNOOZE`, hold, `DONE`)

| Element | Id | What | Where |
| --- | --- | --- | --- |
| Tens of the hour | `d0` | image `images/d<set><digit>.png`, 9x13 | `x: 0, y: 1` |
| Ones of the hour | `d1` | the same | `x: 11, y: 1` |
| Colon | `col` | image `images/c<set>.png`, 2x13 | `x: 22, y: 1` |
| Tens of the minute | `d2` | image | `x: 26, y: 1` |
| Ones of the minute | `d3` | image | `x: 37, y: 1` |

All `align: top_left`. 24-hour clock: always four digits (`07:30`). 12-hour clock: 1 to 12, and an hour under ten
has no `d0`. In `CLOCK` alone the five pictures start at `tx` instead of 0 (section 18): the clock stands in the
middle of the display. Every other state keeps x 0, the clock view of `SNOOZE` too.

| State | Set of the hour | Set of the minute | Colon |
| --- | --- | --- | --- |
| `CLOCK` by day; `RING`; hold; `DONE`; `SNOOZE` clock view | `w` | `w` | `cw` |
| `CLOCK` and `SNOOZE` clock view at night | `n` (setting `night_bold`: `r`) | the same | `cn` (`cr`) |
| `CARD`, alarm on | `a` | `a` | `ca` |
| `CARD`, alarm off | `d` | `d` | `cd` |
| `EDIT` hour | `a` | `d` | `ca` |
| `EDIT` min | `d` | `a` | `ca` |

### The side column

`small` text at `y: -1` has its letters on rows 1..5, at `y: 7` on rows 9..13 (checked on the emulator).

The rows of `CLOCK` in this table are the clock with neither the date nor seconds, standing at x 0 as it did
before section 18. Section 18 has the places of every combination; with both settings off it is this table
moved sideways to `sx`, with `ap` ending where the side column ends.

| State | Id | What | Where | Color |
| --- | --- | --- | --- | --- |
| `CLOCK` by day | `bell` | image `images/bell_on.png` (an alarm is on) or `bell_off.png` | `x: 48, y: 0` | |
| | `nx` | text `small`: the next alarm, `07:30` (12-hour: `7:30A`, `12:30P`), or `OFF` | `x: 48, y: 7` | `#FFB000FF`; `OFF` `#8C7C6CFF` |
| | `ap` | text `small` `AM` or `PM`, 12-hour clock only | `x: 72, y: -1, align: top_right` (letters x 61..70) | `#8C7C6CFF` |
| `CLOCK` at night | `bell` | image `images/bell_n.png`, only when an alarm is on | `x: 49, y: 1` | |
| | `nx` | the next alarm, only when one is on | `x: 48, y: 7` | `#D02000FF` |
| | `ap` | as by day | | `#D02000FF` |
| `CARD`, `EDIT` hour and min | `bell` | `bell_on.png` or `bell_off.png` (in `EDIT`: on) | `x: 48, y: 0` | |
| | `ix` | text `small`: the alarm's number | `x: 57, y: -1` | on `#FFB000FF`, off `#8C7C6CFF` |
| | `nx` | text `small`: `DAILY`, `MO-FR`, `SA-SU`, `ONCE` | `x: 48, y: 7` | on `#FFB000FF`, off `#8C7C6CFF` |
| | `ap` | `AM` or `PM` of the alarm, 12-hour clock only | `x: 72, y: -1, align: top_right` | as `ix` |
| `RING`, hold, `DONE` | `an_<section>` | the animation | `x: 0, y: 0` | |
| `SNOOZE` | `an_snooze` | the animation | `x: 0, y: 0` | |
| | `cd` | `countdown`, `timestamp` the snooze's end in seconds, `direction: time_left`, `show_hours: when_non_zero` | `x: 48, y: 7` | `#6EA8FFFF` |

The countdown is in the firmware's `small` digits: `05:00` is 17 px wide. It never reaches an hour (section 7).

### The cursor (`EDIT`)

| Field | Id | What |
| --- | --- | --- |
| hour | `cur` | rectangle `x: 0, y: 15, width: 20, height: 1`, solid `#FFFFFFFF`, `border_width: 0` |
| min | `cur` | `x: 26, y: 15, width: 20, height: 1` |
| days, sound | `cur` | `x: 0, y: 15`, `width` the columns the value lights (section 14), `height: 1` |

### `EDIT` days and sound

| Element | Id | What | Where | Color |
| --- | --- | --- | --- | --- |
| Caption | `cap` | text `small`: `DAYS` or `SOUND` | `x: 0, y: -2` (rows 0..4) | `#8C7C6CFF` |
| Value | `val` | text `bold`: the choice | `x: 0, y: 5` (rows 7..13) | `#FFB000FF` |
| Bell | `bell` | `images/bell_on.png` | `x: 60, y: 0` | |
| Number | `ix` | text `small` | `x: 69, y: -1` | `#FFB000FF` |

The digits, the colon, `nx` and `ap` are removed in these two fields and come back with the card.

### Just switched on (`CARD`, for `armed_ms`)

For 3 s after an alarm was switched on (Start on its card, or an edit finished with OK), the card is replaced
by this, laid out as the two choices above:

| Element | Id | What | Where | Color |
| --- | --- | --- | --- | --- |
| Caption | `cap` | text `small`: `RINGS IN` | `x: 0, y: -1` (rows 1..5, level with the number) | `#8C7C6CFF` |
| How long | `val` | text `bold`: the time until it rings | `x: 0, y: 5` (rows 7..13) | `#FFB000FF` |
| Bell | `bell` | `images/bell_on.png` | `x: 60, y: 0` | |
| Number | `ix` | text `small` | `x: 69, y: -1` | `#FFB000FF` |

| Until it rings | Text | Examples |
| --- | --- | --- |
| under an hour | `<m> MIN`, never less than 1 | `1 MIN`, `45 MIN` |
| under a day | `<h>H <m>M`; on the hour `<h> HOURS` | `5H 32M`, `10H 15M`, `3 HOURS`, `1 HOUR` |
| a day or more | `<d>D <h>H`; on the day `<d> DAYS` | `1D 14H`, `4D 11H`, `2 DAYS`, `1 DAY` |

The widest, `23 HOURS`, lights 53 columns and the bell starts at x 60 (asserted for every minute of a week: an
alarm is never further away than that). There is no cursor line: nothing is being set. The digits, the colon,
`nx` and `ap` are removed for these 3 s and come back with the card, as after a choice of days.

### `SNOOZE`, the length view

| Element | Id | What | Where |
| --- | --- | --- | --- |
| Tens of the minutes | `d0` | image `images/ds<digit>.png`, only from 10 minutes on | `x: 0, y: 1` |
| Ones | `d1` | image `images/ds<digit>.png` | `x: 11, y: 1` |
| `MIN` | `min` | text `bold`, `#6EA8FFFF` | `x: 23, y: 5` |

`col`, `d2`, `d3` are removed for these three seconds. `an_snooze` and `cd` stay as they are.

### `LEAVE`

| Element | Id | What | Where | Color |
| --- | --- | --- | --- | --- |
| Question | `cap` | text `bold` `CLOSE?` | `x: 0, y: -2` (rows 0..6) | `#FFB000FF` |
| Why | `val` | text `small` `ALARMS WON'T RING` (72 px: the whole width) | `x: 0, y: 7` | `#FFF1D6FF` |
| Bell | `bell` | `images/bell_off.png` | `x: 65, y: 0` | |

`LEAVE` is drawn from nothing (the rule about Back in section 3), and so is the screen it goes back to.

### The animation

One element at a time, `{ id: "an_<section>", type: "animation", path: "animations/alarm.anim", section, loop,
x: 0, y: 0 }`. A new section needs a new element id: draw the new one, clear the old. In another theme the `path`
is that theme's file (section 17); its sections and frames are the same.

| When | Section | Loop |
| --- | --- | --- |
| `RING`, stages 1 and 2 | `ring` | yes |
| `RING`, stages 3 and 4 | `ring_loud` | yes |
| `SNOOZE` | `snooze` | yes |
| `long` of Start or OK in `RING` or `SNOOZE` | `hold` | no; its last frame (a full gold bar) stays |
| `DONE` | `done` | no; its last frame (the sun) stays until `done_ms` |

`hold` fills its bar in 480 ms and `DONE` comes about 600 ms after `long`. The draw of `hold` takes 100 to
330 ms of that, so the bar is somewhere between half and all the way when `done` takes over with a full bar: it
reads as the bar snapping shut. In `CLOCK`, `CARD`, `EDIT` and `LEAVE` there is no animation: nothing moves on a
clock at rest.

## 10. Back display, 160x80, gray

Everything stays in x 0..136 (asserted for every text). Colors: bright `#FFFFFFFF`, plain `#AAAAAAFF`, quiet
`#777777FF`. All elements have `display: "back"`. The front display is enough by itself; the back one adds the
list of alarms and says which key does what.

| Element | Id | What | Where |
| --- | --- | --- | --- |
| Picture | `b_pic` | image `images/back_bell.png` (33x33), `back_zz.png` (36x14) or `back_sun.png` (39x39) | `x: 0, y: 0` |
| Title | `b_t` | text `bold`, bright | `x: 40, y: 0` (`CLOCK`, `LEAVE`: `x: 0`) |
| Right of the title | `b_r` | text `bold`, bright, `align: top_right` | `x: 137, y: 0` |
| Lines under the title | `b_l1`, `b_l2` | text `normal`, plain | `x: 40, y: 12` and `y: 23` |
| Three lines at the bottom | `b_k0`, `b_k1`, `b_k2` | text `small` | `x: 0`, `y: 48`, `59`, `70` |
| The alarms of `CLOCK`, `i` = 0..2 | `b_n<i>`, `b_h<i>`, `b_d<i>`, `b_s<i>` | text `normal`: number, time, days, `ON` / `OFF` | `x: 0`, `12`, `56`, and `137` with `align: top_right`; `y: 14`, `25`, `36`. On: bright, off: quiet |
| The snooze's countdown | `b_cd` | `countdown`, plain | `x: 40, y: 12` |

| State | Picture | Title | Under it | `b_k0` | `b_k1` | `b_k2` |
| --- | --- | --- | --- | --- | --- | --- |
| `CLOCK` | none | `SAT 5 DEC` | the three alarms | plain: `NEXT: IN 10 H 15 MIN`, `NEXT: IN 45 MIN`, `NEXT: IN 4 D 11 H`, or `NO ALARM IS ON`; after a ring nobody answered `RANG AT 07:30: NO ANSWER` until a key | quiet: `WHEEL = THE ALARMS` | quiet: `LEAVE IT OPEN TO RING` |
| `CARD` | bell | `ALARM 1`, right `ON` or `OFF` | `07:30  MON-FRI`, `CHIME` | quiet: `START = ON / OFF` | `OK = SET THE TIME` | `WHEEL = OTHER ALARMS` |
| `EDIT` | bell | `ALARM 1` | the same two lines, changing with the wheel | plain: `WHEEL = THE HOUR` (`MINUTE`, `DAYS`, `SOUND`) | `OK = NEXT: MINUTE` (`DAYS`, `SOUND`; last field: `OK = DONE`) | `START = DONE` |
| `RING` | bell | `WAKE UP` | the alarm's time | none | bright: `ANY KEY = SNOOZE 5 MIN` | bright: `HOLD START OR OK = OFF` |
| `SNOOZE` | Zs | `SNOOZE` | the countdown | none | bright: `WHEEL = MORE OR LESS` | bright: `HOLD START OR OK = OFF` |
| `DONE` | sun | `GOOD MORNING` (from 04:00), `GOOD AFTERNOON` (from 12:00), `GOOD EVENING` (from 18:00) | none | none | plain: `NEXT: SUN 09:00` or `NO ALARM IS ON` | none |
| `LEAVE` | none | `CLOSE?` | none | plain: `A CLOSED APP CANNOT RING` | `BACK AGAIN = CLOSE` | `ANY OTHER KEY = STAY` |

The back display is drawn with the front one, in the same request, and only when something on it changed. In
`CLOCK` that is once a minute (`b_k0`) at most. During a ring it is drawn once.

## 11. Colors and LED

These are the colors of the default theme, `classic`. A color belongs to a role, and the setting `theme` gives
the first, second, fifth and sixth role other colors (section 17); off and the night are the same in every theme.

| Use | Role | Color in `classic` |
| --- | --- | --- |
| The time by day and while an alarm rings (set `w`); `ALARMS WON'T RING` | `time` | `#FFF1D6FF`, a warm white |
| An alarm that is on: its digits (set `a`), its bell, the next alarm on the clock, the value being chosen, how long until it rings | `accent` | `#FFB000FF` |
| Off, not being set, captions (set `d`) | `dim` | `#8C7C6CFF` |
| The night clock (sets `n` and `r`, `bell_n`, its texts) | `night` | `#D02000FF` |
| Snooze: its minutes (set `s`), `MIN`, the countdown | `snooze` | `#6EA8FFFF` |
| The cursor | `cursor` | `#FFFFFFFF` |

Amber is the alarm's color everywhere and white the clock's: a card can not be taken for the time. Blue is only
ever the snooze. The palette of the animation is in section 14. In every theme the same holds for its `accent`,
`time` and `snooze`.

| LED (`led_notification_color` on a draw) | Color | When |
| --- | --- | --- |
| Ringing | `#FFB000FF` | on the draw that starts `RING`, and again every `led_every_ms` (6 s) from the ring's own chain, by sending one element again |
| Snoozed | `#3060FFFF` | once, on the draw that starts `SNOOZE` |
| Alarm off | `#FFD23FFF` | once, with `DONE` |
| An alarm switched on | `#00FF60FF` | once |

No LED at any other time: the bar stands beside a bed. The first three follow the theme (section 17); the green
of an alarm switched on does not.

## 12. Sounds

Twelve files, 568 KB, listed in section 14 with their lengths (the code needs them: `AudioStop` with nothing
playing fails). `AudioPlay({ application_name, path: "sounds/<name>.snd" })`.

- `<tone>_soft.snd`, `<tone>_loud.snd` for `chime`, `birds`, `beeps`, `rise`: the ring (section 6). The soft one
  is also the preview in the edit.
- `on.snd`: an alarm is switched on. `off.snd`: switched off on its card.
- `snooze.snd`: the alarm is snoozed, by a key or by itself.
- `stop.snd`: the alarm is switched off by a hold.

The soft files peak at 0.25 of full scale and are nearly pure tones; the loud ones peak at 0.92 and have the
overtones a small speaker turns into loudness. That is 11 dB between them before the overtones. The four small
sounds peak at 0.36: there may be somebody else in the room. There is no sound for a wheel step, a field or a
card: each `AudioPlay` blocks the keys for 100 to 330 ms.

There is no setting to silence the small sounds, and the alarm itself can not be silenced. The bar's own volume
applies to all of them; the app does not change it.

## 13. Saved, and settings

### Saved (`localStorage`, one key, `alarm`)

```json
{"v":1,"a":[[7,30,1,0,1],[9,0,2,1,1],[13,0,3,2,0]],"card":0,"sn":1796542500,"si":0,"sr":1}
```

`a`: the three alarms as `[hour, minute, days, sound, on]`; `days` 0..3 is `DAILY`, `MON-FRI`, `SAT-SUN`, `ONCE`;
`sound` 0..3 is `chime`, `birds`, `beeps`, `rise`. `card`: the card last seen. `sn`: the second the running
snooze ends, 0 for none; `si`: the alarm that is snoozing; `sr`: how many rings in a row nobody answered.

Written when an alarm is switched on or off, when an edit is left, when a `ONCE` alarm rings (it is off from
then on), when a snooze begins, 1 s after the wheel changed it, and when it ends. Never on a timer, and not
"on quit": the firmware may close the app without a word. `card` goes along with the next of these writes; a
turn of the wheel alone writes nothing.

First run: `07:00 DAILY chime`, `09:00 SAT-SUN birds`, `13:00 ONCE beeps`, all off.

### Settings (`src/appmeta/settings.json`)

| Field | Type | Label | Options / default |
| --- | --- | --- | --- |
| `clock24` | boolean | 24-hour clock | default `true` |
| `date` | boolean | Show the date | default `false`. Description: "The weekday and the day of the month beside the time: SUN 6." |
| `seconds` | boolean | Show seconds | default `false`. Description: "Small, beside the time, by day. At night the clock stands still. The BUSY Bar draws about once a second, so a second can come late or be skipped." |
| `blink` | boolean | Blinking colon | default `false`. Description: "The colon is lit for a second and dark for a second, by day. At night it stays lit." |
| `snooze` | enum | Snooze | `3`, `5` (default), `9`, `10`, `15` "minutes". Description: "How long a snooze lasts. While it runs, the wheel makes that one snooze longer or shorter." |
| `night` | enum | Dim the clock at night | `22-7` "22:00 to 07:00" (default), `20-8` "20:00 to 08:00", `always` "Always", `never` "Never". Description: "At night the clock is red and nothing on it moves. Any key lights it up for ten seconds." |
| `night_bold` | boolean | Bold digits at night | default `false`. Description: "Off: thin digits, which give half the light in a dark room. On: the bold digits of the day, in the night's red." |
| `theme` | enum | Color theme | `classic` "Classic (amber)" (default), `ice` "Ice (cyan)", `mint` "Mint (green)", `rose` "Rose (pink)", `grape` "Grape (violet)". Description: "The colors of the clock by day. At night it is red in every theme." |
| `min_step` | enum | Minutes are set in steps of | `5` "5 minutes" (default), `1` "1 minute" |

The file, ready to copy, is `settings` in `clock.json`. Nine settings: five for the alarms and the look, and four
for what the clock shows (section 18), all four off until someone wants them. The alarms themselves are set on
the bar, never here. `version` is 3: `theme` came after version 1, and `date`, `seconds`, `blink` and
`night_bold` after version 2. A bar that has the app's settings saved keeps them as they are, without the new
fields, until the version changes. With a new version the bar sets the app's settings back to their defaults
once (snooze, night, the theme and the rest have to be chosen again); the alarms are in `localStorage` and stay.
Raise `version` again when a field is added later.

Manifest: `name` "Five More", `description` "A minimal alarm clock: tap to snooze, turn the wheel for more.".
The heap's default 128 KiB is enough: the code holds three alarms and one screen of elements.

## 14. Tables

### Sections of `alarm.anim`

72x16, 25 fps, 230 frames, 9 colors, 5036 bytes. Every theme has such a file, with the same sections and frames
(section 17).

| Section | Frames (first..last) | Count | Length | Kind | Bytes | What it shows |
| --- | --- | --- | --- | --- | --- | --- |
| `ring` | 0..49 | 50 | 2000 ms | loop | 1126 | an alarm rings, stages 1 and 2: the bell swings four times and hangs still; the line under the time glows with it |
| `ring_loud` | 50..74 | 25 | 1000 ms | loop | 1823 | stages 3 and 4: the bell shakes hard, arcs on both sides, a comet runs along the line |
| `snooze` | 75..149 | 75 | 3000 ms | loop | 577 | snoozing: a Z, a second, a third, one a second |
| `hold` | 150..169 | 20 | 800 ms | one-shot | 460 | a button is held: the bell goes dark, a bar fills under the time in 480 ms and turns gold |
| `done` | 170..229 | 60 | 2400 ms | one-shot | 904 | the alarm is off: the bar runs into the side column and the sun comes up; the last frame stays |

### Palette of the animation

| Role | Color in `classic` | Use |
| --- | --- | --- |
| `accent` | `#FFB000FF` | the bell, the line under the time while the bell swings |
| `shine` | `#FFE27AFF` | the bell's shine and clapper, the gentle sound arcs, the comet of the loud line (and the small bell's shine in `bell_on.png`) |
| `loud` | `#FFD23FFF` | the bell of the loud stages |
| `loud_shine` | `#FFF0A8FF` | the loud bell's shine and clapper |
| `hot` | `#FF5A1EFF` | the sound arcs of the loud stages |
| `cursor` | `#FFFFFFFF` | the bar that fills while a button is held |
| `snooze` | `#6EA8FFFF` | the newest Z of a snooze |
| `snooze_low` | `#3D62B8FF` | low: the Zs already up |
| `low` | `#8A4A00FF` | low: the line between two rings, the silenced bell while a button is held |
| `sun` | `#FFD23FFF` | the sun, and the full bar of a hold |
| `sun_core` | `#FFF0A8FF` | the heart of the sun |
| `ray` | `#FFE27AFF` | the sun's rays |

Twelve roles, nine colors in `classic` (the sun shares the loud bell's three). The colors of the other themes
are in section 17.

### Digit sets

| Set | Color | Files | Use |
| --- | --- | --- | --- |
| `w` | `#FFF1D6FF` | `dw0.png` .. `dw9.png`, `cw.png` | the time by day, and while an alarm rings, snoozes or is switched off |
| `a` | `#FFB000FF` | `da0.png` .. `da9.png`, `ca.png` | an alarm that is on; the field being set |
| `d` | `#8C7C6CFF` | `dd0.png` .. `dd9.png`, `cd.png` | an alarm that is off; the field not being set |
| `s` | `#6EA8FFFF` | `ds0.png` .. `ds9.png` | the minutes of a snooze |
| `n` | `#D02000FF` | `dn0.png` .. `dn9.png`, `cn.png` | the time at night: thin strokes, red only |
| `r` | `#D02000FF` | `dr0.png` .. `dr9.png`, `cr.png` | the time at night with the setting `night_bold`: the bold shapes in the night's red |

Every digit fills its 9x13 cell but `1`, which stands in the same cell, so the digits never move. Any two digits
of a set differ in at least seven pixels (asserted).

### Pictures

| File | Size | What |
| --- | --- | --- |
| `src/images/d<set><0-9>.png` | 9x13 RGBA | the clock's digits, 6 sets of ten (w, a, d, s, n, r); the sets w, a, s in the default theme's colors |
| `src/images/c<set>.png` | 2x13 RGBA | the colon of the sets w, a, d, n, r |
| `src/images/bell_on.png` | 7x7 RGBA | the bell beside the time: an alarm is on (the default theme's) |
| `src/images/<theme>_d<w, a or s><0-9>.png`, `<theme>_cw.png`, `<theme>_ca.png`, `<theme>_bell_on.png`, `<theme>_bell_s.png` | as above and below | the same 34 pictures in the colors of each other theme (`ice`, `mint`, `rose`, `grape`): section 17 |
| `src/images/bell_off.png` | 7x7 RGBA | the hollow bell: no alarm is on, or this alarm is off |
| `src/images/bell_n.png` | 5x5 RGBA | the bell of the night clock |
| `src/images/bell_s.png` | 5x5 RGBA | the bell before the next alarm when the clock also shows the date or seconds (the default theme's; one per theme): section 18 |
| `src/images/bell_soff.png` | 5x5 RGBA | the same, solid, in the dim gray: before OFF |
| `src/images/back_bell.png` | 33x33 gray + alpha | the bell, for an alarm's card, the edit and the ring |
| `src/images/back_zz.png` | 36x14 gray + alpha | the three Zs of a snooze |
| `src/images/back_sun.png` | 39x39 gray + alpha | the sun, when an alarm was switched off |
| `src/appmeta/icon_front_8x8.png` | 8x8 RGBA | the app's icon on the front display: the bell |
| `src/appmeta/icon_back_11x11.png` | 11x11 gray + alpha | the app's icon on the back display: the bell in white |

209 pictures in `src/images`, 25 KB together: 73 of the default theme and the back display (9 KB), and 34 for
each of the four other themes. Thirteen of the default theme's came with section 18 (the set `r` and its colon,
`bell_s.png`, `bell_soff.png`), and one more per other theme (`bell_s.png`). The icons are drawn at their own size, every lit pixel fully opaque
and bright; the back pictures use only the 16 grays and alpha 0 or 255 (asserted).

### Sounds

12 files, 581238 bytes.

| File | Length | Peak | When | Character |
| --- | --- | --- | --- | --- |
| `chime_soft.snd` | 750 ms | 0.25 | the CHIME alarm in its first two stages, and its preview in the edit | two bell notes, falling: ding, dong |
| `chime_loud.snd` | 750 ms | 0.92 | the CHIME alarm from its third stage on | the same bell with its upper partials and a small second bell an octave up |
| `birds_soft.snd` | 650 ms | 0.25 | the BIRDS alarm in its first two stages, and its preview in the edit | four chirps, each a quick upward whistle |
| `birds_loud.snd` | 750 ms | 0.92 | the BIRDS alarm from its third stage on | six chirps, closer together, with an overtone, the last one falling |
| `beeps_soft.snd` | 560 ms | 0.25 | the BEEPS alarm in its first two stages, and its preview in the edit | four short round beeps, a pure tone |
| `beeps_loud.snd` | 560 ms | 0.92 | the BEEPS alarm from its third stage on | the same four beeps a fifth higher, with an edge |
| `rise_soft.snd` | 750 ms | 0.25 | the RISE alarm in its first two stages, and its preview in the edit | four marimba notes going up: C E G C |
| `rise_loud.snd` | 750 ms | 0.92 | the RISE alarm from its third stage on | the same four notes with the bar's knock and its bright overtone |
| `on.snd` | 160 ms | 0.36 | an alarm is switched on (Start on its card, or leaving the edit) | two quick notes going up |
| `off.snd` | 160 ms | 0.36 | an alarm is switched off (Start on its card) | the same two notes going down |
| `snooze.snd` | 250 ms | 0.36 | the alarm is snoozed | a soft low slide down, a yawn |
| `stop.snd` | 500 ms | 0.36 | the alarm is switched off after ringing (a button held) | three warm notes going up, the last one held |

Every file starts and ends at zero, and the peaks are checked against the files as written (asserted).
`tools/sounds/*.wav` are the same sounds for a computer.

### Times (`timing` in `clock.json`)

| Name | Value | What |
| --- | --- | --- |
| `tick_ms` | 1000 | the alarms are checked this often; nothing is drawn unless the minute changed |
| `late_ms` | 300000 | an alarm found due later than this is skipped, not rung |
| `card_idle_ms` | 10000 | a card goes back to the clock after this long without a key |
| `edit_idle_ms` | 20000 | an edit is saved and closed after this long without a key (the alarm is not switched on) |
| `awake_ms` | 10000 | at night the clock is in its day colors this long after a key |
| `leave_ms` | 4000 | the question before closing stays this long |
| `done_ms` | 3000 | the sun stays this long, then the clock is back |
| `armed_ms` | 3000 | an alarm just switched on shows the time until it rings this long |
| `snooze_view_ms` | 3000 | the snooze's minutes stay this long after the snooze began or the wheel turned |
| `save_after_ms` | 1000 | a snooze changed by the wheel is saved this long after the last step |
| `preview_after_ms` | 350 | a sound chosen by the wheel is played this long after the last step |
| `wheel_burst_ms` | 600 | wheel steps this soon after the snooze's draw resolved belong to the step that snoozed |
| `wheel_after_ok_ms` | 200 | a wheel step this soon after an OK press is the click's own wobble |
| `start_guard_ms` | 500 | a Start press this soon after the one that closed an edit is the same press |
| `press_timeout_ms` | 1500 | a press on a ringing alarm with nothing after it: snooze |
| `stop_repeats` | 4 | a hold switches the alarm off on this `repeat` after `long`: about 0.9 s |
| `led_every_ms` | 6000 | while ringing, the LED is asked to blink again this often |
| `audio_guard_ms` | 60 | `AudioStop` only while now < the play's start + the file's length - this |
| `second_after_ms` | 30 | with seconds or the blinking colon on, the clock is drawn this long after every full second (section 18) |

### Widths of the texts

| Text | Font | Columns it lights |
| --- | --- | --- |
| `DAILY` | `small` | 19 |
| `MO-FR` | `small` | 23 |
| `SA-SU` | `small` | 22 |
| `ONCE` | `small` | 19 |
| `DAILY` | `bold` | 31 |
| `MON-FRI` | `bold` | 46 |
| `SAT-SUN` | `bold` | 46 |
| `ONCE` | `bold` | 27 |
| `CHIME` | `bold` | 34 |
| `BIRDS` | `bold` | 32 |
| `BEEPS` | `bold` | 32 |
| `RISE` | `bold` | 24 |
| `RINGS IN` | `small` | 30 |
| `23H 59M` | `bold` | 49 |
| `23 HOURS` | `bold` | 53 |
| `6D 23H` | `bold` | 39 |
| `MIN` | `bold` | 22 |
| `12:30P` | `small` | 21 |
| `PM` | `small` | 10 |
| `CLOSE?` | `bold` | 39 |
| `ALARMS WON'T RING` | `small` | 72 |
| `20:00` | `small` | 17 |
| `OFF` | `small` | 14 |
| `00` (seconds) | `small` and `tiny` | 7 |
| `PM` | `tiny` | 9 |
| `SUN`, `MON`, `TUE`, `WED`, `THU`, `FRI`, `SAT` | `small` | 14, 15, 13, 15, 13, 11, 13 |
| `20`, `31`, `1` (the day of the month) | `small` | 7, 6, 2 |

The side column is 24 px wide. The widths are from busy-lib's font maps (checked against `node_modules`). The
cursor under a choice of days or sound takes its `width` from this table. A width here is the columns a text
lights: one less than busy-lib's `textWidth`, which counts the dark column after the last letter too.

## 15. What to build first

The whole of it is seven states and one animation element, and it has to be done by Dec 6. In this order, each
step leaves something that works:

1. **The clock and the alarms' ring:** `CLOCK` by day, the three cards, `EDIT` hour and min, Start on / off,
   saving, the tick of section 5.
2. **Ringing:** the four stages with the alarm's tone, silence on `press`, snooze on a tap, off on a hold with
   `hold` and `done`, the wheel in `SNOOZE` with its length view and the countdown.
3. **`LEAVE`**, and the back display.
4. `EDIT` days and sound (with the preview), the night clock.
5. The 12-hour clock, the time until an alarm rings after it was switched on (`armed_ms`), the ring that
   snoozes itself and gives up, the LED.
6. The color themes (section 17): the code of steps 1 to 5 is the theme `classic` as it stands.

If step 4 has to go, every alarm is `DAILY` with the tone of its number (`chime`, `birds`, `beeps`), OK after
the minute is "done", and nothing else in this document changes. If step 5 has to go, drop the setting `clock24`.

## 16. To check on the bar

Checked on the emulator (firmware 1.5.1) on Dec 5, by drawing over its HTTP API: the rows of `small` and `bold`
text at the `y` values used here; `align: top_right` (the letters end two columns left of `x`); a rectangle one
px high; `ALARMS WON'T RING` filling x 0..71; the `countdown` element in the `small` digits at its `x`, `y`,
and that drawing it again under the same id with another `timestamp` moves it, to a later end and to an earlier
one. Not checked anywhere yet: the pictures and the animation on a display, and the sounds, which nobody has
heard (`tools/sounds/*.wav` play on a computer). (Since this was written the app has run on the real bar in
the default theme: it rang, the wheel changed the snooze, the countdown ran.) What only the real bar can say:

1. **A night open.** That the app is still in front after eight hours with no key, that the display did not go
   to sleep, and what a BUSY session started by a schedule does to it. If the bar closes it, this is not an
   alarm clock yet, and a helper on the computer has to open it again (as Unglue's `nudge.mjs` does).
2. **The bar's volume.** How loud `<tone>_soft` (peak 0.25) is at the volume the bar is usually at, and whether
   anything is heard when the bar's volume is 0. If the soft file is too quiet to matter, raise `SOFT_PEAK` in
   `make_sounds.py`; if stage 4 is not loud enough to wake anyone, that is the bar's volume and the README has
   to say so.
3. **The night's red.** Whether `#D02000` in thin digits is calm in a dark room and still readable from the
   bed. It is one constant (`NIGHT` in `make_art.py`). The same for `#8C7C6C` (off, not being set): it has to
   read as "dimmer than amber", not as off.
4. **The LED.** Whether it keeps blinking after one draw or blinks once per draw. If it keeps blinking, send it
   once and set `led_every_ms` aside; then also check that the draw of `SNOOZE` or `DONE` stops it.
5. **A hold.** That OK gives `long` after about 300 ms and `repeat` every 150 ms as Start does, and that four
   repeats feel like "about a second". `stop_repeats` is the number to turn.
6. **`AudioStop` at the `press`.** That a phrase is cut at once, and that the guard (`audio_guard_ms`) never
   lets a stop through when the phrase has just ended.
7. **Click wobble:** whether pressing OK ever turns the wheel a step. If never, set `wheel_after_ok_ms` to 0.
8. **A digit swapped in place:** that an image drawn again under the same id with another `path` replaces the
   old one without a flash (Unglue does this on the back display).
9. **A one-shot that has ended keeps its last frame** (`hold`, `done`), as Throwdown and Morsel rely on.
10. **`getDay()` and `getHours()`** are the bar's local time, and `new Date(y, m, d, h, min)` is local too.
    Unglue's clock uses the first two; `nextDue` needs the third.
11. **A snooze turned to 60** shows `59:59`, never `01:00:00` (it is set to 3599 s for that).
12. **The four other themes on the LEDs.** Only `classic` has been on the real display. For each of `ice`,
    `mint`, `rose` and `grape`: that the clock's tinted white still reads as white beside the alarm's color;
    that the alarm's color and the snooze's are told apart at a glance (`ice` and `rose` share one lavender);
    that the two low colors (the line between two rings, the Zs already up) are seen at all and are not as
    bright as the rest; and that the LED strip shows the theme's three colors as the display does. Every color
    is one constant in the theme's entry in `make_art.py`.
13. **209 pictures.** The emulator's build and its catalog check took the 192 there were before section 18, and
    the package grew by 10 KB with the themes. Whether the bar installs 153 more small files than the first
    version had as quickly as before, and has the room for them, only an install on the bar says. If it does
    not: drop a theme (one entry in `THEMES`), not a picture.
14. **Section 18** has its own list: the `tiny` font and a draw every second are new to this app.

## 17. Themes

The setting `theme` chooses the colors of the front display. A theme changes colors and nothing else: every
screen lights exactly the same pixels in every theme (asserted), and no position, element id, time or sound
depends on it. The back display is gray and the same in all of them. `tools/sheets/themes.png` shows nine
screens in each theme.

| `theme` | Label in the settings | Prefix of its pictures | Its animation | Bytes | Look |
| --- | --- | --- | --- | --- | --- |
| `classic` | Classic (amber) | none | `animations/alarm.anim` | 5036 | a warm white clock, amber alarms, a blue snooze, a golden sun: the palette the clock was drawn in |
| `ice` | Ice (cyan) | `ice_` | `animations/alarm_ice.anim` | 5036 | a winter morning: a cool white clock, cyan alarms, a lavender snooze, a pale sun with icy rays |
| `mint` | Mint (green) | `mint_` | `animations/alarm_mint.anim` | 5036 | fresh: a greenish white clock, mint green alarms, a sky blue snooze, lime arcs when it gets loud |
| `rose` | Rose (pink) | `rose_` | `animations/alarm_rose.anim` | 5036 | soft: a rosy white clock, pink alarms, a lavender snooze, a peach sun |
| `grape` | Grape (violet) | `grape_` | `animations/alarm_grape.anim` | 5036 | dusk: a lavender white clock, violet alarms, a teal snooze, magenta arcs, a golden sun with lilac rays |

`classic` is the default and is the clock as it was before there were themes: its files have the names they had
and are the same bytes (two hashes in `make_art.py` check it). Code that knows nothing of themes still runs.

Five and not six: a sixth, orange, was drawn and dropped, because on LEDs its alarms were too close to the amber
of `classic` and to the night's red (the generator refuses two themes whose alarm colors are that alike).

### The roles

A theme gives a color to each role. The code draws with the first six; the others are only in the animation and
in `bell_on.png`.

| Role | `classic` | `ice` | `mint` | `rose` | `grape` |
| --- | --- | --- | --- | --- | --- |
| `time` (code) | `#FFF1D6` | `#E4F3FF` | `#EAFFE6` | `#FFEDEA` | `#F0E6FF` |
| `accent` (code) | `#FFB000` | `#35D0FF` | `#4DFF88` | `#FF5FA2` | `#B56BFF` |
| `snooze` (code) | `#6EA8FF` | `#A98BFF` | `#6EC6FF` | `#A98BFF` | `#3DE0C8` |
| `dim` (code) | `#8C7C6C` in every theme | | | | |
| `night` (code) | `#D02000` in every theme | | | | |
| `cursor` (code) | `#FFFFFF` | `#FFFFFF` | `#FFFFFF` | `#FFFFFF` | `#FFFFFF` |
| `shine` | `#FFE27A` | `#C4F2FF` | `#C8FFD8` | `#FFC4DC` | `#E0C8FF` |
| `loud` | `#FFD23F` | `#A8ECFF` | `#A6FFC0` | `#FF9AC4` | `#D4A6FF` |
| `loud_shine` | `#FFF0A8` | `#FFFFFF` | `#FFFFFF` | `#FFE4EE` | `#FFFFFF` |
| `hot` | `#FF5A1E` | `#4D8CFF` | `#E6FF3D` | `#FF3D5A` | `#FF4FD8` |
| `low` | `#8A4A00` | `#1C6A8A` | `#1E8A46` | `#8A2E54` | `#5A2E8A` |
| `snooze_low` | `#3D62B8` | `#5F4AB8` | `#3D6EB8` | `#5F4AB8` | `#2EB8A4` |
| `sun` | `#FFD23F` | `#FFF3B0` | `#FFE27A` | `#FFC46B` | `#FFD86B` |
| `sun_core` | `#FFF0A8` | `#FFFFFF` | `#FFF8D0` | `#FFF0D0` | `#FFF6D8` |
| `ray` | `#FFE27A` | `#C4F2FF` | `#C8FFD8` | `#FFC4DC` | `#E0C8FF` |
| LED, ringing | `#FFB000` | `#35D0FF` | `#4DFF88` | `#FF5FA2` | `#B56BFF` |
| LED, snoozed | `#3060FF` | `#A98BFF` | `#6EC6FF` | `#A98BFF` | `#3DE0C8` |
| LED, alarm off | `#FFD23F` | `#FFF3B0` | `#FFE27A` | `#FFC46B` | `#FFD86B` |
| LED, an alarm switched on | `#00FF60` | `#00FF60` | `#00FF60` | `#00FF60` | `#00FF60` |

What each role is used for is in sections 11 and 14, and in `themes.roles` of `clock.json`. In the code the
colors named `white`, `amber` and `blue` are the roles `time`, `accent` and `snooze`. The LED colors are the
theme's `accent`, `snooze` and `sun` (`classic` keeps the deeper blue it had for the snooze).

The sun is warm in every theme, also in `ice`: it is the one thing on this clock that is a picture of something,
and a blue sun is not a sun.

### What no theme changes

- **The night is red in every theme.** A theme is a taste; the night's color is there for a reason. Red light
  disturbs eyes that are used to the dark, and sleep, least; blue and green light do it most, and the colors
  of the other themes are made of those. Red is also the dimmest a pixel can be made here: one LED of the three, in thin digits. And the night's
  red is one of the two colors that can only be judged on the real bar in a dark room (section 16), so one red
  is checked once and not five times. The setting's description says so: "At night it is red in every theme."
  A key at night still lights the clock in the theme's day colors for `awake_ms`, and a snooze at night keeps
  the theme's Zs and countdown beside the red time, as `classic` always did.
- **Off is the same gray in every theme** (`dim`: an alarm that is off, the field not being set, captions,
  the hollow bell). Off is not a color of the theme, it is the lack of it; and a tinted gray on LEDs turns into
  a dull version of the theme's color, which reads as "on, but weak".
- The back display, the icons, the sounds, and the green LED of an alarm switched on.

### The files

The firmware's `image` element has an `opacity` and no tint, and the digits can not be text (section 1: the
large fonts have a narrow `1`). So a picture that shows a theme's color exists once per theme:

| Pictures | Per theme or shared | Path |
| --- | --- | --- |
| The digits of the sets `w`, `a`, `s` (30), the colons `cw` and `ca`, `bell_on.png`, `bell_s.png`: 34 pictures | one of each per theme | `images/<prefix><name>`: `images/dw3.png` in `classic`, `images/ice_dw3.png` in `ice` |
| The digits of the sets `d`, `n` and `r` (30), the colons `cd`, `cn` and `cr`, `bell_off.png`, `bell_n.png`, `bell_soff.png`: 36 pictures | shared | `images/<name>` |
| `back_bell.png`, `back_zz.png`, `back_sun.png` | shared | `images/<name>` |
| The animation | one per theme | `animations/alarm.anim` in `classic`, `animations/alarm_<theme>.anim` in the others |

The four other themes add 136 pictures (16 KB) and four animations (20 KB) to `src`. With the 132 there were
before section 18 the package grew by 10 KB (449 KB to 459 KB, measured by packing the same build with and
without them: the sounds are nearly all of it). A themed picture's name has at most 7 letters, because
`images/grape_bell_on.png` is as long as a path may be here (24): hence `bell_s`.
The heap should not notice: a screen has the same elements as before, and the code gains one small table of
colors. That is reasoning, not a measurement; watch the heap's peak once after the change.

### What the code changes

Nothing but which color and which file. No element id, position, section, time or sound changes.

1. **Settings.** `src/appmeta/settings.json` gets the field `theme` and `version` 2 (copy `settings` from
   `clock.json`). `readSettings` reads `theme`; a value that is no theme's key is `classic`.
2. **A table of the themes** in the code, from `themes.list` of `clock.json`: for each key its `prefix`, its
   `anim`, the colors `time`, `accent`, `snooze`, `cursor`, and the LED colors `ring`, `snooze`, `done`.
3. **Colors.** Where the code draws with `C.white`, `C.amber`, `C.blue` and `C.cursor` it draws with the
   theme's `time`, `accent`, `snooze` and `cursor`. `C.dim`, `C.night` and the grays of the back display stay
   constants. `LED.ring`, `LED.snooze` and `LED.done` come from the theme; `LED.armed` stays.
4. **Pictures.** The path of a digit of the sets `w`, `a` and `s`, of the colons `cw` and `ca`, and of
   `bell_on.png` (and `bell_s.png`, section 18) gets the theme's prefix: `images/${prefix}d${set}${digit}.png`
   when the set is `w`, `a` or `s`, `images/${prefix}c${set}.png` when it is `w` or `a`,
   `images/${prefix}bell_on.png`. The sets `d`, `n` and `r`, `cd`, `cn`, `cr`, `bell_off.png`, `bell_n.png` and
   `bell_soff.png` never get one.
5. **The animation.** `path` is the theme's `anim` wherever it is `animations/alarm.anim` now.

The settings are read when the app starts, so a theme chosen while the app is open shows the next time it is
opened, like every other setting. Nothing of the theme is saved by the app.

### The rules the generator checks

For every theme, in `check_themes` and while it draws `themes.png`:

- Everything that has to be read has one channel at `D0` or more: on the LEDs a dark color is as good as off.
  Nothing leans on the blue LED alone (red or green is at least `60`).
- The two low colors have their strongest channel between `8A` and `B8`, the band of the two that `classic` has.
- `time`, `accent` and `snooze` are three different mixes of the LEDs (at least 0.35 apart, each channel taken
  as a share of the strongest), and the `accent` is that far from the night's red.
- The `time` is the pale one (its weakest channel at `90` or more) and gives the most light; the `accent` is
  the saturated one (its weakest channel at `70` or less).
- `dim` is at most 0.6 of the `accent`'s level; the loud bell is not the gentle bell, and its arcs are not the bell.
- The alarm colors of two themes are at least 0.3 apart: no two themes look alike on a card.
- A theme's pictures and frames have the shapes of the default's, pixel for pixel, and each screen shows only
  the colors of the roles it is made of.
- The default theme's animation and pictures are the ones the clock had before there were themes.

## 18. The clock: date, seconds, a blinking colon, bold night digits, and its place

Four settings came after the rest, all for `CLOCK`, all off until someone switches them on. And the clock
moved: it stood at x 0 whatever was beside it, so at night with no alarm on, the time ended at x 45 and the
right third of the display was dark. Now the time and its side column stand in the middle together.

Nothing else changes. Cards, the edit, `RING`, the hold, `DONE` and `LEAVE` are as sections 3 to 9 say, and
the time is at x 0 in all of them, the clock view of `SNOOZE` included: the animation, the Zs and the countdown
are drawn around a time that ends at x 45. The back display is the same too (it has had the date all along).
`tools/sheets/mock-clock.png` shows every combination below.

### The settings

| Field | Label | Default | What it does |
| --- | --- | --- | --- |
| `date` | Show the date | off | the weekday and the day of the month in the side column: `SUN 6`. By day and at night |
| `seconds` | Show seconds | off | the seconds in the side column, drawn once a second. By day only |
| `blink` | Blinking colon | off | the colon is lit in even seconds and dark in odd ones. By day only |
| `night_bold` | Bold digits at night | off | off: the night clock's digits are the set `n` (thin). On: the set `r`, the bold shapes of the day in the night's red, with the colon `cr`. In `CLOCK` and in the clock view of `SNOOZE` |

The descriptions the settings page shows are in section 13 and in `clock.json`.

### What is never given up

- **The next alarm.** Whenever an alarm is on, its time is on the clock, as text, at every combination. It is
  what the clock is for.
- **AM or PM** on a 12-hour clock, as the two letters, at every combination.
- **A night that stands still.** At night (`nightNow`: the night's hours, and no key for `awake_ms`) there are
  no seconds and the colon stays lit, whatever the settings say. A pixel that changes every second in a dark
  room is the first thing a tired eye finds, and a draw every second all night is some thirty thousand
  requests for nobody. A key lights the day's clock for 10 s as before, and for those 10 s the seconds run and the colon
  blinks. With the night set to `Always` that is the only time they show.
- **The date does show at night**, in the night's red: it changes once a day, at midnight.
- **Red only at night**: the date and AM / PM too.

### Three lines

The side column holds up to three lines. From the top:

| Line | What | There when |
| --- | --- | --- |
| `T` | what belongs to the time: the seconds at its left end, AM or PM at its right end | seconds show (the setting is on and it is not night), or the clock is 12-hour |
| `D` | the date: the weekday and the day of the month | the setting `date` is on |
| `A` | the next alarm; by day with no alarm on, `OFF` | an alarm is on; by day always |

| Lines there | Font and rows | `y` |
| --- | --- | --- |
| one or two | `small`, on the two rows every other screen uses: 1..5 and 9..13 | `T` -1. `A` 7. `D` -1, or 7 when `T` is there too |
| three | `T` in `tiny` on rows 0..3, `D` in `small` on rows 5..9, `A` in `small` on rows 11..15 | `T` -1, `D` 3, `A` 9 |

Three lines of `small` need 17 rows (three of 5 and two dark ones between) and the display has 16. So with
three lines the top one is in the firmware's `tiny` font, whose capitals are 4 px high: a `tiny` text at `y` has
them on rows y + 1 .. y + 4. Only the top line may be `tiny`, because of what it holds. The digits of `tiny` are
3x4 and poor (`0` and `8` differ in one pixel): good enough for seconds, which nobody reads twice, and for
`AM` / `PM`, which are letters; not for the date or for an alarm's time, which stay `small` at every
combination.

### Where the clock stands

The side column has a width kept for it, by what it holds, so that the time does not move when a text gets
narrower (`11:11` after `07:30`):

| The side column holds | Width kept (`side`) | Why |
| --- | --- | --- |
| the date (with anything else) | 24 | `MON 20` and `WED 28` light 24 columns |
| seconds, no date, 24-hour clock | 24 | the 5x5 bell, 2 dark columns and `20:00` (17) |
| seconds, no date, 12-hour clock | 21 | `12:30P` (21); the seconds (7), 4 dark columns and `PM` (10) |
| the next alarm or `OFF` alone, 24-hour clock | 17 | `20:00` |
| the next alarm or `OFF`, 12-hour clock | 21 | `12:30P` |
| `AM` / `PM` alone (12-hour clock, night, no alarm, no date) | 10 | `PM` |
| nothing (24-hour clock, night, no alarm, no date) | 0 | the time alone |

```ts
// h: the hour now; night: nightNow(now); alarm: an alarm is on (soonest() >= 0)
const ticking = settings.seconds && !night;                  // the seconds show
const hasT = ticking || !settings.clock24, hasD = settings.date, hasA = alarm || !night;
const three = hasT && hasD && hasA;
const side = hasD ? 24 : ticking ? (settings.clock24 ? 24 : 21) : hasA ? (settings.clock24 ? 17 : 21) : hasT ? 10 : 0;
const timeW = settings.clock24 || shownHour(h, false) >= 10 ? 46 : 35;   // a 12-hour clock has no first digit before ten
const left = Math.floor((72 - timeW - (side ? 2 + side : 0)) / 2);      // dark columns left of everything
const tx = left - (46 - timeW);                                          // x of the first digit's cell
const sx = tx + 48;                                                      // x of the side column
```

- The digits and the colon are at `tx + 0`, `tx + 11`, `tx + 22`, `tx + 26`, `tx + 37`, `y: 1`: section 9's
  places, moved by `tx`. Between the time and the side column are the same 2 dark columns as ever.
- **`tx` can be below zero on a 12-hour clock before ten** (-4 or -6 in the table below): the cell of the first
  digit then starts left of the display, and nothing is drawn in it, because `d0` is not sent before ten. No
  element has an x below 0 (asserted).
- **The time moves only when something else does**: a setting, an alarm switched on or off, night and day (and
  the 10 s after a key at night). The one exception is a 12-hour clock at ten o'clock and at one o'clock, where
  the first digit comes and goes and the clock shifts by 5 or 6 px to stay in the middle. Every digit changes
  in those two minutes anyway (9:59 to 10:00, 12:59 to 1:00), so no picture moves that would otherwise have
  stayed (asserted: one place for the time on a 24-hour clock, two on a 12-hour one, for every combination).
- When the rest is odd the dark column more is on the right.

### What each line holds

Every element here is `align: top_left`, also `ap`, which section 9's cards right-align: its two letters are
the same width whichever they are, so its x is a number.

| Line | Id | What | x | Color by day | At night |
| --- | --- | --- | --- | --- | --- |
| `T` | `sec` | text, the seconds as two digits (`07`, `42`); the line's font | `sx` | `time` | never there |
| `T` | `ap` | text `AM` or `PM`; the line's font | `sx + side - 10` in `small`, `sx + side - 9` in `tiny` | `dim` | `night` |
| `D` | `dw` | text `small`: `SUN`, `MON`, `TUE`, `WED`, `THU`, `FRI`, `SAT` by `getDay()` | `sx` | `dim` | `night` |
| `D` | `dn` | text `small`: `getDate()`, no leading zero | `sx + day_x[getDay()]`, `day_x` = 17, 17, 16, 17, 16, 14, 16 | `dim` | `night` |
| `A` | `nx` | text `small`: the next alarm as before (`07:30`, `7:30A`, `12:30P`), or `OFF` | `sx`, or `sx + 7` after a 5x5 bell | `accent`; `OFF` `dim` | `night` |
| `A` | `bell` | a picture: below | | | |

The date is two elements because as one text `MON 20` lights 25 columns, one more than the side column has.
`day_x` leaves 3 dark columns after the weekday, as a space would, and 2 after `MON` and `WED`, the two that
are 15 px wide. The widest date ends exactly at `sx + 23`.

The line's font is `small` with one or two lines and `tiny` with three. The seconds are one text element at a
fixed x. In `small` a `1` is a column narrower than the other digits, so the second digit stands a column to the
left from :10 to :19; the first never moves. In `tiny` all digits are the same width.

**The bell**, in three cases:

| Case | Picture | Where | `nx` at |
| --- | --- | --- | --- |
| neither the date nor seconds show: the clock as it always was | `bell_on.png`, or `bell_off.png` with `OFF`; at night `bell_n.png`, only with an alarm on | (`sx`, 0); the night's at (`sx + 1`, 1) | `sx` |
| the date or seconds show, and the clock is 24-hour or no alarm is on | `bell_s.png` (5x5, themed), or `bell_soff.png` (5x5, solid, dim gray) with `OFF`; at night `bell_n.png` | (`sx`, the line's first row): `y` 9 with two lines, 11 with three | `sx + 7` |
| the date or seconds show, 12-hour clock, an alarm on | none | | `sx` |

The third case is deliberate. `12:30P` lights 21 of the 24 columns, so no bell fits before it, and the top line
has AM / PM and the seconds. A 5x4 bell for the `tiny` top line was drawn and dropped: at four rows it is a
blob. The time itself says what it is: it is in the alarm's color, it ends in `A` or `P`, and `OFF` with its
gray bell takes its place when no alarm is on. (A hollow 5x5 bell read as a 4 on the bar: Dec 6 it
was made solid.)

### Every combination

x is counted from `sx`; `tx` and `sx = tx + 48` are from the formula above. "Before ten" is a 12-hour clock from
1:00 to 9:59. At night the setting `seconds` changes nothing. The pictures and the fonts are named as the code
names them.

| Clock | `date` | `seconds` | Alarm | Lines | Side width | `tx` | Side column: element, picture or font, x from `sx`, y |
| --- | --- | --- | --- | --- | --- | --- | --- |
| day, 24-hour | off | off | on | A | 17 | 3 | `bell` bell_on 0, 0; `nx` small 0, 7 |
| day, 24-hour | off | off | off | A | 17 | 3 | `bell` bell_off 0, 0; `nx` small 0, 7 |
| day, 24-hour | off | on | on | T A | 24 | 0 | `sec` small 0, -1; `bell` bell_s 0, 9; `nx` small 7, 7 |
| day, 24-hour | off | on | off | T A | 24 | 0 | `sec` small 0, -1; `bell` bell_soff 0, 9; `nx` small 7, 7 |
| day, 24-hour | on | off | on | D A | 24 | 0 | `dw` small 0, -1; `dn` small `day_x`, -1; `bell` bell_s 0, 9; `nx` small 7, 7 |
| day, 24-hour | on | off | off | D A | 24 | 0 | `dw` small 0, -1; `dn` small `day_x`, -1; `bell` bell_soff 0, 9; `nx` small 7, 7 |
| day, 24-hour | on | on | on | T D A | 24 | 0 | `sec` tiny 0, -1; `dw` small 0, 3; `dn` small `day_x`, 3; `bell` bell_s 0, 11; `nx` small 7, 9 |
| day, 24-hour | on | on | off | T D A | 24 | 0 | `sec` tiny 0, -1; `dw` small 0, 3; `dn` small `day_x`, 3; `bell` bell_soff 0, 11; `nx` small 7, 9 |
| day, 12-hour | off | off | on | T A | 21 | 1; before ten -4 | `ap` small 11, -1; `bell` bell_on 0, 0; `nx` small 0, 7 |
| day, 12-hour | off | off | off | T A | 21 | 1; before ten -4 | `ap` small 11, -1; `bell` bell_off 0, 0; `nx` small 0, 7 |
| day, 12-hour | off | on | on | T A | 21 | 1; before ten -4 | `sec` small 0, -1; `ap` small 11, -1; `nx` small 0, 7 |
| day, 12-hour | off | on | off | T A | 21 | 1; before ten -4 | `sec` small 0, -1; `ap` small 11, -1; `bell` bell_soff 0, 9; `nx` small 7, 7 |
| day, 12-hour | on | off | on | T D A | 24 | 0; before ten -6 | `ap` tiny 15, -1; `dw` small 0, 3; `dn` small `day_x`, 3; `nx` small 0, 9 |
| day, 12-hour | on | off | off | T D A | 24 | 0; before ten -6 | `ap` tiny 15, -1; `dw` small 0, 3; `dn` small `day_x`, 3; `bell` bell_soff 0, 11; `nx` small 7, 9 |
| day, 12-hour | on | on | on | T D A | 24 | 0; before ten -6 | `sec` tiny 0, -1; `ap` tiny 15, -1; `dw` small 0, 3; `dn` small `day_x`, 3; `nx` small 0, 9 |
| day, 12-hour | on | on | off | T D A | 24 | 0; before ten -6 | `sec` tiny 0, -1; `ap` tiny 15, -1; `dw` small 0, 3; `dn` small `day_x`, 3; `bell` bell_soff 0, 11; `nx` small 7, 9 |
| night, 24-hour | off | any | on | A | 17 | 3 | `bell` bell_n 1, 1; `nx` small 0, 7 |
| night, 24-hour | off | any | off | none | 0 | 13 | nothing |
| night, 24-hour | on | any | on | D A | 24 | 0 | `dw` small 0, -1; `dn` small `day_x`, -1; `bell` bell_n 0, 9; `nx` small 7, 7 |
| night, 24-hour | on | any | off | D | 24 | 0 | `dw` small 0, -1; `dn` small `day_x`, -1 |
| night, 12-hour | off | any | on | T A | 21 | 1; before ten -4 | `ap` small 11, -1; `bell` bell_n 1, 1; `nx` small 0, 7 |
| night, 12-hour | off | any | off | T | 10 | 7; before ten 1 | `ap` small 0, -1 |
| night, 12-hour | on | any | on | T D A | 24 | 0; before ten -6 | `ap` tiny 15, -1; `dw` small 0, 3; `dn` small `day_x`, 3; `nx` small 0, 9 |
| night, 12-hour | on | any | off | T D | 24 | 0; before ten -6 | `ap` small 14, -1; `dw` small 0, 7; `dn` small `day_x`, 7 |


Worked examples with every element and its x are in `front.clock.examples` of `clock.json`, the numbers of this
section in `front.clock`.

### All of it, as code

The clock's branch of `front()`, with the names `main.ts` has (`image`, `text`, `pic`, `shownHour`, `shortTime`,
`amPm`, `pad2`, `C`). A JavaScript copy of this function (the same lines without the types, the settings
passed in) was run against the generator's element lists for 43008 clocks (every hour, both clocks, day and
night, every setting, eight dates, seven alarms) and gave the same elements each time. `next` is the next alarm (`alarms[soonest()]`) or `null`; `DOW` is `time.ts`'s; add `z_index: 1` as on
the other screens.

```ts
const DAY_X = [17, 17, 16, 17, 16, 14, 16];

function clockFront(out: Element[], h: number, m: number, s: number, wd: number, day: number, night: boolean, next: Alarm | null): void {
  const { clock24 } = settings;
  const alarm = next !== null;
  const ticking = settings.seconds && !night;
  const hasT = ticking || !clock24, hasD = settings.date, hasA = alarm || !night;
  const three = hasT && hasD && hasA;
  const side = hasD ? 24 : ticking ? (clock24 ? 24 : 21) : hasA ? (clock24 ? 17 : 21) : hasT ? 10 : 0;
  const timeW = clock24 || shownHour(h, false) >= 10 ? 46 : 35;
  const left = Math.floor((72 - timeW - (side ? 2 + side : 0)) / 2);
  const tx = left - (46 - timeW), sx = tx + 48;
  const yT = -1, yD = three ? 3 : hasT ? 7 : -1, yA = three ? 9 : 7;
  const font = three ? "tiny" : "small";
  const quiet = night ? C.night : C.dim;

  const set = night ? (settings.nightBold ? "r" : "n") : "w";
  const hh = shownHour(h, clock24);
  if (clock24 || hh >= 10) out.push(image("d0", pic(`d${set}${Math.floor(hh / 10)}`), tx, 1));
  out.push(image("d1", pic(`d${set}${hh % 10}`), tx + 11, 1));
  out.push(image("col", pic(`c${set}`), tx + 22, 1, settings.blink && !night && s % 2 === 1 ? { opacity: 0 } : {}));
  out.push(image("d2", pic(`d${set}${Math.floor(m / 10)}`), tx + 26, 1));
  out.push(image("d3", pic(`d${set}${m % 10}`), tx + 37, 1));

  if (ticking) out.push(text("sec", pad2(s), font, C.white, sx, yT));
  if (!clock24) out.push(text("ap", amPm(h), font, quiet, sx + side - (three ? 9 : 10), yT));
  if (hasD) {
    out.push(text("dw", DOW[wd]!, "small", quiet, sx, yD));
    out.push(text("dn", String(day), "small", quiet, sx + DAY_X[wd]!, yD));
  }
  if (hasA) {
    const words = next ? shortTime(next.h, next.m, clock24) : "OFF";
    const color = night ? C.night : alarm ? C.amber : C.dim;
    if (!hasD && !ticking) {                 // neither date nor seconds: the bell over the next alarm
      out.push(night ? image("bell", pic("bell_n"), sx + 1, 1) : image("bell", pic(alarm ? "bell_on" : "bell_off"), sx, 0));
      out.push(text("nx", words, "small", color, sx, yA));
    } else if (clock24 || !alarm) {          // a 5x5 bell before a 24-hour time or OFF
      out.push(image("bell", pic(night ? "bell_n" : alarm ? "bell_s" : "bell_soff"), sx, yA + 2));
      out.push(text("nx", words, "small", color, sx + 7, yA));
    } else out.push(text("nx", words, "small", color, sx, yA));   // a 12-hour time fills its line: no bell
  }
}
```

### The colon, and the night's digits

- **Blinking** (`blink` on, `CLOCK`, not night): in an odd second (`getSeconds() % 2 === 1`) the colon's element
  is sent with `opacity: 0`; in an even second without `opacity`, as always. It is the same element `col` at
  the same place both times, so each change is one changed element in one `DisplayDraw`, together with `sec`
  when the seconds show. Leaving `col` out instead would cost a second request every other second (the screen
  clears a missing id with its own call), and each request blocks the keys for 100 to 330 ms.
- At night, in every other state, and with the setting off, the colon has no `opacity`.
- **The night's digits**: the set is `r` when `night_bold` is on, else `n`; the colon `cr` or `cn`. Both are
  shared pictures, the same in every theme (the `THEMED` test of the code does not match `dr3` or `cr`). The
  night's bell, its texts and its red do not change with the setting. The thin clock lights 167 pixels at
  23:48 and the bold one 272, in the same single LED color.

### The second's tick

- **The alarms' tick stays exactly as it is** (`setInterval(tick, tick_ms)`, section 5). It decides when an
  alarm rings and it has rung on the real bar: nothing here re-times it.
- **A second chain of timers draws the seconds**, and exists only when `seconds` or `blink` is on:

```ts
function everySecond(): void {                       // started once, after the settings are read
  later("sec", 1000 - (Date.now() % 1000) + SECOND_AFTER_MS, () => {
    if (mode === "clock") void render();
    everySecond();
  });
}
if (settings.seconds || settings.blink) everySecond();
```

- `later()` drops a fired timer's name before it calls back, so the chain can set itself again under the same
  name; and it does not call back once the app has stopped, so the chain ends with `quit()`.
- It fires `second_after_ms` (30) after every full second of the bar's clock, so the number it draws is the
  second that has just begun, and the colon changes on the second. A timer that only counted 1000 ms from the
  app's start would draw each second up to a second late.
- It only calls `render()`. At night `front()` gives the same elements every second, the screen finds nothing
  changed and sends nothing: the chain needs no switch for night, and none for the 10 s after a key. In any
  state but `CLOCK` it does not even call `render()`.
- `tick()` also renders once a second, at whatever moment it happens to run. By then the chain has drawn that
  second, so the tick finds nothing to send. The two never draw the same thing twice.
- **What it costs on the bar.** One `DisplayDraw` a second with one or two small elements (`sec`, `col`), and
  at the full minute the digits with it. A draw takes 100 to 330 ms there, so each second appears that much
  late, about the same every second. When a draw is still on its way at the next second the screen keeps only
  the newest frame, so a second can be skipped: the setting's description says so. A key pressed in `CLOCK`
  waits for the draw in flight, up to 330 ms. All of this is why both settings are off by default, and why
  they stop at night and in every other state.
- Nothing is saved, and the back display has no seconds.

### What the code changes

1. `src/appmeta/settings.json` is `settings` of `clock.json`: the four fields and `version` 3 (the bar resets
   the app's saved settings to the defaults once: section 13).
2. `readSettings` reads `date`, `seconds`, `blink` and `night_bold` (each on only when the value is `true`).
3. `THEMED` also matches `bell_s`: `/^(d[was]\d|c[wa]|bell_on|bell_s)$/`. `bell_soff`, `dr0`..`dr9` and `cr`
   are shared and must not match.
4. `digits()` gets the x of the first cell (`tx` in `CLOCK`, 0 everywhere else) and whether the colon is dark.
5. The `clock` branch of `front()` is this section: the formula, the three lines, the bell's three cases.
   `time.ts` has the weekdays' names already (`DOW`).
6. The night's set, in `CLOCK` and in the clock view of `SNOOZE`: `settings.nightBold ? "r" : "n"`.
7. The chain above, started after the settings are read. `quit()` already cancels every named timer.

No element id changes its type: `bell` is always a picture, `ap`, `nx`, `sec`, `dw` and `dn` always text. An id
that is not in the next screen (the seconds when a card opens, the date when the alarm rings) is cleared by the
screen as before.

### Checked, and to check on the bar

`make_art.py` draws 43092 clocks from the element lists of this section: every hour, both clocks, day and
night, the widest and narrowest alarms, all 217 dates, seconds, both halves of the blink, both night sets. For
each it asserts: no two elements light the same pixel and nothing leaves the display; the next alarm is there
whenever one is on, and by day `OFF` when none is; AM or PM is there on every 12-hour clock; at night no
seconds, a lit colon and no color but the night's red; a bell with every alarm but in the one case above;
everything is inside its width, with the two dark columns between the time and the side column and a dark row
between two lines; the dark columns left and right of the clock differ by at most one. It also compares the
`tiny` glyphs it draws with the firmware's own font file.

Checked on the emulator (firmware 1.5.1) on Dec 6, by drawing over its HTTP API: `tiny` text at `y: -1` is on
rows 0..3; `small` text at `y: 3` is on rows 5..9 and at `y: 9` on rows 11..15; a picture drawn again under its
id with `opacity: 0` goes dark, and drawn again without `opacity` it is back.

What only the real bar can say:

1. **`opacity: 0`.** That the colon goes fully dark and comes back there too. If it does not: leave `col` out
   of the dark second's elements (the second request is then the price).
2. **The `tiny` seconds.** Whether `42` in 3x4 digits at the top of the side column is read from where the bar
   stands. It is only there with three lines (the date and seconds both on, or a 12-hour clock with the date
   for `AM` / `PM`). If it is not readable, the lesser evil is to drop the seconds from three-line clocks, not
   to shrink the date or the alarm.
3. **A draw every second.** How late a second is, how often one is skipped, and whether the wheel in `CLOCK`
   feels slow with seconds on.
4. **The heap.** The app's peak was 96 of 128 KiB before this. Three more text elements and a frame compared
   every second should not move it much; watch the peak once with everything on, and raise `heap_size_kib`
   if it comes near.
5. **The bold night.** Whether 272 red pixels are still calm in a dark room (section 16, item 3, asks the
   same of the thin 167).
6. **Ten o'clock on a 12-hour clock.** That the shift of the whole clock reads as the hour changing and not as
   a jump.
