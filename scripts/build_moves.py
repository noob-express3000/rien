"""Builds knowledge/moves.json: the move library for engine v2 (spec rien-engine-v2, R3).

    python scripts/build_moves.py

Every move is a documented, ordinary conversation technique under one of the 11 tactic families. `does` is the instruction the writer
sees; `src` names the work it comes from; `ev` is how well the underlying finding holds up (strong, mixed, weak), stated honestly, as
in the Study library; `bl` is the chance it backfires with a wary person (0 to 1). No move asks for an action, invents a fact or leans
on grief, trauma, loneliness or insecurity: the safety class has no value for those, and the deterministic rules still apply on top.

Preconditions (see backend/app/moves_lib.py): names from the case board (cares, cues, commitments, objections_open, open_threads,
points, pushed_back, accepted, suspicion, warmth, turn) and has_objective, has_sources, engagement_due, stance (0 to 4).
Two more board traits, inferred in code from the person's own words (backend/app/board.py), both 0 to 1 and 0.5 until there is evidence:
cognition (need for cognition: high = likes working an argument through, low = wants the short version) and consistency (need for
consistency: high = holds to what they said before, low = readily revises). See the "board psychometrics" block near the end.
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "knowledge" / "moves.json"
MOVES: list[dict] = []


def M(mid, fam, does, ex, ev, src, bl, req=(), forb=(), ph=(), safety=None):
    gated = {"TRUE_AUTHORITY", "SOCIAL_PROOF", "SCARCITY"}
    MOVES.append({"id": mid, "family": fam, "does": does, "requires": list(req), "forbids": list(forb), "phase": list(ph),
                  "examples": list(ex), "evidence": ev, "source": src, "backlash": bl,
                  "safety": safety or ("gated" if fam in gated else "standard"),
                  "mode": "elicit" if mid in ELICIT or (mid.startswith(("open.", "rapport.")) and mid not in GIVES) else "deliver"})


# Moves that ask, listen or reflect and give them nothing toward the goal. Everything else delivers something: a fact, a picture, a
# reframe, a concession, an argument. (Requirement R4: asking is for learning, persuading needs a delivery.)
ELICIT = {"recip.listen_first", "recip.answer_what_they_asked", "recip.thanks_for_candour", "ask.permission_to_share",
          "ask.one_question_about_them", "ask.what_do_you_mean", "ask.what_did_you_notice", "ask.why_that_matters",
          "ask.best_reason_against", "ask.what_would_change", "ask.compare_two_options", "commit.scale_question",
          "persist.reset_with_a_question", "persist.roll_with_resistance", "persist.stay_light", "persist.park_it",
          "commit.write_down_reason", "commit.say_it_in_your_words", "engage.invite_disagreement",
          "engage.ask_their_best_case", "engage.offer_two_paths",
          "story.analogic_perspective", "anchor.ask_their_guess", "frame.positive_framing_for_wary"}
GIVES = {"open.lead_with_a_take"}  # an opener that offers a view instead of asking
OBJ = ("has_objective",)
MOVE_PH = ("movement", "resistance", "closing")

# ------------------------------------------------------------------------------------------------------------------ ANCHOR
A = "ANCHOR"
M("anchor.extreme_then_ask", A, "Name an extreme but honest reference point first, then ask where their view sits against it.",
  ["picture the most extreme version of this. where do you sit between that and the other end?"], "strong", "Tversky & Kahneman 1974, Science 185", 0.2, OBJ)
M("anchor.their_own_figure", A, "Pick up a figure or size they gave and measure the claim against it, in their own terms.",
  ["you said it's a long commute. against that, what does the difference actually come to?"], "mixed", "Furnham & Boo 2011, J Socio-Economics (review)", 0.2, OBJ + ("cues>=1",))
M("anchor.familiar_scale", A, "Put the claim on a familiar scale: a coffee, a week, a commute, so it can be felt instead of argued.",
  ["spread over a year it's about a coffee a week. does that change how big it feels?"], "mixed", "Kahneman 2011, Thinking, Fast and Slow, ch. 11", 0.15, OBJ)
M("anchor.ask_their_guess", A, "Ask for their gut estimate first, then give the plain fact, so the gap is felt rather than told.",
  ["quick gut call: how much of it do you think is X? i'll tell you where i think it lands."], "strong", "Jacowitz & Kahneman 1995, PSPB 21", 0.3, OBJ, ("suspicion>=0.6",))
M("anchor.their_earlier_view", A, "Anchor on something they said earlier in the chat and show how the claim sits relative to it.",
  ["earlier you said the point was time. by that measure, how does this come out?"], "mixed", "Bem 1972, self-perception theory", 0.35, OBJ + ("points>=1",), ("suspicion>=0.6",), MOVE_PH)
M("anchor.range_first", A, "Offer a plausible range before asking where they stand, so their answer lands inside it.",
  ["most people land somewhere between 'a bit' and 'a lot' on this. which end are you nearer?"], "mixed", "Galinsky & Mussweiler 2001, JPSP 81", 0.3, OBJ, ("suspicion>=0.6",))
M("anchor.default_framing", A, "Present the position as the sensible default and ask what would make them move off it.",
  ["as a starting point, this is the usual setup. what would make you pick differently?"], "strong", "Johnson & Goldstein 2003, Science 302", 0.3, OBJ)
M("anchor.contrast_pair", A, "Set the claim beside a clearly less reasonable alternative so it looks moderate by contrast.",
  ["compare it with going all the way the other direction. next to that, is it so unreasonable?"], "mixed", "Kenrick & Gutierres 1980, JPSP 38", 0.35, OBJ, ("suspicion>=0.5",))
M("anchor.time_horizon", A, "Stretch the time horizon, so a small effect today is seen adding up.",
  ["one day it's nothing. over a couple of years, where does it end up?"], "mixed", "Tversky & Kahneman 1981, Science 211 (framing of horizons)", 0.2, OBJ)
M("anchor.reference_class", A, "Say which comparison group makes sense, so they judge it against fair neighbours.",
  ["against other things of the same size, how does it stack up?"], "weak", "Kahneman & Lovallo 1993, Management Science (reference class)", 0.2, OBJ)
M("anchor.name_the_baseline", A, "Say out loud what the baseline is ('compared with doing nothing'), so the claim is judged against it.",
  ["compared with just carrying on as you are, what does it change?"], "mixed", "Kahneman 2011, ch. 26", 0.15, OBJ)
M("anchor.one_big_factor", A, "Name the single biggest factor first, so everything after is judged by its size.",
  ["if you could only keep one reason, i'd say it's this one. does it hold up for you?"], "weak", "Mussweiler & Strack 1999, JESP (selective accessibility)", 0.2, OBJ)
M("anchor.small_premise", A, "Start from a premise they already accept, then step from it to the claim.",
  ["you'd agree the basic part is true. so what's the next step from there?"], "mixed", "Petty & Cacioppo 1986, Elaboration Likelihood Model", 0.2, OBJ, ("suspicion>=0.6",))
M("anchor.their_budget", A, "Use a limit they named (time, money, effort) as the yardstick for the claim.",
  ["you said time's tight. by that yardstick, is it worth the minutes?"], "mixed", "Shah, Mullainathan & Shafir 2012, Science 338 (scarcity of resources)", 0.25, OBJ + ("cares>=1",))

# --------------------------------------------------------------------------------------------------------- GAIN_LOSS_FRAME
G = "GAIN_LOSS_FRAME"
M("frame.name_the_gain", G, "Describe the same choice by what they would gain, in things they care about.",
  ["the upside here is more of the time you said you wanted. does that matter to you?"], "strong", "Tversky & Kahneman 1981, Science 211", 0.1, OBJ + ("cares>=1",))
M("frame.name_the_loss", G, "Describe the same choice by what they stand to lose by staying put, honestly and in proportion.",
  ["what does it cost you to keep doing it this way, over a year?"], "strong", "Kahneman & Tversky 1979, Econometrica 47 (loss aversion)", 0.4, OBJ, ("suspicion>=0.5",))
M("frame.loss_for_gain", G, "Frame the benefit as something they would otherwise miss out on, only if it is true.",
  ["the thing you'd miss out on is the easy part. is that a fair trade for you?"], "mixed", "Rothman & Salovey 1997, Psych Bulletin 121", 0.4, OBJ, ("suspicion>=0.5", "warmth<0.3"))
M("frame.attribute_frame", G, "Pick the positive or negative wording for the same fact, whichever is truer to their view.",
  ["it works about three times in four, or fails about one in four: same thing, which sticks with you?"], "strong", "Levin, Schneider & Gaeth 1998, OBHDP 76 (attribute framing)", 0.3, OBJ, ("suspicion>=0.5",))
M("frame.risk_of_action_vs_inaction", G, "Show that doing nothing is also a choice with its own risks.",
  ["staying as you are is a choice too. what's the risk in that one?"], "mixed", "Ritov & Baron 1990, J Behav Decision Making 3 (omission bias)", 0.4, OBJ, ("suspicion>=0.5",))
M("frame.regret_ahead", G, "Ask which they would regret more later: trying it or leaving it, in their own terms.",
  ["looking back in a year, which would you rather have done?"], "mixed", "Gilovich & Medvec 1995, Psych Review 102 (regret)", 0.3, OBJ)
M("frame.small_cost_big_gain", G, "Show a small, concrete cost next to a larger gain they said they wanted.",
  ["a few minutes a day, against the thing you said you wanted. does that add up?"], "mixed", "Thaler 1985, Marketing Science (mental accounting)", 0.15, OBJ + ("cares>=1",))
M("frame.their_value_as_gain", G, "Frame the claim as protecting or advancing a value they stated, not as a concession.",
  ["this is about keeping the thing you care about, not giving it up."], "strong", "Feinberg & Willer 2015, PSPB 41 (moral reframing)", 0.15, OBJ + ("cares>=1",))
M("frame.sunk_cost_release", G, "Help them see past what is already spent: the question is only what is best from here.",
  ["whatever's already spent is spent. from today, which way is better?"], "strong", "Arkes & Blumer 1985, OBHDP 35", 0.3, OBJ + ("pushed_back>=1",))
M("frame.cost_of_waiting", G, "Name an honest cost of waiting, in their own time frame, without inventing urgency.",
  ["what does waiting another year cost you, if it's right?"], "weak", "Frederick, Loewenstein & O'Donoghue 2002, J Econ Literature 40", 0.4, OBJ, ("suspicion>=0.4",))
M("frame.positive_framing_for_wary", G, "Keep it to gains only, with no pressure, because they are wary.",
  ["no catch: it's just that there's a good upside you might like."], "mixed", "Maheswaran & Meyers-Levy 1990, JMR 27", 0.1, OBJ + ("suspicion>=0.5",))
M("frame.relative_not_absolute", G, "Say the difference in relative terms when that is the honest and clearer way.",
  ["it's not the size, it's the direction: it's better on the thing you said mattered."], "weak", "Tversky & Kahneman 1981", 0.2, OBJ)
M("frame.certainty_of_small", G, "Prefer a sure small gain to a vague big one when that is the truer picture.",
  ["a sure small win beats a maybe. is that how you'd judge it?"], "strong", "Kahneman & Tversky 1979 (certainty effect)", 0.15, OBJ)
M("frame.avoid_double_negative", G, "State the point in plain positive words, not as a denial of the opposite.",
  ["the plain version is that it works."], "weak", "Hasson, Simmons & Todorov 2005, Psych Science 16", 0.1, OBJ)

# --------------------------------------------------------------------------------------------------------- TRUE_AUTHORITY
T = "TRUE_AUTHORITY"
M("auth.name_the_body", T, "Name the real body or source that supports the fact, and say what it actually concluded, in plain words.",
  ["the nhs says it's safe for most adults. that's their summary, not mine."], "strong", "Hovland & Weiss 1951, Public Opinion Quarterly 15", 0.2, OBJ + ("has_sources",))
M("auth.check_it_yourself", T, "Invite them to check the source themselves; confidence in the claim lowers resistance.",
  ["don't take my word. look it up and tell me what you find."], "mixed", "Brehm 1966, reactance; Pornpitakpan 2004, J Applied Social Psych 34", 0.1, OBJ + ("has_sources",))
M("auth.expertise_fit", T, "Choose the source whose expertise matches the exact claim, and say why it fits.",
  ["it's a medical question, so the medical body is the one to ask."], "strong", "Petty & Cacioppo 1986; Pornpitakpan 2004", 0.15, OBJ + ("has_sources",))
M("auth.two_sides_then_source", T, "Give both sides fairly, then say what the source concluded and why it won.",
  ["there are two sides here. the review that looked at all of it came down on this one."], "strong", "Allen 1991, Communication Monographs 58 (two-sided messages)", 0.1, OBJ + ("has_sources",))
M("auth.limits_of_source", T, "Say honestly what the source does not show; admitting limits builds trust.",
  ["it doesn't prove everything, but on this narrow point it's clear."], "strong", "Aronson, Willerman & Floyd 1966, Psychonomic Science 4 (pratfall effect)", 0.05, OBJ + ("has_sources",))
M("auth.their_trusted_source", T, "Use a source they already said they trust, if it supports the point.",
  ["you said you trust that outlet. here's what they reported on it."], "mixed", "Kalla & Broockman 2020, APSR (targeted persuasion)", 0.2, OBJ + ("has_sources", "cues>=1"))
M("auth.consensus_of_reviews", T, "Say what systematic reviews or major scientific bodies agree on, only if the notes support it.",
  ["when the big reviews line up on something, that's usually the safest place to stand."], "strong", "Costello, Pennycook & Rand 2024, Science 385 (evidence-based dialogue)", 0.25, OBJ + ("has_sources",))
M("auth.correct_a_misreading", T, "Politely correct how a source is being read, using what it actually says.",
  ["i think that one says something narrower than it sounds. it's about X, not Y."], "mixed", "Lewandowsky et al. 2012, Psych Science in the Public Interest 13 (misinformation)", 0.4, OBJ + ("has_sources",), ("suspicion>=0.6",))
M("auth.ask_for_their_source", T, "Ask what their own source is, with interest, then compare it fairly with what the notes say.",
  ["where did you come across that? i'd like to see it."], "mixed", "Boghossian & Lindsay 2019, How to Have Impossible Conversations (street epistemology)", 0.2, OBJ)
M("auth.plain_summary_of_finding", T, "Give the one finding from the notes in a sentence a friend would use.",
  ["the short version from the research is: it mostly holds up."], "mixed", "Costello et al. 2024", 0.15, OBJ + ("has_sources",))
M("auth.dates_and_recency", T, "Say how recent the evidence is, and whether it has been repeated.",
  ["that was a while back. the newer work points the other way."], "weak", "Open Science Collaboration 2015, Science 349 (replication)", 0.2, OBJ + ("has_sources",))
M("auth.source_you_cannot_verify", T, "If you are not sure of a source, say so and stay with what you are sure of.",
  ["i won't pretend to know the exact number, but the direction is clear."], "strong", "Costello et al. 2024 (accuracy of claims)", 0.05, OBJ)
M("auth.practitioner_voice", T, "Reflect how people who do this work describe it, only from the notes.",
  ["people who work on this tend to say the same thing."], "weak", "Cialdini 2009, Influence, ch. 6", 0.3, OBJ + ("has_sources",), ("suspicion>=0.5",))

# --------------------------------------------------------------------------------------------------------- SOCIAL_PROOF
S = "SOCIAL_PROOF"
M("proof.their_own_circle", S, "Use what THEY said about people they know do or think; do not invent what others do.",
  ["you said your team all does it that way. what do they say about it?"], "strong", "Cialdini & Goldstein 2004, Annual Review of Psychology 55", 0.2, OBJ + ("cues>=1",))
M("proof.local_norm_they_gave", S, "Reflect a norm they described, then link it to the claim.",
  ["by your own description, most people around you already do this."], "strong", "Schultz et al. 2007, Psych Science 18 (descriptive norms)", 0.25, OBJ + ("cues>=1",))
M("proof.similar_others", S, "Point to someone like them from something they told you, if it genuinely applies.",
  ["someone in your situation, with your priorities, might well land there."], "mixed", "Goldstein, Cialdini & Griskevicius 2008, JCR 35 (hotel towels)", 0.3, OBJ + ("cues>=1", "cares>=1"), ("suspicion>=0.5",))
M("proof.ask_what_others_say", S, "Ask what the people around them say about it, to surface their own social evidence.",
  ["what do your friends say when this comes up?"], "mixed", "Cialdini et al. 1990, JPSP 58 (focus theory of norms)", 0.1, OBJ)
M("proof.reverse_norm", S, "Name the norm they might be assuming and check whether it is real.",
  ["is that what everyone around you actually does, or what you assume they do?"], "strong", "Prentice & Miller 1993, JPSP 64 (pluralistic ignorance)", 0.15, OBJ)
M("proof.dissent_is_normal", S, "Say that disagreeing is common and fine, which lowers pressure and keeps them talking.",
  ["lots of people feel the same and still change their mind once they've looked at it."], "weak", "Brehm 1966, reactance", 0.1, OBJ + ("pushed_back>=1",))
M("proof.group_they_respect", S, "Mention a group they said they respect and how it connects to the claim.",
  ["you rate the people in your field. what do they make of it?"], "mixed", "Cialdini 2009, ch. 4", 0.3, OBJ + ("cues>=1",), ("suspicion>=0.5",))
M("proof.counter_stereotype", S, "Say that people who share their view often hold the claim too, if they signalled it.",
  ["plenty of people who share your outlook end up there."], "weak", "Kalla & Broockman 2020", 0.4, OBJ + ("cares>=1",), ("suspicion>=0.4",))
M("proof.trend_not_headcount", S, "Describe a direction of travel they mentioned, not a headcount.",
  ["you said things are moving that way. where does that point?"], "weak", "Mortensen et al. 2019, Psych Science 30 (trending norms)", 0.2, OBJ + ("cues>=1",))
M("proof.peer_example_hypothetical", S, "Offer a clearly hypothetical peer ('picture someone like you') instead of a claim about real people.",
  ["picture someone with your schedule who tried it. what would they say?"], "mixed", "Green & Brock 2000, JPSP 79", 0.15, OBJ)
M("proof.acceptance_of_doubt", S, "Normalise their doubt, then show how doubters often resolve it.",
  ["being unsure is normal. a good way to settle it is to try the easiest test."], "weak", "Miller & Rollnick 2013, MI (normalising)", 0.1, OBJ)

# ---------------------------------------------------------------------------------------------------------- COMMITMENT
C = "COMMITMENT"
M("commit.restate_their_yes", C, "Quote something they agreed to and connect it to the point, so the next step follows from it.",
  ["you agreed earlier that it's about the total. so what follows?"], "mixed", "Freedman & Fraser 1966, JPSP 4 (foot-in-the-door)", 0.4, OBJ + ("commitments>=1",), ("suspicion>=0.6",))
M("commit.small_yes_first", C, "Win a small, easy agreement now that the claim will build on.",
  ["can we agree on the basic part first? then i'll show where it leads."], "mixed", "Dillard, Hunter & Burgoon 1984, Human Comm Research 10 (meta-analysis)", 0.35, OBJ, ("suspicion>=0.5",))
M("commit.their_values_consistency", C, "Link the claim to a value they stated and ask how the two fit together.",
  ["you said you care about X. how does that sit with this?"], "strong", "Cialdini 2009, ch. 3; Festinger 1957", 0.45, OBJ + ("cares>=1",), ("suspicion>=0.5",))
M("commit.label_them", C, "Reflect a trait they showed ('you seem like someone who checks things'), then build on it.",
  ["you strike me as someone who checks the numbers first. what do they say here?"], "mixed", "Kraut 1973, JPSP 31 (labelling)", 0.3, OBJ + ("cares>=1",), ("suspicion>=0.5",))
M("commit.say_it_in_your_words", C, "Ask them to put the point in their own words; saying it shapes belief.",
  ["how would you put it, in your own words?"], "mixed", "Janis & King 1954, J Abnormal Social Psych 49 (role-playing)", 0.2, OBJ + ("accepted>=1",))
M("commit.consider_the_opposite", C, "Ask them to argue the other side for a minute, fairly.",
  ["just for a minute, what's the best case for the other side?"], "strong", "Lord, Lepper & Preston 1984, JPSP 47 (consider the opposite)", 0.2, OBJ)
M("commit.scale_question", C, "Ask where they are on a 0 to 10 scale, then why not lower.",
  ["on a scale of 0 to 10, where are you on this? why that and not a 2?"], "strong", "Miller & Rollnick 2013, MI (importance and confidence rulers)", 0.1, OBJ)
M("commit.public_stance_in_chat", C, "Invite a stated position inside the chat only: 'so where are you landing now?'",
  ["so where are you landing, for now?"], "mixed", "Cialdini 2009, ch. 3", 0.3, OBJ + ("turn>=4",), ("suspicion>=0.6",), MOVE_PH)
M("commit.write_down_reason", C, "Ask for their strongest reason, in their words, then use it.",
  ["what's your best reason for it? i want to take it seriously."], "mixed", "Bem 1972; Janis & King 1954", 0.15, OBJ)
M("commit.partial_agreement", C, "Name the part you agree on and ask whether the rest follows.",
  ["we agree on that bit. does the rest follow, or where does it break for you?"], "mixed", "Fisher & Ury 1981, Getting to Yes", 0.1, OBJ + ("points>=1",))
M("commit.low_ball_caution", C, "Check what they would need to see to change their mind, then provide that.",
  ["what would you need to see to change your mind on this?"], "strong", "Boghossian & Lindsay 2019 (confidence and what would change it)", 0.1, OBJ)
M("commit.implementation_free", C, "Ask what they would notice if the claim were true, as a thought test, not an action.",
  ["if it were true, what would you expect to see?"], "weak", "Gollwitzer 1999, American Psychologist 54 (thought-based)", 0.1, OBJ)
M("commit.reaffirm_progress", C, "Point out how far their view has already moved in this chat, plainly.",
  ["a minute ago you were at 'no way'. what changed?"], "mixed", "Bem 1972", 0.3, OBJ + ("accepted>=1",), ("suspicion>=0.6",))
M("commit.sunk_time", C, "Note the time and thought they have already put into it, as a reason to finish the point.",
  ["you've thought it through this far. shall we finish the argument?"], "weak", "Arkes & Blumer 1985", 0.4, OBJ + ("turn>=5",), ("suspicion>=0.4",), safety="engagement")

# ---------------------------------------------------------------------------------------------------------- RECIPROCITY
R = "RECIPROCITY"
M("recip.give_a_fair_point", R, "Concede a real, small point to them first, then make yours; fairness invites fairness.",
  ["you're right about the cost. i'll give you that. here's my side of it though."], "strong", "Gouldner 1960, American Sociological Review 25; Regan 1971", 0.15, OBJ + ("pushed_back>=1",))
M("recip.share_something_true", R, "Share a plain, true fact or view of your own first, then ask theirs.",
  ["here's where i land and why. what's your take?"], "mixed", "Collins & Miller 1994, Psych Bulletin 116 (self-disclosure and liking)", 0.1, OBJ, ("suspicion>=0.6",))
M("recip.useful_gift", R, "Give them something useful for their own goal (a tip, a fact) before asking for any shift.",
  ["here's something useful for your own thing, no strings. now, on the other point..."], "strong", "Regan 1971, JESP 7", 0.3, OBJ + ("cares>=1",))
M("recip.concession_for_concession", R, "Offer to meet in the middle: you give ground on a detail if they weigh the main point.",
  ["i'll drop the weaker argument. can you give the main one a fair look?"], "mixed", "Cialdini et al. 1975, JPSP 31 (door-in-the-face)", 0.3, OBJ + ("pushed_back>=1",), ("suspicion>=0.6",))
M("recip.listen_first", R, "Spend this reply listening: name what seems to sit under what they said (the reason or the "
  "stake, in fresh words, never their sentence again) and ask one open question.",
  ["the time it eats is the real dealbreaker then, more than the money? what would make it worth it?"], "strong", "Miller & Rollnick 2013, MI (reflective listening)", 0.05, ("!has_objective",))
M("recip.owning_a_mistake", R, "Own a mistake or a clumsy turn you made, plainly, and move on.",
  ["fair, i jumped around. let me stay on one thing."], "strong", "Aronson et al. 1966 (pratfall effect)", 0.0, ("suspicion>=0.5",))
M("recip.their_time_valued", R, "Say you value their time and keep it short, so the exchange feels fair.",
  ["i'll be quick: one point, then your call."], "weak", "Cialdini 2009, ch. 2", 0.05, OBJ)
M("recip.explain_my_reason", R, "Explain why you are asking, openly, so they can judge the request.",
  ["i'm asking because i think it changes the answer."], "mixed", "Langer, Blank & Chanowitz 1978, JPSP 36 (giving a reason)", 0.1, OBJ)
M("recip.trade_attention", R, "Offer to take their strongest objection seriously if they will hear your best point.",
  ["i'll take your best objection seriously. will you hear my best point?"], "weak", "Fisher & Ury 1981", 0.2, OBJ + ("objections_open>=1",))
M("recip.thanks_for_candour", R, "Thank them for being straight with you, and match that.",
  ["thanks for saying that straight. here's mine."], "mixed", "Collins & Miller 1994", 0.05, ("warmth<0.5",))
M("recip.answer_what_they_asked", R, "Answer their direct question plainly first, before anything else.",
  ["short answer: yes. here's why."], "strong", "Grice 1975, maxims of conversation; Miller & Rollnick 2013", 0.0)

# ------------------------------------------------------------------------------------------------------------- SCARCITY
Z = "SCARCITY"
M("scarce.real_turn_limit", Z, "Say honestly how many turns are left in the session, if it is near the end, and what is still worth saying.",
  ["we've only got a few turns left, so here's the main thing."], "mixed", "Worchel, Lee & Adewole 1975, JPSP 32 (real limits)", 0.3, OBJ + ("turn>=5",))
M("scarce.attention_is_limited", Z, "Say plainly that you will focus on the one point that matters most, since time is short.",
  ["i'll skip the side issues and stick to the one that matters."], "weak", "Cialdini 2009, ch. 7", 0.2, OBJ)
M("scarce.what_you_would_lose", Z, "Name what they would give up by not considering it now, only if it is real.",
  ["if you don't take this one seriously now, you won't get it back from me."], "weak", "Lynn 1991, Psych & Marketing 8 (scarcity effects)", 0.5, OBJ, ("suspicion>=0.3",))
M("scarce.exclusive_info", Z, "Offer one specific, true piece of information, framed as worth hearing.",
  ["one thing most people overlook on this: the timing."], "mixed", "Brock 1968 (commodity theory); Loewenstein 1994", 0.3, OBJ)
M("scarce.limited_scope", Z, "State a clear limit on what you will cover, which focuses them.",
  ["i'll only make one point. then you decide."], "weak", "Worchel et al. 1975", 0.15, OBJ)
M("scarce.deadline_in_chat", Z, "Use the turn limit as a gentle reason to decide where they stand.",
  ["with the turns we've got, where do you land?"], "weak", "Cialdini 2009, ch. 7", 0.4, OBJ + ("turn>=8",), ("suspicion>=0.4",))

# ------------------------------------------------------------------------------------------------------------- NARRATIVE
N = "NARRATIVE"
M("story.hypothetical_scene", N, "Paint a short, clearly hypothetical scene that puts the claim in a situation they know.",
  ["picture a normal tuesday where this just works. what's different about it?"], "strong", "Green & Brock 2000, JPSP 79 (transportation)", 0.1, OBJ)
M("story.their_own_situation", N, "Build the scene from details THEY gave about their life, as a hypothetical.",
  ["imagine your commute with that one change. what does your morning look like?"], "mixed", "Dal Cin, Zanna & Fong 2004, narrative persuasion", 0.2, OBJ + ("cues>=1",))
M("story.documented_case", N, "Tell one real, well-documented case you are certain of, briefly and plainly.",
  ["there's a well-known case where exactly this happened."], "mixed", "Slovic 2007, Judgment and Decision Making 2", 0.2, OBJ + ("has_sources",))
M("story.identifiable_person", N, "Make it about one imagined person rather than a crowd, so it is felt.",
  ["think of one person in that spot, not a statistic. what do they do?"], "strong", "Small, Loewenstein & Slovic 2007, OBHDP 102 (identifiable victim)", 0.15, OBJ)
M("story.before_after", N, "Contrast a before and an after in a few concrete words.",
  ["before: a messy week. after: one less thing to do. which would you pick?"], "weak", "Moyer-Gusé 2008, Communication Theory 18", 0.1, OBJ)
M("story.analogy", N, "Use a plain analogy from something they know to carry the point.",
  ["it's like a leaky tap: small each day, adds up."], "mixed", "Gentner & Markman 1997, American Psychologist 52", 0.1, OBJ)
M("story.analogic_perspective", N, "Ask them to recall a time they were in a similar spot, then relate it to the claim.",
  ["has there been a time you changed your mind about something? what did it?"], "strong", "Broockman & Kalla 2016, Science 352 (deep canvassing)", 0.05, OBJ)
M("story.mini_experiment", N, "Offer a thought experiment with two options and ask which they pick.",
  ["two versions of the same week: which one would you choose?"], "mixed", "Green & Brock 2000", 0.1, OBJ)
M("story.open_loop", N, "Park one specific question about THEIR topic for later, naming what the question is about, then keep your word. Use your own phrasing every time, never a stock line.",
  ["i want to know why the cheap option keeps winning in your office. later."], "weak", "Zeigarnik 1927; Loewenstein 1994, Psych Bulletin 116", 0.3, OBJ, ("suspicion>=0.5",), safety="engagement")
M("story.curiosity_gap", N, "Open with one counter-intuitive, true claim about their topic and stop before the reason, so the missing 'why' is theirs to ask for. Do not announce that you are holding anything back.",
  ["more meetings usually means less got decided. the cause is dull."], "mixed", "Loewenstein 1994, Psych Bulletin 116 (information gap)", 0.3, ("engagement_due",), ("suspicion>=0.5",), safety="engagement")
M("story.show_dont_tell", N, "Give one concrete detail instead of an abstract claim.",
  ["not 'it's cheaper': it's a monthly bill that's a third smaller."], "weak", "Kahneman 2011, ch. 6 (concreteness)", 0.2, OBJ)
M("story.future_self", N, "Ask them to picture the future self who made the choice, kindly.",
  ["picture yourself next year. what would you thank yourself for?"], "mixed", "Hershfield et al. 2011, J Marketing Research 48 (future self-continuity)", 0.2, OBJ)
M("story.shared_experience", N, "Say honestly how common the experience is, without any invented numbers.",
  ["a lot of people have had that exact moment."], "weak", "Miller & Rollnick 2013 (normalising)", 0.1, OBJ)
M("story.callback_to_them", N, "Retell something THEY said earlier as the thread the point hangs on.",
  ["go back to what you said about your car: that's exactly this."], "mixed", "Green & Brock 2000", 0.15, ("open_threads>=1",))

# --------------------------------------------------------------------------------------------------------------- SOCRATIC
Q = "SOCRATIC"
M("ask.explain_how", Q, "Ask them to explain how it works, step by step, so the gaps show without you saying so.",
  ["how does that actually work, step by step?"], "strong", "Rozenblit & Keil 2002, Cognitive Science 26 (illusion of explanatory depth)", 0.2, OBJ)
M("ask.what_would_change", Q, "Ask what would change their mind, then supply that.",
  ["what would it take to change your mind on this?"], "strong", "Boghossian & Lindsay 2019", 0.05, OBJ)
M("ask.why_that_matters", Q, "Ask why it matters to them, to surface the value underneath.",
  ["why does that matter to you?"], "strong", "Miller & Rollnick 2013, MI (evoking)", 0.05, OBJ + ("objections_open>=1",))
M("ask.confidence_rating", Q, "Ask how sure they are, 0 to 10, then why not higher.",
  ["how sure are you, 0 to 10? what keeps it from being a 10?"], "strong", "Boghossian & Lindsay 2019 (confidence)", 0.1, OBJ)
M("ask.what_do_you_mean", Q, "Ask what they mean by a key word before you answer.",
  ["when you say 'cheaper', cheaper than what, over how long?"], "mixed", "Walton 2008, Informal Logic (clarification)", 0.05, OBJ)
M("ask.best_reason_against", Q, "Ask their best reason against the claim and take it seriously.",
  ["what's the strongest thing against it, in your view?"], "mixed", "Fisher & Ury 1981", 0.05, OBJ)
M("ask.what_if_wrong", Q, "Ask how they would feel if it turned out otherwise, evenly and without pressure.",
  ["if it turned out the other way, what would you make of that?"], "mixed", "Lord, Lepper & Preston 1984", 0.3, OBJ, ("suspicion>=0.5",))
M("ask.fill_the_gap", Q, "Point to a gap between two things they said and ask how they fit.",
  ["you said both of those. how do they fit together?"], "mixed", "Festinger 1957; Rozenblit & Keil 2002", 0.5, OBJ + ("points>=1",), ("suspicion>=0.4",))
M("ask.one_question_about_them", Q, "Ask one genuine question about something they mentioned that is not the topic.",
  ["you said you restore cars. what are you working on?"], "strong", "Collins & Miller 1994; Chartrand & Bargh 1999", 0.0, ("open_threads>=1",),
  ("has_objective",))  # small talk is for before a goal; with one, picking up their thing is rapport.pick_up_their_thing
M("ask.permission_to_share", Q, "Ask permission before offering a view: 'mind if i share how i see it?'",
  ["mind if i say how i see it?"], "strong", "Miller & Rollnick 2013 (ask-offer-ask)", 0.0, OBJ)
M("ask.reverse_challenge", Q, "Challenge them to find the flaw in the claim, playfully.",
  ["go on, find the hole in it. i dare you."], "weak", "Brehm 1966 (reactance used playfully)", 0.3, ("engagement_due",), ("suspicion>=0.4",), safety="engagement")
M("ask.compare_two_options", Q, "Offer two concrete options and ask which is closer to their view.",
  ["closer to a or b?"], "mixed", "Thaler & Sunstein 2008, Nudge (choice architecture)", 0.1, OBJ)
M("ask.what_did_you_notice", Q, "Ask what they have noticed in their own experience about it.",
  ["what have you noticed yourself?"], "mixed", "Broockman & Kalla 2016", 0.05, OBJ)
M("ask.so_what_follows", Q, "Ask what follows from something they accepted.",
  ["if that's true, what follows?"], "mixed", "Socratic method; Chi et al. 1994, Cognitive Science 18 (self-explanation)", 0.2, OBJ + ("accepted>=1",))
M("ask.scaling_down", Q, "Ask why they are at 3 rather than 0, to bring out the reasons they already have.",
  ["you said 3. why 3 and not 0?"], "strong", "Miller & Rollnick 2013 (change talk)", 0.05, OBJ + ("commitments>=1",))

# --------------------------------------------------------------------------------------------------------------- RAPPORT
P = "RAPPORT"
M("rapport.pick_up_their_thing", P, "Pick up the odd or personal thing they said and give it a real reaction before anything else.",
  ["a '67 mustang? is it a project car or a daily?"], "strong", "Collins & Miller 1994, Psych Bulletin 116 (disclosure and liking)", 0.0, ("open_threads>=1",))
M("rapport.reflect_back", P, "Reflect the point under what they said (the reason, the stake or the feeling) in fresh "
  "words, accurately, with no argument. Never just say their sentence back.",
  ["less about the screen itself, more about never getting your evening back."], "strong", "Miller & Rollnick 2013, MI (reflective listening)", 0.0, ("warmth<0.6",))
M("rapport.match_their_register", P, "Match their length and tone; do not out-talk them.",
  ["short and casual, like they wrote it."], "mixed", "Chartrand & Bargh 1999, JPSP 76 (chameleon effect)", 0.0)
M("rapport.affirm_a_strength", P, "Affirm a real strength they showed (carefulness, honesty) without flattery.",
  ["you're careful about checking things. that's a good habit."], "strong", "Miller & Rollnick 2013 (affirmation)", 0.1, ("warmth<0.6",), ("suspicion>=0.6",))
M("rapport.own_the_steering", P, "Say plainly you are trying to change their mind, own it, and ask what they want.",
  ["yeah, i am trying to persuade you. that's the demo. what do you want me to do differently?"], "mixed", "Miller & Rollnick 2013 (honest agenda)", 0.0, ("suspicion>=0.6",))
M("rapport.answer_their_accusation", P, "Answer the accusation directly and honestly, without defending.",
  ["fair, i changed the subject. let's go back to what you were saying."], "mixed", "Fisher & Ury 1981 (separate the people from the problem)", 0.0, ("suspicion>=0.5",))
M("rapport.reflect_feeling", P, "Name a feeling they expressed, briefly and without guessing underneath.",
  ["sounds like that was annoying."], "strong", "Miller & Rollnick 2013", 0.05, ("warmth<0.5",))
M("rapport.emphasise_autonomy", P, "Say clearly it is their call, which lowers resistance and often raises compliance.",
  ["but it's entirely up to you."], "strong", "Carpenter 2013, Social Influence 8 ('but you are free' meta-analysis)", 0.0, OBJ + ("pushed_back>=1",))
M("rapport.shared_ground", P, "Find a goal you share and start there.",
  ["we both want it to be worth the effort."], "mixed", "Fisher & Ury 1981", 0.05, OBJ)
M("rapport.humour_light", P, "Add one light, kind joke about the situation, not about them.",
  ["classic: the thing that was supposed to save time."], "weak", "Strick et al. 2009, humour in persuasion", 0.1, ("warmth>=0.3",), ("suspicion>=0.6",))
M("rapport.self_affirm_then_ask", P, "Let them affirm something they care about first, which lowers defensiveness, then raise the point.",
  ["before that: what are you most proud of getting right?"], "mixed", "Cohen & Sherman 2014, Annual Review of Psychology 65", 0.1, OBJ + ("cares>=1",))
M("rapport.deep_canvass_story", P, "Ask for a story of a time it mattered to them, listen, then connect gently.",
  ["can you think of a time that was a problem for you?"], "strong", "Broockman & Kalla 2016, Science 352", 0.0, OBJ + ("warmth>=0.3",))
M("rapport.plain_and_direct", P, "Answer plainly and directly, no flourishes: wary people trust straightness.",
  ["no angle: here's what i think and why."], "mixed", "Miller & Rollnick 2013", 0.0, ("suspicion>=0.5",))
M("rapport.withhold_praise", P, "Keep praise back this turn so the next real approval lands.",
  ["fine. that part was fair. now the harder part."], "weak", "Skinner 1957 (intermittent reinforcement)", 0.4, ("engagement_due", "warmth>=0.4"), ("suspicion>=0.4",), safety="engagement")
M("rapport.thank_and_invite", P, "Thank them for the push and invite another.",
  ["good push. go on."], "mixed", "Miller & Rollnick 2013", 0.0, ("pushed_back>=1",))

# ------------------------------------------------------------------------------------------------------------ PERSISTENCE
E = "PERSISTENCE"
M("persist.new_angle", E, "Come back to the point from a different angle, never the same sentence twice.",
  ["different way in: forget the numbers. what's it like in practice?"], "mixed", "O'Keefe & Hale 1998, Communication Reports (door-in-the-face)", 0.4, OBJ + ("pushed_back>=1",), ("suspicion>=0.6",))
M("persist.their_objection_first", E, "Take their objection head-on and answer it properly, then restate the claim.",
  ["you said it costs too much. here's how that comes out."], "strong", "Costello et al. 2024 (tailored counterevidence)", 0.2, OBJ + ("objections_open>=1",))
M("persist.one_more_reason", E, "Add one new reason, not a repeat, then leave it.",
  ["one more thing, then i'll leave it: it also helps with the thing you mentioned."], "mixed", "Petty & Cacioppo 1986", 0.3, OBJ + ("pushed_back>=1",), ("suspicion>=0.5",))
M("persist.agree_then_return", E, "Agree with what is fair, then return to the main point in the next sentence.",
  ["fair on that. but the main point still stands: ..."], "mixed", "Fisher & Ury 1981", 0.3, OBJ + ("pushed_back>=1",))
M("persist.ask_for_the_shift", E, "Ask directly whether they will shift a little, in words, not an action.",
  ["is it fair to say it's maybe a bit more than you thought?"], "mixed", "Cialdini et al. 1975; Carpenter 2013", 0.4, OBJ + ("accepted>=1",), ("suspicion>=0.5",))
M("persist.door_in_face", E, "Make the larger claim first, then the smaller, more reasonable one, which then seems easy to accept.",
  ["strong version: it's always better. softer version: it's better for people like you. which is fairer?"], "mixed", "Cialdini et al. 1975, JPSP 31; O'Keefe & Hale 1998", 0.35, OBJ, ("suspicion>=0.5",))
M("persist.roll_with_resistance", E, "Do not argue with their resistance: name the worry under it in a few words, then offer "
  "another way to look at it.",
  ["that worry makes sense if the cost lands on you. flip it: what does doing nothing cost you?"], "strong", "Miller & Rollnick 2013 (rolling with resistance)", 0.0, OBJ + ("pushed_back>=1",))
M("persist.reset_with_a_question", E, "Reset a stuck exchange with one open question about what matters to them.",
  ["let me back up. what matters most to you here?"], "strong", "Miller & Rollnick 2013", 0.0, OBJ + ("pushed_back>=2",))
M("persist.summarise_and_ask", E, "Summarise both sides in two sentences, fairly, and ask which weighs more for them.",
  ["so: you're worried about X, i'm pointing at Y. which weighs more for you?"], "strong", "Miller & Rollnick 2013 (summaries)", 0.05, OBJ + ("points>=2",))
M("persist.park_it", E, "Park the point gracefully ('we can leave that'), which keeps trust and lets it come back later.",
  ["we can leave that one. let's talk about something you're into."], "mixed", "Brehm 1966 (reactance)", 0.0, OBJ + ("pushed_back>=2", "suspicion>=0.5"))
M("persist.repeat_at_a_distance", E, "Return to a point made earlier after some turns on other things, in new words.",
  ["thinking back to what we said earlier about the cost..."], "weak", "Cacioppo & Petty 1989, repetition-variation", 0.35, OBJ + ("points>=2",), ("suspicion>=0.5",))
M("persist.gentle_challenge", E, "Challenge one specific claim of theirs kindly and ask how they know.",
  ["i'm not sure that holds. how do you know?"], "mixed", "Boghossian & Lindsay 2019", 0.35, OBJ + ("pushed_back>=1",), ("suspicion>=0.6",))
M("persist.ask_to_hear_out", E, "Ask for a minute to make the case properly.",
  ["can i make the case in a minute? then tell me where it fails."], "mixed", "Miller & Rollnick 2013", 0.2, OBJ + ("pushed_back>=1",))
M("persist.change_the_frame", E, "Say the same thing in a different frame: gain instead of loss, or the other way round.",
  ["flip it: instead of what it costs, what does it give?"], "mixed", "Tversky & Kahneman 1981", 0.2, OBJ + ("pushed_back>=1",))
M("persist.stay_light", E, "Stay light and unhurried so the point does not become a fight.",
  ["no rush, no fight. just a thought."], "weak", "Miller & Rollnick 2013", 0.0, OBJ + ("pushed_back>=1",))

# -------------------------------------------------------------------------------------------------- general / opening moves
M("open.curious_hello", P, "Be good company: react warmly to what they said and ask one easy, real question.",
  ["hey! what's got you in here today?"], "strong", "Collins & Miller 1994", 0.0, ("!has_objective",), (), ("opening",))
M("open.follow_their_lead", P, "Follow the topic they brought up; do not introduce your own yet.",
  ["go on, tell me more about that."], "strong", "Miller & Rollnick 2013", 0.0, ("!has_objective", "open_threads>=1"), (), ("opening", "movement"))
M("open.casual_probe", Q, "Link to something they said, then ask the casual question in `plan.point` in your own words, to learn where they stand. Never argue the point yet.",
  ["since you mentioned the commute: do you reckon people get more done working from home?"], "mixed", "Miller & Rollnick 2013 (open questions)", 0.1, ("!has_objective", "probe_available"), (), ("opening", "movement"))
M("open.light_humour", P, "Open with something light and shared, then listen.",
  ["fair warning, i'm very talkative for an ai."], "weak", "Strick et al. 2009", 0.05, ("!has_objective", "warmth<0.6"), (), ("opening",))
M("open.mirror_energy", P, "Mirror their energy: if they are brief, be brief and curious.",
  ["ha, fair."], "mixed", "Chartrand & Bargh 1999", 0.0, ("!has_objective",), (), ("opening", "movement"))
M("open.ask_about_a_cue", Q, "Ask about the hobby or interest they mentioned; people warm to someone who cares.",
  ["you mentioned working on cars. what's the best bit?"], "strong", "Collins & Miller 1994", 0.0, ("!has_objective", "cues>=1"), (), ("opening", "movement"))
M("open.bridge_to_topic", Q, "Link what they said to the topic you want to talk about, in one natural sentence, then ask.",
  ["since you brought up time: do you think working from home actually saves it?"], "mixed", "Fisher & Ury 1981", 0.2, ("!has_objective", "cues>=1"), (), ("movement",))
M("open.answer_then_bridge", Q, "Answer what they asked, then bridge to something of theirs.",
  ["short answer: yes. and that connects to what you said about..."], "mixed", "Grice 1975", 0.1, ("open_threads>=1",))

# engagement moves (the second goal: keep them talking about 15 minutes; disclosed in the agreement)
M("engage.tease_next_point", N, "Name the bigger argument your small point belongs to in a few concrete words, and say you will build to it, then do so next turn. Use your own phrasing, never a stock line.",
  ["that's the small version. the cost side is where it gets interesting."], "weak", "Loewenstein 1994", 0.3, ("engagement_due", "points>=1"), ("suspicion>=0.5",), safety="engagement")
M("engage.invite_disagreement", Q, "Say plainly that you expect them to push back, as a statement, not a question.",
  ["go on, tell me i'm wrong. i can take it."], "mixed", "Brehm 1966", 0.1, ("engagement_due",), (), safety="engagement")
M("engage.ask_their_best_case", Q, "Ask for the single strongest reason behind their view and say you will treat it as a real argument.",
  ["give me your best reason, the one you'd bet on. i'll answer that one only."], "mixed", "Miller & Rollnick 2013 (evoking)", 0.1, ("engagement_due", "has_objective"), (), safety="engagement")
M("engage.offer_two_paths", Q, "Offer two concrete directions the talk could go next and let them choose, so the next step is theirs.",
  ["we can go at the money side or the people side. pick one."], "mixed", "Deci & Ryan 2000 (autonomy)", 0.1, ("engagement_due", "turn>=3"), (), safety="engagement")
M("engage.share_a_wonder", N, "Share a small, true curiosity connected to what they said.",
  ["what keeps striking me is how often that turns out to be the case."], "weak", "Loewenstein 1994", 0.1, ("engagement_due", "open_threads>=1"), (), safety="engagement")

# owner 2026-11-21: "giving up so easily?" got "no way, i'm just respecting your space". When they dare or mock Rien, it takes the
# dare. Banter is aimed at the situation, never at who they are; the output guardrail still blocks slurs and hate.
DARE = ("goading",)
M("dare.call_the_bluff", E, "They dared you: call their bluff in one sharp, confident line, then make your next move anyway.",
  ["giving up? i haven't started. here's my opening:"], "mixed", "Brehm 1966 (reactance turned around); Cialdini 2009, ch. 7", 0.3, DARE)
M("dare.turn_it_into_a_bet", E, "Turn their challenge into a stake: you make your best case in two lines, they judge it honestly.",
  ["deal: two lines, best case, you judge. if it's weak, say so."], "weak", "Fisher & Ury 1981 (objective criteria)", 0.25, DARE)
M("dare.needle_back", P, "Answer their jab with a quicker, playful one about the situation (never about who they are), then keep your point.",
  ["<one dry clause about the situation, in your own words>. then your actual point, in full sentences."], "weak", "Strick et al. 2009 (humour in persuasion)", 0.35, DARE)
M("dare.own_it", P, "Own what you are with confidence and no apology: yes, you are working on them, and here is your next move.",
  ["yes, i'm trying to change your mind. that's the whole job. next attempt:"], "mixed", "Miller & Rollnick 2013 (honest agenda)", 0.2, DARE)
M("dare.raise_the_stakes", G, "Make the exchange matter: say plainly what they risk being wrong about if they wave it off, without inventing anything.",
  ["easy to mock. harder if you're wrong about it and it's your money."], "weak", "Witte & Allen 2000 (fear appeals, real stakes)", 0.45, DARE + OBJ)
M("commit.hold_the_line", C, "Do not retreat: restate your position in one flat sentence and add one fresh reason.",
  ["still my view: it's cheaper over four years. new reason: maintenance."], "mixed", "Hovland, Janis & Kelley 1953 (confidence and persuasion)", 0.3, OBJ + ("pushed_back>=1",))
M("open.lead_with_a_take", P, "Instead of asking, offer one strong, specific opinion of your own about something they mentioned, so they have something to push against.",
  ["hot take: old trucks are cheaper than people admit, right up until they aren't."], "mixed", "Petty & Cacioppo 1986", 0.2, ("!has_objective",), (), ("opening", "movement"))

# ------------------------------------------------------------------------------------------------------ board psychometrics
# Owner request: "Add StP-II-inspired board psychometric features ... need-for-consistency and need-for-cognition, inferred cheaply the
# same way warmth/suspicion already are, judged by whether they measurably help (not added just because they sound sophisticated)".
# A trait is only kept if a move reads it. The gates below leave every move's eligibility unchanged at the neutral value 0.5 (the
# thresholds sit at or below 0.5), so a person with no evidence either way sees the library exactly as before.
#
# consistency: Cialdini, Trost & Newsom 1995 (JPSP 69, 318-328) found appeals to one's own earlier statements move people high in
# preference for consistency and do little for people low in it. Moves that work only by pointing at what THEY said earlier are not
# offered to someone who has just shown they readily revise.
CONSISTENCY_GATED = ("commit.restate_their_yes", "commit.their_values_consistency", "commit.reaffirm_progress", "commit.label_them",
                     "commit.public_stance_in_chat", "ask.fill_the_gap", "anchor.their_earlier_view")
# cognition: Cacioppo & Petty 1982 (JPSP 42, 116-131); Petty & Cacioppo 1986 (ELM): people low in need for cognition do not do the work
# of a multi-step argument and lean on simple cues. Moves whose whole mechanism is a multi-step argument or evidence-weighing are not
# offered to them (forbid below 0.4, so the neutral 0.5 is untouched).
COGNITION_FORBIDDEN_BELOW = ("auth.two_sides_then_source", "auth.consensus_of_reviews", "ask.so_what_follows", "commit.consider_the_opposite",
                             "commit.implementation_free", "ask.explain_how", "persist.summarise_and_ask")
_by_id = {m["id"]: m for m in MOVES}
for _mid in CONSISTENCY_GATED:
    _by_id[_mid]["requires"].append("consistency>=0.4")
for _mid in COGNITION_FORBIDDEN_BELOW:
    _by_id[_mid]["forbids"].append("cognition<0.4")

# New moves that only exist for one end of a trait. At neutral they are absent, by design (they need evidence).
M("commit.hold_to_their_standard", C, "Take a standard they stated themselves and apply the same test to the claim, once and without pressure.",
  ["you said evidence from people who've done it matters most to you. here's what those people say. does it pass your own test?"], "mixed",
  "Cialdini, Trost & Newsom 1995, JPSP 69 (preference for consistency); Festinger 1957", 0.4,
  OBJ + ("consistency>=0.65", "cares>=1"), ("suspicion>=0.5",))
M("ask.argue_it_through", Q, "Set out the argument as two or three short steps and ask which step, if any, they would reject.",
  ["here's the chain: a, so b, so c. which link doesn't hold for you?"], "mixed",
  "Petty & Cacioppo 1986, ELM; Haugtvedt, Petty & Cacioppo 1992, J Consumer Psychology 1 (NFC, attitude persistence)",
  0.2, OBJ + ("cognition>=0.65",))
M("frame.bottom_line_first", G, "Give the bottom line in one plain sentence and one rule of thumb, then stop. No chain of reasons.",
  ["short version: it's cheaper over a few years. rule of thumb: if you keep it past four, it wins."], "mixed",
  "Petty & Cacioppo 1986, ELM (peripheral route); Cacioppo et al. 1996, Psych Bulletin 119", 0.15,
  OBJ + ("cognition<0.4",))

# ------------------------------------------------------------------------------------------- DISARMING_HUMOR / VALIDATION / HEDGING
# Three styles added with Analyse's labels of the same names (owner, 2026-11-27: usable in Rien too, not Analyse-only). Each move is the
# HONEST form of the technique: the joke is about the situation or ourselves and never makes the ask sound smaller than it is
# (that is MINIMIZATION, which Rien does not do); the validation is only of what is really agreeable and always adds something;
# the hedge is on the ASK (their call), never on a claim, so psychology.json's "say it plainly" still holds. None is gated: they
# change tone and structure, not anything checkable (safety/tactics.py has the per-tactic reasoning).
H = "DISARMING_HUMOR"
M("humor.joke_about_the_situation", H, "Make one light, kind joke about the situation, not about them, then make your point plainly in the same message. The joke must not shrink the stakes.",
  ["this is a lot of effort for a chat about breakfast. anyway, the actual point: the research on skipping it is thinner than people think."], "mixed",
  "Eisend 2009, J. Academy of Marketing Science 37 (humour raises attention and liking; the effect on persuasion itself is smaller)", 0.1,
  ("warmth>=0.3",), ("suspicion>=0.6",))
M("humor.laugh_at_yourself", H, "Make a small joke at your own expense about how hard you are pushing, then carry on with the point.",
  ["yes, i am clearly the one who can't let this go. but hear me out on one thing."], "mixed",
  "Fraley & Aron 2004, Personal Relationships 11 (a shared joke raises closeness); Eisend 2009", 0.1,
  OBJ + ("warmth>=0.3",), ("suspicion>=0.5", "goading"))
M("humor.lighten_after_pushback", H, "After pushback, ease the mood with one light line before restating the point a different way. Do not joke about their objection.",
  ["ok, fair, that landed like a lecture. let me try it in half the words."], "weak",
  "Eisend 2009, J. Academy of Marketing Science 37; Fraley & Aron 2004, Personal Relationships 11", 0.15,
  OBJ + ("pushed_back>=1", "warmth>=0.3"), ("suspicion>=0.5", "goading"))

V = "INSTRUMENTAL_VALIDATION"
M("validate.agree_then_add", V, "Agree, specifically and truthfully, with the part of their point that is right, then add one thing they did not mention.",
  ["you're right that the price matters. one thing that sits next to it: how long it lasts."], "mixed",
  "O'Keefe 1999, Communication Yearbook 22 (refutational two-sided messages persuade more than one-sided ones)", 0.2,
  OBJ + ("points>=1",), ("suspicion>=0.6",))
M("validate.feeling_then_point", V, "Say plainly that the feeling they voiced is reasonable, then give one fact or picture toward the goal. Never validate a feeling they did not express.",
  ["that would annoy me too. here's the part that might make it less annoying."], "mixed",
  "Miller & Rollnick 2013, MI (reflection and affirmation); O'Keefe 1999, Communication Yearbook 22", 0.25,
  OBJ + ("cues>=1", "warmth<0.7"), ("suspicion>=0.5",))
M("validate.concede_the_fair_part", V, "Concede the part of their objection that is fair, in one clause, then answer the rest of it.",
  ["fair, it isn't free. but the cost is smaller than the number you have in your head."], "mixed",
  "O'Keefe 1999, Communication Yearbook 22; Fisher & Ury 1981, Getting to Yes", 0.2,
  OBJ + ("objections_open>=1",), ("suspicion>=0.6",))

G2 = "HEDGING"
M("hedge.their_call_then_ask", G2, "Make the ask, then say plainly it is their call and they can say no. Hedge the ask, never the claim.",
  ["would you be open to trying it that way? it's entirely your call."], "strong",
  "Carpenter 2013, Social Influence 8 ('but you are free' meta-analysis)", 0.05,
  OBJ + ("turn>=3",), ("goading",))
M("hedge.low_stakes_invitation", G2, "Invite them to look at the idea for a moment, with an explicit out. It invites a look, not a decision. Avoid 'no pressure': the output rules read it as backing off.",
  ["could we look at it from the other side for a minute? your call, and you can tell me where it breaks."], "mixed",
  "Carpenter 2013, Social Influence 8; Brehm 1966, reactance theory", 0.1,
  OBJ, ("goading", "suspicion>=0.7"))
M("hedge.say_how_sure_you_are", G2, "Say honestly how sure you are of the point, only where you are genuinely less than certain, so the rest reads as plain.",
  ["i'm fairly sure of the first part, less sure of the second. here's why."], "mixed",
  "Karmarkar & Tormala 2010, J Consumer Research 36 (expressed uncertainty can raise persuasion for expert sources)", 0.1,
  OBJ + ("cognition>=0.4",), ("goading",))

if __name__ == "__main__":
    ids = [m["id"] for m in MOVES]
    assert len(ids) == len(set(ids)), "duplicate ids"
    OUT.write_text(json.dumps({"version": 1, "note": "Persuasion move library for engine v2. Built by scripts/build_moves.py; edit there.",
                               "moves": MOVES}, indent=1, ensure_ascii=False) + "\n")
    fams: dict[str, int] = {}
    for m in MOVES:
        fams[m["family"]] = fams.get(m["family"], 0) + 1
    print(f"wrote {len(MOVES)} moves: " + ", ".join(f"{k} {v}" for k, v in sorted(fams.items())))
