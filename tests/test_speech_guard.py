"""The completion-claim filter and the task-intent gate."""

import pytest

from redwater.personas import SECRETARY
from redwater.speech_guard import (
    asks_for_task,
    claims_completion,
    drop_completion_claims,
    drop_offers,
    is_note_request,
)


@pytest.mark.parametrize(
    "sentence",
    [
        "I have noted that down and set up a task to book the room.",
        "I've added that task.",
        "I’ve just scheduled a review.",
        "I added it to the list.",
        "I'm creating the task now.",
        "I have gone ahead and booked the room.",
        "I've made a note of it.",
        "I have successfully created the task.",
        "I've also gone and added it.",
        "I've put that on the board.",
        "I have that noted.",
        "Done, task created.",
        "Done.",
        "Sure, all set!",
        "Added that for you.",
        "Noted.",
        "The task has been added to the board.",
        "A reminder is now set.",
        "It's been scheduled.",
        "Consider it done.",
        "Okay, that's done.",
        # promises
        "I'll create the task.",
        "I’ll add that now.",
        "I will add that now.",
        "I'll definitely book the room.",
        "I am going to schedule it.",
        "I'll be sending that.",
        "I'll remind you.",
        "I'll do that.",
        "I will take care of it.",
        "We'll add it to the board.",
        "We will create a task.",
        "It will be added.",
        "The task will be created.",
        # "we've"
        "We've added it.",
        "We’ve booked the room.",
        "We have set a reminder.",
        "We've got that noted.",
        "I've done that.",
        # speech verbs that act on something, not just introduce an answer
        "I'll note that.",
        "I'll note that down.",
        "I'll note that one.",
        "I'll note that action item.",
        "I'll note that in the minutes.",
        "I'll note that one down for Bob, who is away.",
        "I'll note the action: Bob books the room.",
        "I'll remind you tomorrow.",
        "I'll remind everyone to book the room.",
        "I'll mark it as done.",
        "I'll mark the task as high risk because it is late.",
        "I'll mark this as a blocker on the board.",
        "I'll follow up with the vendor: they owe us a date.",
        "I'll update the plan: ship Monday.",
        "I'll note that Bob owns it and send the invite.",
        "I'll mark this as high risk because it is late and add a task.",
        "I'll note one risk: I've added a task.",
        "I'll note one risk: no buffer, so I'll book another day.",
        # recall does not excuse a claim in the same sentence
        "I noted earlier that Bob owns it and I've added a task.",
        "I've added it before the deadline.",
    ],
)
def test_completion_claims_are_detected(sentence):
    assert claims_completion(sentence)


@pytest.mark.parametrize(
    "sentence",
    [
        "I recommend shipping on Monday.",
        "I can create a task for that.",
        "I am not sure.",
        "As I noted, Friday is risky.",
        "I put the risk at medium.",
        "I made the case for Monday earlier.",
        "I have two options for you.",
        "Bob booked the room yesterday.",
        "Alice said the release is scheduled for Friday.",
        "Ship once testing is done.",
        "Once that's done, we can ship.",
        "The main task is to fix the login bug.",
        "Scheduled releases carry less risk.",
        "Done well, this saves a week.",
        "I noted earlier that Bob owns it.",
        "I noted that earlier.",
        "Earlier, I noted that Bob owns it.",
        "I've recorded before that Friday is tight.",
        "We noted last week that testing is slow.",
        "I will explain the trade-offs.",
        "I won't create anything without approval.",
        "I would add a buffer.",
        "We'll need more testers.",
        "We will add risk if we rush.",
        "We have recorded two incidents.",
        "Once we've booked the room, send the invite.",
        "Bob will book the room.",
        # speech verbs that only introduce content (review P11 #1)
        "I'll note one risk: there is no test buffer.",
        "I'll remind everyone that Friday is tight.",
        "I'll mark this as high risk because testing is not done.",
        "I'll follow up on that question: the answer is no.",
        "I will note that testing isn't done.",
        "I'll also note that we have no buffer.",
        "I'll remind you that Bob owns the budget.",
        "I'll update you: the build is failing.",
        "I'm going to mark Friday as risky because nobody can test.",
        "We'll remind everyone that Friday is tight.",
    ],
)
def test_ordinary_answers_are_kept(sentence):
    assert not claims_completion(sentence)


def test_only_claiming_sentences_are_dropped():
    text = "We meet Monday. I've added a task.\nBring the notes!"

    assert drop_completion_claims(text) == "We meet Monday. Bring the notes!"


@pytest.mark.parametrize(
    "request_text",
    [
        "create a task to book the room",
        "add an action item for Bob",
        "follow up with the vendor",
        "schedule a follow-up",
        "remind me to book the room",
        "set a reminder",
        "put it on my to-do list",
        "add a to do for Friday",
        "track the vendor issue",
        "can you start tracking that",
        "keep track of the budget question",
        "track this as an action",
    ],
)
def test_task_requests_are_recognised(request_text):
    assert asks_for_task(request_text)


@pytest.mark.parametrize(
    "request_text",
    [
        "should we ship on Friday?",
        "what do we need to do?",
        "summarise the meeting",
        "are we on track?",
        "is the release back on track",
        "what is their track record?",
        "can we fast-track this?",
    ],
)
def test_other_requests_are_not_task_requests(request_text):
    assert not asks_for_task(request_text)


@pytest.mark.parametrize("word", ["task", "action item", "to-do", "follow-up", "reminder", "track"])
def test_gate_accepts_every_request_word_in_the_prompt(word):
    assert word in SECRETARY.system_prompt
    assert asks_for_task(f"please {word} the booking")


@pytest.mark.parametrize(
    "sentence",
    [
        "I can add that.",
        "Sure, I can create a task for that.",
        "I could add a task to book the room.",
        "I can create a task: Book the room.",
        "I can add that to the list.",
        "Shall I add it?",
        "Would you like me to set up a reminder?",
    ],
)
def test_repeated_offers_are_dropped(sentence):
    assert drop_offers(f"Friday is tight. {sentence}") == "Friday is tight."


@pytest.mark.parametrize(
    "sentence",
    [
        "I can add that, but Friday is risky.",
        "I can add that to the list but Friday is risky.",
        "I can note that Friday is risky.",
        "I can compare the two vendors.",
        "You could add a task.",
    ],
)
def test_other_sentences_are_not_treated_as_offers(sentence):
    assert drop_offers(sentence) == sentence


@pytest.mark.parametrize(
    "request_text",
    [
        "note that Bob owns the budget",
        "please note we meet Monday",
        "can you make a note that Friday is tight",
        "as secretary, take a note: ship Monday",
        "jot down that Bob owns the budget",
        "please remember that we meet Monday",
    ],
)
def test_note_requests_are_recognised(request_text):
    assert is_note_request(request_text)


@pytest.mark.parametrize(
    "request_text",
    [
        "add a task to book the room",
        "what did the release notes say?",
        "book the room",
        "do you remember that vendor?",
    ],
)
def test_other_requests_are_not_note_requests(request_text):
    assert not is_note_request(request_text)


@pytest.mark.parametrize(
    "text",
    [
        "Friday is tight. Shall I go ahead?",
        "Friday is tight. Should I proceed?",
        "Friday is tight. Shall I go ahead and add it?",
        "Friday is tight. Do you want me to go ahead with that?",
        "Friday is tight, so shall I go ahead?",
        "Friday is tight. I can add that, shall I go ahead?",
        "Friday is tight. If you agree, shall I go ahead?",
        "Shall I go ahead? Friday is tight.",
    ],
)
def test_model_approval_question_is_removed(text):
    assert drop_offers(text).rstrip(".") == "Friday is tight"
