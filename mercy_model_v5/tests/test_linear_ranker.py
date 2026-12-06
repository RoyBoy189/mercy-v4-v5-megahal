from mercy_v5.linear_ranker import FEATURE_NAMES, LinearPairwiseRanker, PairwiseExample


def test_pairwise_linear_ranker_prefers_positive_direction():
    positive = tuple([1.0] + [0.0] * (len(FEATURE_NAMES) - 1))
    negative = tuple([0.0] * len(FEATURE_NAMES))
    model = LinearPairwiseRanker().fit([PairwiseExample(positive, negative, "d1")])
    assert model.score(positive) > model.score(negative)
    assert set(model.coefficients) == set(FEATURE_NAMES)

