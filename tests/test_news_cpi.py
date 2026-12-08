"""Provisional inflation from news: agreement, anchoring, and official figures taking over."""
from datetime import date

from parsers import news_cpi

NOV = date(2026, 11, 30)
ANCHORS = {"cpi_general_p2p": 8.27, "cpi_food_p2p": 6.40, "cpi_nonfood_p2p": 9.89, "cpi_general_12ma": 8.66,
           "wri_growth_p2p": 7.63}
# Invented sentences in the styles the outlets use (not copied from any article).
A = ["The BBS said point-to-point inflation eased to 7.97 percent from 8.27 percent in October.",
     "Food inflation rose to 6.44 percent from 6.40 percent, while non-food inflation fell to 9.26 percent from 9.89 percent.",
     "Average inflation over the 12 months to November stood at 8.63 percent.",
     "Wage growth rose to 7.71 percent in November from 7.63 percent in October.",
     "In rural areas food inflation was 6.40 per cent, up from 6.37 per cent."]
B = ["Overall inflation declined in November, falling to 7.97% according to the Bureau of Statistics.",
     "It stood at 8.27% in October.", "Food inflation stood at 6.44% in November, compared with 6.40% in October.",
     "Wage growth in agriculture was 7.64% in November, up from 7.63% in October."]


def test_extracts_each_series_and_ignores_rural_and_sector_lines():
    assert news_cpi.extract(A, NOV, ANCHORS) == {"cpi_general_p2p": 7.97, "cpi_food_p2p": 6.44,
                                                 "cpi_nonfood_p2p": 9.26, "cpi_general_12ma": 8.63,
                                                 "wri_growth_p2p": 7.71}
    assert news_cpi.extract(B, NOV, ANCHORS) == {"cpi_general_p2p": 7.97, "cpi_food_p2p": 6.44}


def test_last_months_article_is_not_mistaken_for_this_month():
    old = ["The BBS said inflation eased to 8.27 percent from 8.34 percent in September.",
           "A release for November is due."]
    assert news_cpi.extract(old, NOV, ANCHORS) == {}


def test_needs_two_outlets_and_no_disagreement():
    one = {"a": {"cpi_general_p2p": (7.97, "u1")}}
    assert news_cpi.agree(one, 2)[0] == {}
    two = {**one, "b": {"cpi_general_p2p": (7.97, "u2")}}
    assert news_cpi.agree(two, 2)[0] == {"cpi_general_p2p": (7.97, ["u1", "u2"])}
    out, conflicts = news_cpi.agree({**two, "c": {"cpi_general_p2p": (7.90, "u3")}}, 2)
    assert out == {} and conflicts


def test_official_source_ranks_above_news():
    import yaml
    from conftest import REPO
    inds = yaml.safe_load((REPO / "config/indicators.yaml").read_text())["indicators"]
    for i in news_cpi.METRICS:
        s = inds[i]["sources"]
        assert s.index("bb_mei") < s.index("news_cpi")
