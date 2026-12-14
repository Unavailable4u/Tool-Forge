# 02 Style and motion

The stage must look like part of the site and feel like the dashboard's best moments. Read `docs/SITE.md` ("Look and typefaces") and the top of `site/src/styles.css` first.

## Look

* **Language:** "the foundry catalogue": paper, ink and crimson, ruled lines, stamped tags. The stage sits in a dark `.room` band, which re-themes everything inside it (the tour already does this).
* **Type:** Archivo for headings and labels, Source Serif 4 for reading text, IBM Plex Mono for code, numbers and the ledger. No other face.
* **Colour tokens:** use the tokens at the top of `site/src/styles.css`. Do not write a hex colour in `stage.css`, with one exception: the site has no indigo, so `css/00-tokens.css` defines `--stg-indigo` (light `#24307a`; dark theme and inside `.room` `#a3b0ff`) and nothing else may hold a hex value. Every other new token is an alias of an existing token (`var(--...)`).
* **Meaning of colour** (the dashboard's "heat and temper"): crimson is the brand; **indigo** marks a gate being worked; **forest** marks passed; **ochre** marks skipped; **red** marks failed or an alarm. Every one of them also has a word and a shape: passed is a tick and a solid outline, failed is a cross and a heavy outline, skipped is hatched with the word "skipped", working is a pulsing dashed outline.
* **Layout (desktop, 1100 px and up):** three columns inside one frame: chat (28%), scene (44%), ledger and Blast Radius (28%). A transport bar across the bottom: Back, Play, Next, the timeline, speed, act tabs. The label from rule H4 sits at the top of the frame.
* **Layout (under 760 px):** the scene on top and sticky (42 vh); below it tabs: Chat, Ledger, Notes. The transport bar is fixed to the bottom of the frame.
* **Density:** a stage frame is at most 720 px tall on desktop. Nothing inside scrolls except the chat and the ledger.

## Motion language

Motion explains cause and effect. If an animation does not say "this led to that", it does not ship.

| Event | Motion | Duration | Easing |
| --- | --- | --- | --- |
| A tool call leaves the agent | A small packet slides along the wire to the server, a tool chip pops in the chat | 500 ms | `cubic-bezier(.2,.8,.2,1)` |
| A result comes back | The packet returns along the wire; the chip becomes a result card | 400 ms | same |
| A gate starts | The station's outline turns to a dashed indigo ring that pulses | until it ends | ease-in-out, 1.3 s loop |
| A gate passes | The ring closes into a solid forest outline and a tick draws itself (stroke-dashoffset) | 400 ms | ease-out |
| A gate fails | The station shakes 4 px twice, the outline thickens and a cross draws itself | 450 ms | ease-out |
| A gate is skipped | The station fades to a hatched fill; the word "skipped" fades in | 300 ms | linear |
| The sandbox opens | The room's walls draw (stroke-dashoffset), a lock appears, the word "network: none" prints | 900 ms | ease-out |
| A decoy is touched | A line reaches from the tool to the decoy, the decoy bursts (scale and fade of three short rays), the ledger tape gets a red tick | 600 ms | ease-in then ease-out |
| The operator decides | Playback pauses; the operator desk slides in (translateY 12 px and fade); on Promote the tool card travels to the shelf | 500 ms | ease-out |
| An event joins the ledger | A new line slides in from the top and the tape grows by one block | 250 ms | ease-out |
| A bad edit in the tamper lab | The edited block and every block after it flash red from left to right, 80 ms apart | 80 ms per block | linear |

Rules:

1. Nothing moves faster than 250 ms or slower than 1 s, except loops (gate pulse 1.3 s, wave 3.6 s) and typing.
2. At most three things move at the same moment. The rest wait their turn.
3. Typing speed is 28 characters a second, and a message never takes more than 1.6 s to type. At 2x or 4x the typing is skipped and the text appears at once.
4. Use `transform` and `opacity` for movement. Never animate `width`, `height`, `top` or `left`.
5. All keyframes live in `css/90-motion.css` or in the part's own css file, and every one of them is inside, or overridden by, a `prefers-reduced-motion: reduce` block that stops it.
6. JavaScript-driven motion (a packet along a path) reads the clock, never `setTimeout`, so pause and scrub work.
7. The stage pauses itself when it is off screen or the tab is hidden, and says "Paused" in its status line.

## Reduced motion

With `prefers-reduced-motion: reduce`: no autoplay, no loops, no sliding or bursting. Each Next press applies the whole beat at once: the part changes state, the text appears, the ledger line is added. A short fade (100 ms) is allowed. The operator moment stays interactive.

## Copy

* Plain words, short sentences. The Simple text follows the rules in `tests/test_tour_captions.py`: at most 45 words a caption, sentences of at most 20 words on average, no jargon unless it is a marked glossary term.
* Never "safe", "secure", "guaranteed", "proof". Use "checked", "saw", "evidence".
* Buttons are verbs: Play, Pause, Next, Back, Promote, Reset, Edit this block.
* The chat's agent label reads "Agent (scripted reply)". The user label reads "You (the task)".
