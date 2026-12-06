# Five More

A minimal alarm clock for BUSY Bar. The front display is a clock; turn the wheel and you are at one of three alarms. Start switches it on or off, OK sets it. When it rings, any key snoozes it and a held button switches it off. While it snoozes, the wheel changes how long.

<img src="screenshots/front-1@8x.png" width="576" alt="Five More on a BUSY Bar: the clock with seconds, the date and the next alarm">
<img src="screenshots/front-2@8x.png" width="576" alt="Five More on a BUSY Bar: alarm 1's card">
<img src="screenshots/front-3@8x.png" width="576" alt="Five More on a BUSY Bar: an alarm rings">
<img src="screenshots/front-4@8x.png" width="576" alt="Five More on a BUSY Bar: snoozed, 4:56 to go">
<img src="screenshots/front-5@8x.png" width="576" alt="Five More on a BUSY Bar: an alarm just switched on says when it rings">
<img src="screenshots/front-6@8x.png" width="576" alt="Five More on a BUSY Bar: the night clock, red, bold digits">
<img src="screenshots/front-7@8x.png" width="576" alt="Five More on a BUSY Bar: the night clock, red, thin digits">
<img src="screenshots/front-8@8x.png" width="576" alt="Five More on a BUSY Bar: the Grape theme">
<img src="screenshots/back-1@4x.png" width="480" alt="Five More on a BUSY Bar, the back display: the three alarms">
<img src="screenshots/back-2@4x.png" width="480" alt="Five More on a BUSY Bar, the back display: alarm 1 and its keys">
<img src="screenshots/back-3@4x.png" width="480" alt="Five More on a BUSY Bar, the back display: wake up">
<img src="screenshots/back-4@4x.png" width="480" alt="Five More on a BUSY Bar, the back display: the snooze counts down">
<img src="screenshots/back-5@4x.png" width="480" alt="Five More on a BUSY Bar, the back display: alarm 1, on">
<img src="screenshots/back-6@4x.png" width="480" alt="Five More on a BUSY Bar, the back display: the three alarms">
<img src="screenshots/back-7@4x.png" width="480" alt="Five More on a BUSY Bar, the back display: the three alarms">
<img src="screenshots/back-8@4x.png" width="480" alt="Five More on a BUSY Bar, the back display: the three alarms">

## How to use

- **Wheel turn**: the clock, alarm 1, alarm 2, alarm 3, in a ring. While setting an alarm it changes the value; while it snoozes, it makes this snooze longer or shorter (1 to 60 minutes)
- **Start**: on an alarm's card, switches it on or off; while setting it, done
- **Wheel press (OK)**: on the clock, the card of the next alarm; on a card, set it: the hour, the minute, the days, the sound, done
- **Back**: quits; with an alarm on, it asks first (Back again closes)
- **While it rings**: any key, the wheel included, snoozes it. Hold Start or OK for about a second to switch it off

Setting an alarm is OK, turn, OK, turn, Start: the hour moves one hour a step, the minute five minutes a step. The days are one of four: daily, Monday to Friday, Saturday and Sunday, or once (it switches itself off after ringing). Each alarm has its own tone (chime, birds, beeps, rise), played softly as you pass it. Just switched on, an alarm shows for three seconds how long until it rings, so a wrong AM or PM shows at once.

A ring starts soft and gets louder for three minutes: shorter gaps, then the loud version of the tone. Nobody answers, and it snoozes itself; after the third time it gives up, and the back display says when it rang. Every mistake made half asleep ends in it ringing again: a tap on anything snoozes, and only a held Start or OK switches it off.

At night (22:00 to 07:00 unless set otherwise) the clock is red, thin or bold, and any key lights it up for ten seconds. The time and what is beside it always stand in the middle of the display. The app never changes the bar's brightness or volume: set the bar's volume so the alarm wakes you.

**The app rings only while it is open.** Leave it open overnight: a BUSY session or holding Back closes it, and a closed app cannot ring. Alarms and a running snooze are saved as they change, so they are there when you open it again.

## Settings

Change them in the BUSY Bar's local web interface.

- **24-hour clock**: off shows 1 to 12 with AM and PM. Default: on.
- **Show the date**: the weekday and the day beside the time (`SUN 6`), by day and at night. Default: off.
- **Show seconds**: the seconds beside the time, by day only. The bar draws about once a second, so now and then a second is skipped. Default: off.
- **Blinking colon**: the colon blinks every second, by day only. Default: off.
- **Snooze**: how long a snooze lasts, 3, 5, 9, 10 or 15 minutes. While it runs, the wheel makes that one snooze longer or shorter. Default: 5 minutes.
- **Dim the clock at night**: 22:00 to 07:00, 20:00 to 08:00, always or never. Default: 22:00 to 07:00.
- **Bold digits at night**: the night clock in the day's bold digits instead of the thin ones, still red. Default: off.
- **Minutes are set in steps of**: 5 minutes or 1 minute. Default: 5 minutes.
- **Color theme**: Classic (amber), Ice (cyan), Mint (green), Rose (pink) or Grape (violet). The night clock stays red in every theme, the easiest colour on eyes in the dark. Default: Classic.

## How it was made

The interaction, the screens, the art and the sounds were designed by Fable 5.2: `tools/DESIGN.md` is the spec, `tools/make_art.py` draws the digits, the pictures and every frame of the animation (and checks the rules: no frame touches the time, no two elements light the same pixel) and packs them with the BUSY Bar firmware's seq2anim encoder, and `tools/make_sounds.py` synthesizes the twelve sounds. The code was written with Claude Code.

## Build and install

```sh
npm ci
npm run build         # dist/dev.mortzart.alarmclock.tgz
npm run app:install   # on a BUSY Bar connected over USB
```

Or open the folder in BUSY Bar Emulator and press Refresh.

## License

MIT: see [LICENSE](LICENSE).

Made for [BUSY Bar](https://busy.app).
