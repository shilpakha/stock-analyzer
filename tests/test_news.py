import datetime as dt
import types

import pandas as pd
import pytest

import ai
import companies
import news
import store

NOW = dt.datetime.now(dt.timezone.utc)
INDEX = pd.DataFrame(
    [("ITC Ltd.", "ITC.NS"), ("Vedanta Ltd.", "VEDL.NS"), ("Vedanta Aluminium Metal Ltd.", "VAML.NS"),
     ("Bosch Ltd.", "BOSCHLTD.NS"), ("State Bank of India", "SBIN.NS"), ("BSE Ltd.", "BSE.NS"),
     ("Mahindra & Mahindra Ltd.", "M&M.NS"), ("Yes Bank Ltd.", "YESBANK.NS"),
     ("Bank of India", "BANKINDIA.NS"), ("Cyient Ltd.", "CYIENT.NS")], columns=["Company", "Symbol"])


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "FOLDER", tmp_path)


def article(title, outlet="Mint", hours=1, url=None):
    return {"url": url or f"https://example.com/{outlet}/{title}", "outlet": outlet, "subject": "markets",
            "title": title, "summary": "", "published": NOW - dt.timedelta(hours=hours)}


def collect(*articles):
    return news.collect(INDEX, [(list(articles), None)])


@pytest.mark.parametrize("headline, symbols", [
    ("Vedanta Aluminium CFO resigns", ["VAML.NS"]),
    ("Vedanta and Bosch rise", ["VEDL.NS", "BOSCHLTD.NS"]),
    ("ITC Hotels opens in Goa", []),
    ("SBI Research sees growth at 7%", []),
    ("SBI’s new chairman", ["SBIN.NS"]),
    ("Sensex on the BSE falls", []),
    ("M&M launches SUV", ["M&M.NS"]),
    ("Yes Bank board to meet", ["YESBANK.NS"]),
    ("Reserve Bank of India fines a lender", []),
    ("Bank of India raises funds", ["BANKINDIA.NS"]),
    ("Cyient DLM shares crash", []),
    ("She said yes bank on it", []),
])
def test_finds_only_the_right_company(headline, symbols):
    assert companies.finder(INDEX)(headline) == symbols


def test_reports_of_one_event_become_one_story():
    collect(article("Solar Industries bags ₹3,400 crore export orders for defence products", "CNBC-TV18", 2),
            article("Solar Industries bags ₹3,400-crore defence export orders", "BusinessLine", 1),
            article("Monsoon rains arrive early in Kerala this season", "Mint", 1))
    found = news.stories()
    assert sorted(len(s["articles"]) for s in found) == [1, 2]
    assert found[0]["outlets"] == ["CNBC-TV18", "BusinessLine"]


def test_different_numbers_or_companies_stay_apart():
    collect(article("Rupee falls 9 paise to 93.10 against US dollar in early trade"),
            article("Rupee falls 5 paise to 93.63 against US dollar in early trade"),
            article("Bosch reports cybersecurity incident, operations unaffected"),
            article("Yes Bank reports cybersecurity incident, operations unaffected"))
    assert len(news.stories()) == 4


def test_a_later_report_joins_its_story_once():
    first = article("Yes Bank board to consider fundraise on December 30", "Mint", 5)
    second = article("Yes Bank board to consider fundraise at December 30 meet", "BusinessLine", 1)
    collect(first)
    collect(first, second)
    [story] = news.stories()
    assert len(story["articles"]) == 2


@pytest.mark.parametrize("title, tone", [
    ("Yes Bank opens new office", "neutral"),  # "Bank" is not "ban"
    ("Bosch shares surge to record high", "good"),
    ("Bosch shares slump after fraud probe", "bad"),
    ("Retail inflation rises in November", "bad"),
    ("Crude oil prices fall", "good"),
])
def test_guess(title, tone):
    assert news.guess(title, [])[0] == tone


def test_parse_skips_unsafe_links_and_reads_rbi_time():
    def item(title, link, date="Tue, 29 Dec 2026 17:10:00"):
        return f"<item><title>{title}</title><link>{link}</link><pubDate>{date}</pubDate></item>"
    feed = "<rss>" + item("Policy &amp;amp; rates", "https://a.in/1") + item(
        "Bad", "javascript:alert(1)") + item("No date", "https://a.in/2", "") + "</rss>"
    now = dt.datetime(2026, 12, 29, 13, tzinfo=dt.timezone.utc)
    [found] = news.parse(feed.encode(), "RBI", "economy", now)
    assert found["title"] == "Policy & rates"
    assert found["published"] == dt.datetime(2026, 12, 29, 11, 40, tzinfo=dt.timezone.utc)


def test_a_failed_feed_is_reported_and_does_not_count_as_an_update():
    assert news.collect(INDEX, [([], "Mint (markets)")]) == ["Mint (markets)"]
    assert news.status()["updated"] is None
    assert not news.is_due()  # it waits before trying again


def fake_client(stories):
    answer = types.SimpleNamespace(stop_reason="end_turn", parsed_output=ai.NewsAnswer(stories=stories))
    messages = types.SimpleNamespace(parse=lambda **request: answer)
    return types.SimpleNamespace(beta=types.SimpleNamespace(messages=messages))


def test_analysis_drops_invented_numbers_and_companies():
    collect(article("Bosch wins order worth ₹1,200 crore"))
    [story] = news.stories()
    reply = ai.NewsStory(id=story["id"], headline="Bosch wins a ₹1,200 crore order", tone="good", impact=140,
                         points=["The order is worth ₹1,200 crore.", "Profit may rise 30%."],
                         subject="companies", symbols=["BOSCHLTD.NS", "ITC.NS"])
    stray = reply.model_copy(update={"id": 999})
    results = ai.analyse_news([story], fake_client([reply, stray]))
    assert len(results) == 1
    news.save_analysis(results)
    [saved] = news.stories()
    assert saved["analysed"] and saved["headline"] == "Bosch wins a ₹1,200 crore order"
    assert saved["points"] == ["The order is worth ₹1,200 crore."]
    assert saved["symbols"] == ["BOSCHLTD.NS"] and saved["impact"] == 100
    collect(article("Bosch wins order worth ₹1,200 crore from railways", "BusinessLine", 0))
    assert len(news.stories()) == 1  # still recognised after its headline was rewritten
