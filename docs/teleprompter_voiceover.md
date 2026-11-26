# Gatekeeper: Teleprompter Voiceover (target 8:30, limit 9:00)

Spoken lines only. Bracketed values like [N] and [M] are placeholders: fill them from your own run before you record. Section labels are for you, not for reading aloud. Pause one beat at each line break.

---

[Hook, 0:00 to 0:25]

My phone told me which jobs to apply to. I opened none of them.

Every morning I used to do the same thing. Open a job post. Read the description. Check the pay. Decide. Close it. Then do it again, twenty more times.

Today a bot read [N] job posts, scored each one, and sent me only the [M] worth my time.

I'll show you the one it almost threw away, and why. And I'll show you the one thing it will never do for me.

---

[Intro, 0:25 to 0:50]

This video is for AI job hunters who want automation, but not at the cost of control.

The tool is called Gatekeeper. It gives you three things. Alerts, sent to Telegram. A fit score with a reason. And a kit to apply by hand.

It never clicks Submit. You do.

---

[The problem, 0:50 to 1:50]

LinkedIn shows 99 plus jobs for one search. Most of them are wrong for you.

Some are full-time when you want contract. Some ask for a stack you don't use. Some pay less than your floor. Some are on-site in a city you won't move to.

Reading each one properly takes time. And most of that time goes on saying no.

I wanted a machine to do the reading. But I did not want it applying for me without asking. That's the line I drew, and the rest of this video is about holding that line.

---

[Architecture, 1:50 to 2:50]

Here's how it works, in five steps.

Step one: search. The tool opens your saved LinkedIn session and reads the results. It does not log in with your password.

Step two: score. Claude reads each job description and gives it a fit score from one to ten, with two lines of reasoning.

Step three: record. Every decision goes into a local ledger, a small database on your machine.

Step four: ask. Anything above your bar comes to Telegram as a card. You tap to act. Nothing else moves the job forward.

Step five: prepare. If you tap Package only, the tool writes a kit for that job: the apply link, the reason, and a draft cover note.

Every step leaves a record. So you can always check why a job reached you.

---

[What you need, 2:50 to 3:30]

Before the first run, you need four things.

A profile file, with your resume summary, your rate floor, and the stack you must have.

A saved LinkedIn session, created once by you, in your own browser sign-in.

A Telegram bot, and your own chat id, so that only you can talk to it.

And a Claude API key.

The keys and tokens live in your terminal, not in a file you share, and not in the video. That's a rule I set on purpose.

---

[Live run, 3:30 to 4:40]

Now the run. One command, in a terminal, with no browser clicks from me.

The first thing it does is open my saved LinkedIn session. It doesn't type a password. It doesn't ask me to sign in again. It just loads the search page, the same way my own browser would.

Then it waits. It scrolls the results list, slowly, a few seconds at a time, so the page loads every card. On this search it found fifty cards on the page.

Next, it opens each job's detail pane, one at a time, to read the full description. Not just the card, which only shows a title and a company. The full text, with the requirements and the pay.

That's the step that matters most. A card can look fine and hide a problem three paragraphs down.

After that it found [N] unique listings, and it scored them, one at a time. For each one, it wrote a log line.

Here's one of those lines. The job was scored out, and the reason is right there. Read that reason carefully, because it's the key to the next part.

---

[The reveal, 4:40 to 5:40]

The shortlist rule said contract only. I changed that rule. Full-time roles now reach Telegram too.

But my scoring prompt still told the AI to block on job type.

So it blocked every full-time role, and gave a reason that sounded right. It said the role was not a contract. True, and beside the point.

That's the hard part of this kind of tool. A wrong rule can look correct in the log. The reason reads fine, so you trust it.

The fix was one sentence in the prompt. Job type is information, not a blocker.

After the fix, the full-time roles that matched my stack came through. That's the line I was waiting for.

---

[Telegram card, 5:40 to 6:20]

Now the card arrives in Telegram. It arrives on my phone, with a notification, the same as any message.

Read it from the top. The first line is the score, out of ten. Then the title, and the company.

Next line: the rate, if the posting states one. If it doesn't, the card says so, and I know to check the description myself.

Then the location. Then the reason, in one or two lines. That reason is what I read before I decide. If the reason is weak, I skip the job without another thought.

Under the card are three buttons. Approve, which is for applying through LinkedIn's own flow. Skip, which closes the job. And Package only, which is what I use.

Nothing happens until I tap. I tap Package only.

The bot replies in the chat, with a short confirmation. And the job is recorded as prepared, not applied. The record shows exactly what I chose, and when.

---

[The package, 6:20 to 6:50]

Here's what the package holds. The apply link. The reason it matched. And a draft cover note, written from the job posting and my profile.

I read the note, I edit it, and I apply by hand, on LinkedIn, in my own browser.

I stay in control. The tool did the reading. I did the deciding.

---

[Safety, 6:50 to 7:30]

Now the part I'm most careful about. Zero submits.

That's not a promise I'm making from memory. It's a test that runs every time the code changes. The Submit path is wired to fail closed. It refuses to act.

Easy Apply automation is not part of this build. I tried it. The form did not open reliably in automation, so I did not ship it.

I'd rather show you a tool that does less, and does it honestly.

---

[Alerts, 7:30 to 8:00]

Last feature. Set a time, and it runs a search at that time, every day.

For example, two in the afternoon. New matches come to Telegram. Old ones are never repeated, because every job is recorded the first time it appears.

You can leave it running in its own window, next to the Telegram listener.

---

[Recap, 8:00 to 8:20]

So here are the five things.

It reads the results for you.
It scores each job, with a reason.
It records every decision.
It asks you before anything moves.
And it never submits.

---

[Call to action, 8:20 to 8:45]

The code, the spec, and the test list are in the project folder. Everything I showed you is there.

Set one search. Let it run. See what reaches your phone.

And if you do, tell me what it sent you.

---

Before you record:
1. Fill every [N] and [M] from your own run. Do not read a number you have not seen on screen.
2. Time one full read with a stopwatch. Aim for 8:30 and stay under 9:00.
3. If you run short, add detail to the reveal and the live run. Those scenes carry the story.
