"""One-step value of sample information for a small fixed reply menu."""


def expected(values, beliefs):
    return sum(value * probability for value, probability in zip(values, beliefs, strict=True))


def decide(beliefs, payoffs, questions, cost, *, confidence_threshold=None):
    """A question reveals the true issue with its estimated chance of success."""
    answer_values = {reply: expected(scores, beliefs) for reply, scores in payoffs.items()}
    answer = max(answer_values, key=answer_values.__getitem__)
    known_issue = [max(payoffs, key=lambda reply: payoffs[reply][index]) for index in range(len(beliefs))]
    after_answer = expected([payoffs[reply][index] for index, reply in enumerate(known_issue)], beliefs)
    value_of_perfect_information = max(0.0, after_answer - answer_values[answer])
    nets = {reply: chance * value_of_perfect_information - cost for reply, chance in questions.items()}
    clarifier = max(nets, key=nets.__getitem__) if nets else None
    if confidence_threshold is None:
        worthwhile = clarifier is not None and nets[clarifier] > 1e-12
    else:
        worthwhile = clarifier is not None and max(beliefs) < confidence_threshold
    return {"selected": clarifier if worthwhile else answer, "direct": answer, "followups": known_issue,
            "direct_values": answer_values, "perfect_information_value": value_of_perfect_information,
            "net_question_values": nets}
