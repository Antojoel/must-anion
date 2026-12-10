"""The completion-claim filter and the task-intent gate."""

import pytest

from redwater.speech_guard import asks_for_task, claims_completion, drop_completion_claims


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
    ],
)
def test_task_requests_are_recognised(request_text):
    assert asks_for_task(request_text)


@pytest.mark.parametrize(
    "request_text",
    ["should we ship on Friday?", "what do we need to do?", "summarise the meeting"],
)
def test_other_requests_are_not_task_requests(request_text):
    assert not asks_for_task(request_text)
