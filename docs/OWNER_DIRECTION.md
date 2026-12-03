# Owner direction, as recorded in the code and the decision log

These are the project owner's own words, quoted in source comments by the build agent. Each one is a product call that changed the code. The agent wrote the comments and the words are the owner's.

23 distinct quotes, oldest first. Extracted from code comments, then hand-checked: model replies the owner was reacting to, and sentence fragments, were removed. Section 2 covers `DECISIONS.md`. Profanity has been removed from one quote.

- **2026-11-18** "Exit lags"
  - `backend/app/engine.py:604`
- **2026-11-18** "you are neutral, friendly and unassuming; Rien is always dark and aggressive"
  - `frontend/src/styles.css:3`
- **2026-11-18** "more immersive"
  - `frontend/src/styles.css:252`
- **2026-11-20** "do it at reading speed"
  - `frontend/src/rewind.ts:18`
- **2026-11-20** "too much going on... not professional"
  - `frontend/src/styles.css:377`
- **2026-11-21** "this feels flat"
  - `backend/app/engine_v2.py:292`
- **2026-11-21** "giving up so easily?"
  - `scripts/build_moves.py:398`
- **2026-11-22** "Build it and do it well"
  - `backend/app/analyse.py:199`
- **2026-11-22** "too wordy"
  - `frontend/src/styles.css:621`
- **2026-11-24** "v1 goes... v2 stays"
  - `backend/app/engine_v2.py:349`, `scripts/eval/replay.py:11`, `scripts/eval/run.py:46`
- **2026-11-24** "this guy doesn't do anything else"
  - `backend/app/planner.py:161`, `prompts/read-plan.md:135`
- **2026-11-24** "cant tell why the model did what it did"
  - `backend/app/reveal_v2.py:221`
- **2026-11-24** "all of it bugs me... even the graph... too dense"
  - `scripts/e2e_ui.py:348`
- **2026-11-25** "RIEN is forgetful, that's the issue"
  - `backend/app/board.py:23`
- **2026-11-25** "it is not very effective at teaching if we don't emulate reality"
  - `backend/app/quiz.py:7`, `backend/app/safety/outputs.py:261`
- **2026-11-25** "would be useful for more than just code"
  - `frontend/src/rich.ts:8`
- **2026-11-25** "too scarce"
  - `frontend/src/study.ts:190`
- **2026-12-01** "making the themes universal is better"
  - `frontend/src/frame.ts:177`, `frontend/src/styles.css:8`
- **2026-12-01** "one or two videos per section that can be played natively"
  - `frontend/src/study.ts:37`
- **2026-12-01** "starting lessons with all the tabs closed is a better way of doing things"
  - `frontend/src/study.ts:130`
- **2026-12-02** "quiz model is unreliable"
  - `backend/app/engine_quiz.py:94`
- **2026-12-02** "lets just have rien write a quiz question as the default"
  - `backend/app/routes.py:162`
- **2026-12-02** "I expected 2 pages max"
  - `frontend/src/reveal.ts:1`

## 2. Quoted in `DECISIONS.md`

30 more quotes from the decision log, oldest first, with the line they appear on. Test messages, duplicates of section 1, and task descriptions written by the agent were removed.

- **2026-11-16** "I won't move forward with a messy code base"  
  `DECISIONS.md:297`
- **2026-11-16** "Let's finish everything in the roadmap"  
  `DECISIONS.md:322`
- **2026-11-18** "fix the headers"  
  `DECISIONS.md:338`
- **2026-11-18** "We cannot guarantee red will always stand out"  
  `DECISIONS.md:426`
- **2026-11-19** "Do it all... But do everything else"  
  `DECISIONS.md:339`
- **2026-11-20** "RIEN is the main attraction. It has to be smart... I'm looking for a proper fix... Not shortcuts"  
  `DECISIONS.md:352`
- **2026-11-21** "this feels flat. The safeties must be too strict"  
  `DECISIONS.md:362`
- **2026-11-21** "a standalone entry called Analyse... We just analyze. We dont point people to resources for now. paste and txt for the demo. One pass"  
  `DECISIONS.md:370`
- **2026-11-21** "we do not give relationship advice"  
  `DECISIONS.md:371`
- **2026-11-21** "Invite codes are probably better. Like at the end of the EULA... a master code for me. And like 20 other codes for testers"  
  `DECISIONS.md:377`
- **2026-11-21** "Just do all of them... in a way that makes sense. Don't go on burning $30 on simulations... I need to have an account"  
  `DECISIONS.md:385`
- **2026-11-21** "running 40 turn simulations is pointless and kinda expensive"  
  `DECISIONS.md:392`
- **2026-11-21** "Let's stop testing. If the prompts are faulty... We need to improve them"  
  `DECISIONS.md:396`
- **2026-11-21** "make the humor, alongside the facts more engaging and less redundant"  
  `DECISIONS.md:402`
- **2026-11-21** "the reload feature sucks. It does nothing"  
  `DECISIONS.md:404`
- **2026-11-21** "It's sole purpose is manipulation"  
  `DECISIONS.md:414`
- **2026-11-22** "The reveal is a wordy name. Section is too wordy. Let's simplify and show good info. Lose menu numbering"  
  `DECISIONS.md:412`
- **2026-11-22** "the empty strip under Rien's bubbles"  
  `DECISIONS.md:413`
- **2026-11-22** "Okay sure I'll do that. Move on."  
  `DECISIONS.md:414`
- **2026-11-22** "It wanted me to ask about the study"  
  `DECISIONS.md:414`
- **2026-11-22** "Okay let's write better rules.... Be thorough"  
  `DECISIONS.md:415`
- **2026-11-22** "Gooo. I need rien at maximum power!!!"  
  `DECISIONS.md:418`
- **2026-11-25** "telling a model to stop... when you have the ability to just turn off the computer... is dumb. I am fine avoiding suicidal and homicidal speak. But I genuinely do not care about stop. You can LEAVE... all of these deemed refusals are dumb, when the human can just leave. I wont have it."  
  `DECISIONS.md:420`
- **2026-11-26** "regex is unreliable for inference. We have already proved that"  
  `DECISIONS.md:452`
- **2026-11-26** "I uploaded to analysis, it did not return the entire analysed conversation. What about having a simulated chat window... displaying the messages the way you'd expect them to appear in a messenger app. The AI analysis can be presented in a pop up box... sort of like flag."  
  `DECISIONS.md:492`
- **2026-11-27** "RIEN is kinda flat... time to make it a shape shifter"  
  `DECISIONS.md:498`
- **2026-11-27** "were added for a reason"  
  `DECISIONS.md:513`
- **2026-11-30** "no sessions exist in production beyond my own testing"  
  `DECISIONS.md:519`
- **2026-12-01** "making the themes universal is better"  
  `DECISIONS.md:527`
- **2026-12-02** "with it turned on, RIEN is performing better."  
  `DECISIONS.md:488`
