from coach.ai.context import ConversationContext, TurnView
from coach.ai.hassaniya import HassaniyaExample
from coach.ai.llm import history_messages
from coach.ai.prompts import coach_prompt, feedback_prompt, help_prompt, hint_prompt


def make_ctx(turns=None) -> ConversationContext:
    return ConversationContext(
        language="fr",
        level="A2",
        scenario_title="A la banque",
        scenario_goal="Ouvrir un compte",
        coach_instructions="Tu es un conseiller bancaire.",
        turns=turns or [],
    )


def test_coach_prompt_contains_scenario_level_and_no_correction_rule():
    p = coach_prompt(make_ctx())
    assert "A la banque" in p and "Ouvrir un compte" in p
    assert "Tu es un conseiller bancaire." in p
    assert "A2" in p
    assert "never correct" in p.lower()
    assert "scenario_complete" in p


def test_help_prompt_includes_examples():
    examples = [
        HassaniyaExample("Comment dire bonjour ?", "ans1", "Bonjour", True),
        HassaniyaExample("Comment payer ?", "ans2", "Je voudrais payer", False),
    ]
    p = help_prompt(make_ctx(), examples)
    assert "Comment dire bonjour ?" in p and "Comment payer ?" in p
    assert "Hassaniya" in p


def test_other_prompts_state_their_rules():
    assert "Arabic script" in hint_prompt(make_ctx())
    f = feedback_prompt(make_ctx())
    assert "Hassaniya" in f and "idx" in f


def test_history_maps_turns_to_alternating_roles():
    turns = [
        TurnView(0, "coach", "coach", "Bonjour !"),
        TurnView(1, "learner", "practice", "Bonjour"),
        TurnView(2, "coach", "coach", "Que voulez-vous ?"),
        TurnView(3, "learner", "help", "Comment dire merci ?"),
        TurnView(4, "coach", "help", "Dites : merci"),
        TurnView(5, "learner", "practice", "Merci"),
    ]
    msgs = history_messages(make_ctx(turns))
    # the opening coach line is preceded by a synthetic user message
    assert [m["role"] for m in msgs] == ["user", "assistant"] * 3 + ["user"]
    assert msgs[1]["content"] == "Bonjour !"
    assert msgs[2]["content"] == "Bonjour"
    assert msgs[4]["content"] == "[Question d'aide en hassaniya/arabe] Comment dire merci ?"
    assert msgs[5]["content"] == "Dites : merci"
    assert msgs[6]["content"] == "Merci"
