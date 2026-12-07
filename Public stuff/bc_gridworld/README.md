# Clone the Navigator (grid-world behavior cloning)

A browser version of the unplugged "navigate the crowded room" activity. No install, and it works in any browser.

**Open it:** [chrisbuerginrogers.github.io/ME193-Robotics/Public%20stuff/bc_gridworld/](https://chrisbuerginrogers.github.io/ME193-Robotics/Public%20stuff/bc_gridworld/), or open `index.html` from a local copy.

**Printables** for the unplugged version: [activity guide (PDF)](print/clone-the-navigator-guide.pdf) and [scribe worksheet (PDF)](print/clone-the-navigator-scribe.pdf). Edit `print/guide.html` or `print/scribe.html` and print to PDF from Chrome to change them.

- **Tab 1, Demonstrate:** you are the expert. Arrow keys (or W/A/D) drive; every key press records an observation (what the robot sensed, what you did).
- **Tab 2, Run the clone:** press **Train** to build the lookup table from the observations, then **Run** or **Step**. Press a key during a run to take over; that records an orange correction observation (DAgger). Train again and re-run.
- The robot senses only Front/Left/Right blocked (optionally also the goal direction). Observations persist in the browser and carry across rooms, so you can train on one room and test on another.
- **Memory slider (not Markovian):** 0 is the plain lookup table. 1 to 8 makes the robot also remember its last few steps (what it sensed and did), so the same reading can lead to different actions depending on how it got there. The far right is the full trajectory: everything since the start of the attempt. It tries the longest memory first and, if no observation has that exact history, backs off to a shorter one, down to the plain reading. A "What it looks up right now" box shows each memory it tried. Observations remember their history, so you can change the slider and press Train again without re-demonstrating (observations saved before this feature only count at memory 0).
- "Add scripted expert observations (instructor)" adds observations from a scripted expert that sees the whole map, so you can demo without driving.

Files: `logic.js` (rules, no page code), `index.html` (the page), `tests/` (serve this folder with `python3 -m http.server`, then open `/tests/tests.html` and `/tests/page_test.html` in Chrome; each prints ALL PASSED), `print/` (the activity guide and scribe worksheet as HTML and PDF).
