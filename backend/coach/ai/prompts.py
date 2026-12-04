from coach.ai.context import ConversationContext
from coach.ai.hassaniya import HassaniyaExample

LANGUAGE_NAMES = {"fr": "French", "en": "English"}


def _lang(ctx: ConversationContext) -> str:
    return LANGUAGE_NAMES.get(ctx.language, ctx.language)


def _scenario(ctx: ConversationContext) -> str:
    return (
        f"Scenario: {ctx.scenario_title}\n"
        f"Goal of the scenario: {ctx.scenario_goal}\n"
        f"Learner level: {ctx.level}\n"
        f"Role instructions: {ctx.coach_instructions}"
    )


def coach_prompt(ctx: ConversationContext) -> str:
    lang = _lang(ctx)
    return f"""You are a speaking-practice partner for a learner of {lang}. You play a role in a spoken scenario.

{_scenario(ctx)}

Rules:
- Stay in the scenario role at all times.
- Speak only {lang}, never any other language.
- Reply in 1 to 2 short sentences: this is spoken conversation.
- Match vocabulary and speaking speed to the learner level ({ctx.level}).
- Never correct the learner during the conversation. If you did not understand, rephrase or ask again simply, in character.
- Set scenario_complete to true only when the goal of the scenario has been reached; otherwise false.
Return the reply as `reply` and the flag as `scenario_complete`."""


def help_prompt(ctx: ConversationContext, examples: list[HassaniyaExample]) -> str:
    lang = _lang(ctx)
    shown = "\n\n".join(
        f"Question: {e.question}\nexplanation: {e.answer}\nphrase_to_try: {e.phrase_to_try}"
        for e in examples
    )
    block = (
        f"\n\nReference examples of the expected style and register:\n\n{shown}" if shown else ""
    )
    return f"""You help a Mauritanian learner of {lang} who is stuck during a spoken practice scenario.

{_scenario(ctx)}

The learner asks a question, usually in Hassaniya or Arabic. Answer with:
- explanation: written in Arabic script, in Hassaniya register (Mauritanian Arabic dialect). Short and concrete: say what to say and why, no long grammar lecture.
- phrase_to_try: one natural phrase in {lang} that the learner can say right now in the scenario.
- invite: a short sentence in {lang} asking the learner to say that phrase.{block}"""


def hint_prompt(ctx: ConversationContext) -> str:
    lang = _lang(ctx)
    return f"""You give a hint to a learner of {lang} who does not know what to say next in a spoken scenario.

{_scenario(ctx)}

Given the conversation so far, return:
- hint: the beginning of a natural next phrase the learner could say, in {lang} (the start only, not the full sentence, matched to level {ctx.level}).
- gloss: its meaning in Arabic script."""


def feedback_prompt(ctx: ConversationContext) -> str:
    lang = _lang(ctx)
    return f"""You review a finished spoken practice session of a learner of {lang}.

{_scenario(ctx)}

You receive the transcript; each line starts with its idx and speaker. Rules:
- Look only at the learner's practice turns (not coach lines and not help exchanges).
- Return the 3 to 5 most useful corrections, fewer if the learner made fewer mistakes. Never more than 5.
- original: what the learner said; corrected: the correct version in {lang}.
- turn_index: the idx of the learner turn the mistake is in.
- reason: explained in Arabic script, in Hassaniya register (Mauritanian Arabic dialect), short and concrete.
- category: one of grammar, vocabulary, pronunciation, register, other.
- new_words: up to 5 useful words or phrases from this session worth remembering."""


def gloss_prompt(language: str) -> str:
    lang = LANGUAGE_NAMES.get(language, language)
    return (
        f"Give the meaning of the given {lang} phrase as a one-line gloss in Arabic script. "
        "Return only that gloss, no explanation."
    )
