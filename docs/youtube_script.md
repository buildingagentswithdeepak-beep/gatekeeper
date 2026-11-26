# Gatekeeper: YouTube Script and Visualization Plan

Project: C:\Users\v-deegarg\LinkedInJobs\gatekeeper
Target length: about 8 minutes 40 seconds
Evidence rule: every claim in the voiceover is backed by something on screen (a log line, a ledger row, a saved file, or a test run). No benchmark claims.

Scope rule for the video: Gatekeeper finds and scores jobs, sends them to Telegram, and prepares a package for manual apply. It never clicks Submit. Automated Easy Apply is NOT part of this video, because the flow did not open in automation.

---

## PART 1: HOOK OPTIONS (first 15 to 30 seconds)

Rule for every hook: bracketed values like [N] and [M] must be filled from your own run output before you record. Do not say a number you have not seen on screen.

### Hook 1 (recommended): "My phone told me which jobs to apply to. I opened none of them."

Voiceover:
"Every morning I used to open job posts one by one and read them. Today a bot read [N] of them, scored each one, and sent me only the [M] worth my time. I didn't open a single one to decide. Here's the job it almost threw away, and why."

Visual plan, first 5 seconds:
- Shot: screen recording. A Telegram card on a phone mock-up, centered, arriving with a notification sound.
- Camera: slow push-in on the score line "[score]/10".
- Text on screen (top center, appears at second 1): "[N] read. [M] sent."
- Callout: a green circle around the score, at second 3.
- Sound: a short phone notification at second 1, one beat of silence, then a soft low pulse.
- Music: sparse piano, starts at second 0.

Open loop: "The job it almost threw away, and why."
Payoff: Scene 6 (the prompt fix that rescued a good role).
Promise: "Stay to see how I set it up, and the one thing it never does for me."
Honesty check: the notification and the score are real Telegram output. [N] and [M] come from the run summary line "new=... shortlisted=[...]". Count the shortlisted list yourself before you say [M].

### Hook 2: "I read job posts all day. A bot now does it, and it cost me nothing to start."

Voiceover:
"Reading a job post is the slow part. You open it, scroll the description, check the pay, and close it. A bot can do that in seconds. I set one up, and this is what arrived on my phone."

Visual plan, first 5 seconds:
- Shot: split screen. Left: a LinkedIn job page, scrolling slowly. Right: a Telegram card appearing.
- Camera: static on the split, then a hard cut to the right side.
- Text on screen (bottom third, second 1): "Opened it. Read it. Closed it." (6 words)
- Graphic: a stopwatch that starts at 0:00 on the left side only.
- Sound: a soft scroll tick on the left, a chime on the right at second 4.
- Music: steady light beat, starts at second 2.

Open loop: "The card that came back, and what the bot decided."
Payoff: Scene 5 (the live run and its summary line).
Promise: "Stay to see the exact card, and whether I'd have agreed with the bot."
Honesty check: "cost me nothing to start" is only true if you can prove it. The LLM key is paid usage, so replace the phrase with "a few minutes to set up" unless it's free for you.

### Hook 3: "The bot read [N] job posts while I made tea. [M] made the cut."

Voiceover:
"I didn't read [N] job posts today. I didn't have to. A scorer read each one, rejected the ones below my bar, and sent me [M] to decide on. One of those [M] surprised me."

Visual plan, first 5 seconds:
- Shot: screen recording of the terminal, then the Telegram chat.
- Camera: fast scroll of the log, freezing on the summary line.
- Text on screen (top center, second 1): "[N] read. Only [M] sent." (5 words)
- Graphic: two counters, one counting from 0 to [N] and one from 0 to [M], labelled "read" and "sent".
- Sound: keyboard typing at the start, a soft tick each time a counter changes.
- Music: a short tense beat, drops out at second 4 for the counter reveal.

Open loop: "The one that surprised me."
Payoff: Scene 6 (the prompt fix, which is the surprise).
Promise: "Stay to see which job it was, and why I nearly rejected it myself."
Honesty check: the two counters must match the summary line on screen. If they don't, the hook is false.

### Recommendation: Hook 1

Use Hook 1. Reasons:
1. It states the saving in the first line: no job opened to decide. That is the viewer's pain, said plainly.
2. The surprise is checkable. The viewer sees the Telegram card and the summary line, so the claim is backed on screen.
3. The open loop is the strongest of the three: a job the bot almost threw away. It pays off in Scene 6 with a real prompt fix, not a cliffhanger.
4. Hook 2 has an unproven cost claim, and Hook 3 depends on counting live. Use them as backups only if Hook 1's numbers aren't ready.

---

## PART 2: SCRIPT AND VISUALIZATION PLAN

Each scene lists: number and duration, shot type, visuals, on-screen text (6 words or fewer), zoom or callout, transition, graphics, sound, and re-hook if any.

### Scene 1: Hook (0:00 to 0:25)
Use Hook 1 from Part 1.
- Re-hook point: none (the hook itself runs under 30 seconds).
- Transition to Scene 2: hard cut to a talking-head shot.

### Scene 2: Intro, who it is for (0:25 to 0:40)
- Shot: talking head, facing camera, clean background.
- Visual: a small caption under the speaker, "Job seekers and builders."
- On-screen text: "Contract or full-time AI roles." (5 words)
- Transition: cut to Scene 3.
- Graphics: none.
- Sound: music drops to a soft bed.
- Voiceover: "For AI job hunters who want automation without losing control. You get alerts, a fit score, and a kit to apply by hand." (about 11 seconds)

### Scene 3: The problem (0:40 to 1:30)
- Shot: screen recording of the LinkedIn results page, zoomed to the header with "99+ results" and the filter bar.
- Zoom: slow push-in on the results count.
- On-screen text: "Too many jobs. Too little time." (6 words)
- Callout: a yellow circle around "99+ results".
- Graphics: a simple bar, filled to 99, labeled "jobs in one search".
- Transition: swipe left to Scene 4.
- Sound: a rising ticking sound under the voiceover.
- Re-hook at about 0:60: text "Here's the part I got wrong." appears for 2 seconds, then cut.
- Voiceover: "LinkedIn shows 99 plus jobs for one search. Most are wrong for you. Reading each one takes an hour. I wanted a machine to read them, and I did not want it applying for me without asking."

### Scene 4: Architecture (1:30 to 2:20)
- Shot: animation or diagram (Canva or any slide tool).
- Visual, in order, left to right:
  1. "Search" (LinkedIn session, read-only)
  2. "Score" (Claude, fit 1 to 10)
  3. "Ledger" (SQLite, every decision logged)
  4. "Telegram gate" (you tap, nothing else moves the job)
  5. "Package" (a file you apply with)
- Callout: a red line across "Submit", labeled "never wired to a button".
- On-screen text: "Every step leaves a record." (5 words)
- Transition: zoom into the Ledger box, which becomes Scene 5.
- Graphics: arrows animate in order, one per second.
- Sound: a soft tick on each box.
- Voiceover: "Five steps. Search reads. Claude scores. The ledger records. You tap in Telegram. A package is prepared. Nothing in the chain can send an application for you."

Recording steps for the diagram (optional screen version):
- Open C:\Users\v-deegarg\LinkedInJobs\gatekeeper\SPEC.md and scroll to the flow section, then record it for 10 seconds.

### Scene 5: Live search, the run (2:20 to 3:30)
- Shot: screen recording of a PowerShell window, then the same terminal, zoomed.
- Recording steps (run these in PowerShell):
  ```
  cd C:\Users\v-deegarg\LinkedInJobs\gatekeeper
  .\.venv\Scripts\gatekeeper.exe run --keywords "AI Engineer" --profile data\sample_profile.json
  ```
- Visual: the log scrolls. Pause on three lines: "page rendered: 50 card elements", one "detail" line, and the "listings: 25 unique" line.
- Zoom: each of the three lines in turn, about 2 seconds each.
- On-screen text: "One search. Twenty-five listings." (4 words)
- Callout: a green box around "25 unique".
- Transition: cut to Scene 6.
- Sound: keyboard typing at the start, a soft confirmation tone at "25 unique".
- Re-hook at about 2:50: text "Now the line I promised." appears for 2 seconds.
- Voiceover: "One command. It opened the saved session, read the results, opened each job's detail pane, and found twenty-five listings. Then it scored them."

### Scene 6: The reveal (3:30 to 4:45) PAYOFF FOR HOOK 1
- Shot: screen recording of the log, then the code editor.
- Recording steps:
  1. Show the scoring lines in the log. Highlight: "-> 5/10 scored out (Employment type is Full-time, not contract)".
  2. Open the scorer prompt: C:\Users\v-deegarg\LinkedInJobs\gatekeeper\src\gatekeeper\llm_scorer.py. Show the constant SCORER_SYSTEM.
  3. Show the fix: the line that now reads "Employment type (full-time or contract) is NOT a blocker".
- Visual: the old prompt on the left and the new prompt on the right, in a split screen.
- Zoom: the word "blocker" in each version, with a red circle on the old one.
- On-screen text: "The AI blamed the job type." (5 words)
- Graphics: a counter, "Full-time blockers: many" then "after fix: 0", labeled as "blockers from job type". Only use this graphic if you have counted the blockers yourself from the log. Otherwise show the text only.
- Transition: flash of white, then cut to Scene 7.
- Sound: a sharp reveal sound at the moment the new line appears, then a short sting.
- Re-hook at about 4:10: text "Proof is in the database." appears for 2 seconds.
- Voiceover: "The shortlist rule said contract only. I changed the rule, but my prompt still told the AI to block on job type. So it blocked every full-time role, and gave a reason that sounded right. The fix is one sentence in the prompt. The job type is information, not a blocker."
- Honesty note in the voiceover: say "I changed the rule, but the prompt still said to block." It is true.

### Scene 7: The Telegram card and the approval gate (4:45 to 5:45) PAYOFF FOR THE OPEN LOOP
- Shot: screen recording of the Telegram chat on your phone, with the phone screen recorded (or a desktop Telegram window).
- Visual: a card appears, showing score, title, company, rate, location and rationale.
- Callout: a circle around the buttons "Approve", "Skip" and "Package only".
- Tap: record tapping "Package only". Show the bot reply.
- On-screen text: "Nothing moves until I tap." (5 words)
- Transition: cut to the ledger in Scene 8.
- Sound: a soft notification sound when the card arrives, then a single tap sound.
- Re-hook at about 5:20: text "Here's the record it left behind." for 2 seconds.
- Voiceover: "The card arrives in Telegram. Nothing happens until I tap. I tap Package only."

Recording steps (to show the record afterward, in PowerShell):
```
cd C:\Users\v-deegarg\LinkedInJobs\gatekeeper
.\.venv\Scripts\gatekeeper.exe status
```

Privacy rule for this scene: blur the chat id, the bot name, and any name in the profile before publishing.

### Scene 8: The ledger and the package kit (5:45 to 6:30)
- Shot: screen recording of the package file and the ledger output.
- Recording steps:
  ```
  cd C:\Users\v-deegarg\LinkedInJobs\gatekeeper
  Get-Content data\artifacts\<job id>\package.md
  ```
  Replace <job id> with the id shown by `status` for the job you tapped.
- Visual: the package file opens, showing: the apply link, the fit score, the rationale, and the draft cover note.
- Zoom: the apply link, then the cover note's first line.
- On-screen text: "Apply link, score, and a draft." (6 words)
- Graphics: a short list animates in, one line at a time, matching the file.
- Transition: wipe to Scene 9.
- Sound: a soft page-turn sound.
- Voiceover: "The package has the link, the reason, and a draft cover note. I edit it, I apply by hand, and I stay in control."

### Scene 9: What it never does (6:30 to 7:15) safety check, no hook payoff
- Shot: a test output screen recording, then a diagram.
- Recording steps:
  ```
  cd C:\Users\v-deegarg\LinkedInJobs\gatekeeper
  .\.venv\Scripts\python.exe -m pytest -q
  ```
  Show the final line with the test count (49 at the last run; re-check on the day you record).
- Visual: the test output scrolls, then freezes on the line with the pass count.
- Callout: a red box around "Submit" in the apply step diagram, labeled "stub: always fails closed".
- On-screen text: "Zero submits. Tested, not promised." (4 words)
- Graphics: a large "0" appears, labeled "submits", with a checkmark.
- Transition: fade to black, then Scene 10.
- Sound: a deep, steady tone under the voiceover.
- Re-hook at about 6:50: text "There's one more trick." for 2 seconds.
- Voiceover: "Zero submits. That is not a promise. It is a test that runs every time. The Submit path fails closed. Easy Apply automation is not part of this build, because it did not open in automation, so I did not ship it."

### Scene 10: Alerts at a set time (7:15 to 7:50)
- Shot: screen recording of a PowerShell window, then the Telegram chat.
- Recording steps (start this in its own window before the time you pick):
  ```
  cd C:\Users\v-deegarg\LinkedInJobs\gatekeeper
  .\.venv\Scripts\gatekeeper.exe alerts --keywords "AI Engineer" --profile data\sample_profile.json --at 14:00
  ```
- Visual: the log line "planned today: 14:00" appears. Show the clock.
- Callout: a circle around "planned today".
- On-screen text: "Runs at 2 pm. Every day." (5 words)
- Transition: cut to Scene 11.
- Sound: a soft clock tick.
- Voiceover: "Set a time, and it runs a search at that time, every day. New matches come to Telegram. Old ones are never repeated."

Note for recording: if you record this before 2 pm, show the log line and say it is scheduled. Do not claim a run that has not happened on camera.

### Scene 11: Recap (7:50 to 8:20)
- Shot: talking head, then a quick montage of the earlier clips (about 3 seconds each).
- On-screen text, one per benefit (each under 6 words):
  1. "Reads the results for you."
  2. "Scores with a reason."
  3. "Asks before it acts."
  4. "Records every decision."
  5. "Never clicks Submit."
- Transition: cut to Scene 12.
- Sound: music rises, then drops under the voice.
- Voiceover: "Five things. It reads, scores, records, asks, and never submits."

### Scene 12: Call to action (8:20 to 8:40)
- Shot: talking head, facing camera.
- On-screen text: "Try it on your own search." (6 words)
- Callout: none. No end-screen link to a future video.
- Sound: music resolves to a single chord.
- Voiceover: "If you want the code, the spec, and the test list, they are in the project folder. Set one search, let it run, and see what reaches your phone."

---

## PART 3: RE-HOOK CHECKLIST

Re-hook points (every 60 to 90 seconds):
- About 0:60: "Here's the part I got wrong." (Scene 3)
- About 2:50: "Now the line I promised." (Scene 5)
- About 4:10: "Proof is in the database." (Scene 6)
- About 5:20: "Here's the record it left behind." (Scene 7)
- About 6:50: "There's one more trick." (Scene 9)

Rule check: no single visual should stay on screen for more than 5 to 7 seconds without a change (zoom, cut, callout, or graphic).

---

## PART 4: BEFORE YOU RECORD (verify these)

1. The full-time card: in Scene 7, the card you show must be a full-time role. Check its employment type in the ledger first:
   ```
   cd C:\Users\v-deegarg\LinkedInJobs\gatekeeper
   .\.venv\Scripts\gatekeeper.exe status
   ```
   If the card is contract, say so in the voiceover, or pick a full-time card.
2. Blur before publishing: the chat id, the bot name, your name, your phone number, and any LinkedIn profile URL.
3. Never show: the Telegram token, the LLM key, or the contents of .env. The token and key live only in your terminal.
4. Do not claim a live 2 pm run unless you recorded it.
5. Re-check the test count on the day you record it.

---

## PART 5: ASSETS TO CREATE

- Architecture diagram (Scene 4): build in Canva as five boxes with arrows. Keep the Submit box grey, with a red callout.
- Before and after prompt (Scene 6): screenshot the two versions of SCORER_SYSTEM in your editor, side by side, in a 1920 by 1080 frame.
- Counter graphic (Scene 3 and Scene 9): a simple animated number in any motion tool.
