"""Rendering rules that are easy to regress and invisible until a reader sees
them: the no-dash house style, source-name cleaning, and the "next update" line
(which must stay truthful across a daylight-saving switch).
"""
from __future__ import annotations

import pytest

import email_render
import render
from render import _clean_source, _hyphenate, _next_update
from conftest import article

SYD = "Australia/Sydney"


# --------------------------------------------------------------------------- #
# House style                                                                 #
# --------------------------------------------------------------------------- #
def test_em_and_en_dashes_are_collapsed_to_hyphens():
    assert _hyphenate("a — b") == "a - b"
    assert _hyphenate("a – b") == "a - b"
    assert _hyphenate("already - fine") == "already - fine"
    assert _hyphenate("") == ""
    assert _hyphenate(None) == ""


def test_no_stray_dashes_survive_into_the_page_or_email():
    """Feed text arrives with real em/en dashes; none may reach the reader."""
    for raw in ("Talks collapse — again", "Rates rise – sharply"):
        assert "—" not in _hyphenate(raw)
        assert "–" not in _hyphenate(raw)


# --------------------------------------------------------------------------- #
# Source names                                                                #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("raw,clean", [
    ("The Guardian - World", "The Guardian"),
    ("The Nation (US, left)", "The Nation"),
    ("BBC News - World", "BBC News"),
    ("Reuters", "Reuters"),
])
def test_section_and_tag_suffixes_are_stripped(raw, clean):
    assert _clean_source(raw) == clean


def test_internal_hyphen_in_a_name_survives():
    """Regression: a greedy rule turned 'Agence France-Presse' into
    'Agence France'."""
    assert _clean_source("Agence France-Presse") == "Agence France-Presse"


# --------------------------------------------------------------------------- #
# Next-update line                                                            #
# --------------------------------------------------------------------------- #
def test_next_update_is_the_next_local_occurrence():
    out = _next_update("2026-08-05T06:00:00+10:00", SYD, 5)
    assert out.startswith("Thu 06 Aug, 05:00")


def test_next_update_same_day_when_still_ahead():
    out = _next_update("2026-08-05T01:00:00+10:00", SYD, 5)
    assert out.startswith("Wed 05 Aug, 05:00")


def test_next_update_holds_the_wall_clock_across_a_dst_switch():
    """Built from the calendar date, not by adding 24h - otherwise the hour
    slides to 04:00 or 06:00 on the changeover day."""
    out = _next_update("2026-10-03T06:00:00+10:00", SYD, 5)
    assert "05:00" in out and "AEDT" in out, out


def test_next_update_reports_the_local_zone_abbreviation():
    assert "AEST" in _next_update("2026-08-05T06:00:00+10:00", SYD, 5)


# --------------------------------------------------------------------------- #
# Signup form                                                                 #
# --------------------------------------------------------------------------- #
def test_no_signup_form_when_no_endpoint_configured():
    """The site must be publishable before the Worker exists - an empty
    endpoint renders no form rather than one that posts nowhere."""
    from render import _signup_form
    assert _signup_form("") == ""


def test_signup_form_field_names_match_the_worker():
    """The Worker reads `email` and `email_address_check`. A rename on either
    side silently breaks signups - the form would post and the Worker would see
    an empty address."""
    from render import _signup_form
    html_out = _signup_form("https://example.workers.dev/")
    assert 'name="email"' in html_out
    assert 'name="email_address_check"' in html_out
    # Brevo-era fields that the Worker does not read.
    assert 'name="EMAIL"' not in html_out
    assert 'name="html_type"' not in html_out


def test_signup_form_posts_to_the_configured_endpoint():
    from render import _signup_form
    assert 'action="https://sub.example.com/"' in _signup_form("https://sub.example.com/")


def test_signup_honeypot_is_hidden_from_humans():
    from render import _signup_form
    out = _signup_form("https://example.workers.dev/")
    assert 'aria-hidden="true"' in out and "left:-5000px" in out


# --------------------------------------------------------------------------- #
# Email body                                                                  #
# --------------------------------------------------------------------------- #
@pytest.fixture
def ranked():
    hero = article("Leaders sign the Geneva accord", source="Reuters",
                   url="https://example.com/accord", snippet="A deal was struck.")
    return {
        "run_time": "2026-08-05T06:00:00+10:00",
        "timezone": SYD,
        "window_hours": 24,
        "update_hour_local": 5,
        "signup_form_url": "",
        "winner": {"hero": hero, "members": [hero], "outlet_count": 9,
                   "countries": ["US", "GB", "FR"], "leans": ["left", "centre"],
                   "components": {"coverage": 1.0, "diversity": 0.5,
                                  "recency": 0.9, "novelty": 1.0},
                   "novelty_match": {"date": None, "cosine": 0.0}, "score": 0.4},
        "runners_up": [],
        "feeds_report": {"run_time": "2026-08-05T06:00:00+10:00"},
    }


def test_email_uses_table_layout_with_bgcolor(ranked):
    """Outlook needs the bgcolor ATTRIBUTE, not just CSS background."""
    _, html = email_render.build_email(ranked)
    assert "<table" in html and 'bgcolor="' in html
    assert "display:flex" not in html and "display:grid" not in html


def test_email_declares_a_dark_colour_scheme(ranked):
    _, html = email_render.build_email(ranked)
    assert 'name="color-scheme"' in html and "dark" in html


def test_email_has_no_svg_logo(ranked):
    """SVG does not render in Gmail or Outlook."""
    _, html = email_render.build_email(ranked)
    assert "<svg" not in html.lower()


def test_email_adds_no_unsubscribe_footer_by_default(ranked):
    """Brevo appended its own; duplicating it stranded a line above the badge.
    So the footer is opt-in, and the default stays bare."""
    _, html = email_render.build_email(ranked)
    assert "unsubscribe" not in html.lower()


def test_email_renders_an_unsubscribe_footer_when_given_one(ranked):
    """Resend appends nothing - without this the edition would go out with no
    unsubscribe link at all."""
    _, html = email_render.build_email(
        ranked, unsubscribe_url="{{{RESEND_UNSUBSCRIBE_URL}}}")
    assert "Unsubscribe" in html


def test_unsubscribe_placeholder_is_not_html_escaped(ranked):
    """It has to reach the provider verbatim to be substituted; escaping the
    braces would mail a literal, broken link."""
    _, html = email_render.build_email(
        ranked, unsubscribe_url="{{{RESEND_UNSUBSCRIBE_URL}}}")
    assert "{{{RESEND_UNSUBSCRIBE_URL}}}" in html
    assert "&#123;" not in html and "&lbrace;" not in html


def test_email_subject_carries_the_headline_and_no_dashes(ranked):
    ranked["winner"]["hero"]["title"] = "Talks collapse — again"
    subject, _ = email_render.build_email(ranked)
    assert "Talks collapse - again" in subject
    assert "—" not in subject


def test_email_escapes_feed_text(ranked):
    ranked["winner"]["hero"]["title"] = 'A <script>alert("x")</script> headline'
    _, html = email_render.build_email(ranked)
    assert "<script>" not in html


def test_every_scored_dimension_appears_in_why_this_story():
    """The list of dimensions used to be hand-kept here, and went stale the day
    stakes was added - the formula line named five and the bars rendered four.
    Assert the panel is driven by what the score actually produced."""
    import render
    from common import load_settings
    names = list(load_settings()["weights"])
    winner = {"components": {n: 0.5 for n in names}}
    for n in names:
        assert n in render._COMPONENT_DESC, \
            f"{n!r} is weighted in settings but has no description in the panel"


# --------------------------------------------------------------------------- #
# The quiet-day note (added 28/11/2026)                                        #
# --------------------------------------------------------------------------- #
def _ranked_with_score(score, threshold=0.099, silent=0, feeds=35):
    per_feed = ([{"name": f"f{i}", "kept": 0} for i in range(silent)]
                + [{"name": f"g{i}", "kept": 7} for i in range(feeds - silent)])
    return {"winner": {"score": score}, "quiet_day_score": threshold,
            "feeds_report": {"per_feed": per_feed}}


def test_quiet_note_appears_on_a_weak_day():
    # 28/11/2026 led with a Black Friday shopping cluster on 0.083, the
    # second-weakest winner in 129 days, 0.008 clear of the runner-up.
    out = render._quiet_note(_ranked_with_score(0.0828))
    assert "quiet news day" in out
    assert out.startswith('<p class="quiet">')


def test_quiet_note_is_absent_on_an_ordinary_day():
    # The median winner over the same 129 days scored 0.169.
    assert render._quiet_note(_ranked_with_score(0.169)) == ""


def test_quiet_note_is_absent_exactly_at_the_threshold():
    assert render._quiet_note(_ranked_with_score(0.099)) == ""


def test_quiet_note_is_silent_when_the_threshold_is_missing():
    # An older ranked.json has no quiet_day_score. It must render, not raise.
    assert render._quiet_note({"winner": {"score": 0.01}}) == ""
    assert render._quiet_note({}) == ""


def test_a_thin_field_from_dead_feeds_is_not_called_a_quiet_news_day():
    """The two causes of a low score are different claims.

    On 29/11/2026 three feeds returned nothing and the pool was 528 against a
    median of 1,026. Saying "a quiet news day" on a morning like that asserts
    something the site cannot know - it did not fetch the news to find out.
    """
    out = render._quiet_note(_ranked_with_score(0.08, silent=5))
    assert "quiet news day" not in out
    assert "did not answer" in out and "5 of 35" in out


def test_a_genuinely_quiet_day_still_reads_as_one():
    out = render._quiet_note(_ranked_with_score(0.08, silent=0))
    assert "quiet news day" in out


def test_one_or_two_dead_feeds_is_normal_and_does_not_change_the_wording():
    # Feeds drop out constantly; the claim only flips when enough go that the
    # field itself is explained by the outage.
    assert "quiet news day" in render._quiet_note(_ranked_with_score(0.08, silent=2))


def test_the_note_survives_a_ranked_file_with_no_feeds_report():
    out = render._quiet_note({"winner": {"score": 0.08}, "quiet_day_score": 0.099})
    assert "quiet news day" in out
