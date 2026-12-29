import datetime as dt
import textwrap
from html import escape

import plotly.graph_objects as go
import streamlit as st

import ai
import analysis
import cached
import news
import scans
import store
import ui
from panels import open_company

TONES = {"good": ("▲", "Good news"), "bad": ("▼", "Bad news"), "mixed": ("◆", "Mixed"),
         "neutral": ("●", "Neutral")}
HOURS = 48
TOP = 5
AT_ONCE = 20  # stories sent to Claude for each press of the button
PAGE = 20


def clock(when):
    return f"{when:%I:%M %p}".lstrip("0").lower()


def when_text(when, now):
    days = (now.date() - when.date()).days
    day = {0: "Today", 1: "Yesterday"}.get(days, f"{when.day} {when:%b}")
    return f"{day} {clock(when)}"


def level(impact):
    return "High" if impact >= 70 else "Medium" if impact >= 40 else "Low"


def tone_tag(story):
    mark, label = TONES[story["tone"]]
    return f'<span class="bb-tone {story["tone"]}"><i aria-hidden="true">{mark}</i> {label}</span>'


def outlet_links(story):
    """One link for each outlet, to the first report it published."""
    first = {}
    for a in story["articles"]:
        first.setdefault(a["outlet"], a["url"])
    return ", ".join(f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{escape(outlet)}</a>'
                     for outlet, url in first.items())


def story_html(story, now, names, lead=False):
    points = "".join(f"<li>{escape(p)}</li>" for p in story["points"])
    about = " · ".join(escape(names[s]) for s in story["symbols"] if s in names)
    return (f'<article class="bb-story{" lead" if lead else ""}">'
            f'<div class="bb-meta">{tone_tag(story)}<span>{level(story["impact"])} impact</span>'
            f'<span>{when_text(story["first_seen"], now)}</span></div>'
            f'<h3>{escape(story["headline"])}</h3>{f"<ul>{points}</ul>" if points else ""}'
            f'<div class="bb-meta">{f"<b>{about}</b>" if about else ""}<span>Read at {outlet_links(story)}</span>'
            '</div></article>')


def timeline(stories, now):
    """Good news rises above the line and bad news hangs below it. Longer means more impact."""
    c = ui.colors()
    styles = {"good": (c["good"], "triangle-up", 1), "bad": (c["bad"], "triangle-down", -1),
              "mixed": (c["muted"], "diamond", 0), "neutral": (c["muted"], "circle", 0)}
    fig = go.Figure()
    for tone, (color, shape, side) in styles.items():
        its = [s for s in stories if s["tone"] == tone]
        if not its:
            continue
        x = [s["first_seen"].replace(tzinfo=None) for s in its]
        y = [side * s["impact"] for s in its]
        if side:
            fig.add_bar(x=x, y=y, width=1000 * 60 * 3, marker=dict(color=color, opacity=.45, cornerradius=0),
                        hoverinfo="skip", showlegend=False)
        fig.add_scatter(
            x=x, y=y, mode="markers", name=TONES[tone][1],
            marker=dict(color=color, symbol=shape, size=10 if side else 7, opacity=1 if side else .55,
                        line=dict(color=c["card"], width=1)),
            text=["<br>".join(textwrap.wrap(escape(s["headline"]), 48)) for s in its],
            customdata=[[when_text(s["first_seen"], now), level(s["impact"])] for s in its],
            hovertemplate="<b>%{text}</b><br>%{customdata[1]} impact, %{customdata[0]}<extra></extra>")
    ui.style_chart(fig, 300)
    start, end = now - dt.timedelta(hours=HOURS), now + dt.timedelta(hours=1)
    for day in range(3):
        date = (now - dt.timedelta(days=day)).date()
        opens, closes = (dt.datetime.combine(date, t) for t in (dt.time(9, 15), dt.time(15, 30)))
        if date.weekday() < 5 and closes > start.replace(tzinfo=None) and opens < end.replace(tzinfo=None):
            fig.add_vrect(x0=opens, x1=closes, fillcolor=c["track"], opacity=.5, line_width=0, layer="below")
    fig.add_hline(y=0, line=dict(color=c["muted"], width=1))
    fig.update_layout(hovermode="closest", barmode="overlay", margin=dict(l=10, r=10, t=12, b=30))
    fig.update_xaxes(range=[t.replace(tzinfo=None) for t in (start, end)], tickformat="%-I %p<br>%-d %b", nticks=9)
    fig.update_yaxes(range=[-108, 108], tickvals=[-70, 0, 70], ticktext=["Bad", "", "Good"])
    ui.chart_card(fig, None, "Which way the news pushed", "beat")
    st.caption("Last two days. The longer the line, the bigger the likely impact. Mixed and neutral stories "
               "sit on the middle line. Shaded: 9:15 am to 3:30 pm on weekdays.")


def analyse_panel(stories):
    waiting = [s for s in stories if not s["analysed"]][:AT_ONCE]
    done = sum(s["analysed"] for s in stories)
    if not waiting:
        return
    st.markdown((f"Claude has read {done} of {len(stories)} stories. For the rest, tone" if done else "Tone")
                + " and impact are rough guesses from the words in the headline.")
    if st.button(f"Analyse {len(waiting)} stories with Claude", icon=":material/auto_awesome:",
                 help="Sends the headlines and short feed summaries of the highest-ranked stories to Claude. "
                      "This is paid for through your Claude Console account."):
        try:
            with st.spinner("Claude is reading the stories…"):
                news.save_analysis(ai.analyse_news(waiting))
        except ai.NotSetUp:
            st.info("Claude is not set up on this computer. The README explains how, under 'AI summaries'. "
                    "Restart the app afterwards. The page works without it.")
        except ai.SummaryError as error:
            st.error(str(error))
        else:
            st.rerun()


def top_stories(stories, now, names):
    st.subheader("Top stories")
    lead, *others = stories[:TOP]
    left, right = st.columns([1.15, 1])
    with left, st.container(key="card-lead"):
        ui.html(story_html(lead, now, names, lead=True))
        for symbol in lead["symbols"][:3]:
            if symbol in names and st.button(f"Analyse {names[symbol]}", key=f"lead-{symbol}"):
                open_company(symbol)
    with left:
        my_news(stories, now, names)
    with right, st.container(key="card-others"):
        ui.html("".join(story_html(s, now, names) for s in others))


def my_news(stories, now, names):
    saved = store.load()
    # A share can be saved under its NSE or BSE symbol. The news uses the NSE one.
    mine = {p["symbol"].removesuffix(".BO").removesuffix(".NS") + ".NS"
            for p in saved["watchlist"] + saved["purchases"]}
    st.subheader("News on your stocks")
    if not mine:
        st.write("Add shares to your portfolio or watchlist to see their news here.")
        return
    found = [s for s in stories if mine & set(s["symbols"])][:TOP]
    if not found:
        st.write(f"No news in the last two days that names your {len(mine)} saved "
                 f"{'share' if len(mine) == 1 else 'shares'}.")
        return
    with st.container(key="card-mine"):
        ui.html("".join(story_html(s, now, names) for s in found))


def companies_in_news(stories, names):
    counts = {}
    for s in stories:
        for symbol in s["symbols"]:
            counts.setdefault(symbol, []).append(s)
    busiest = sorted(counts, key=lambda k: (len(counts[k]), sum(s["impact"] for s in counts[k])), reverse=True)[:6]
    busiest = [b for b in busiest if b in names]
    if not busiest:
        return
    st.subheader("Companies in the news")
    limits, measured = store.load()["limits"], scans.saved_today(busiest)
    columns = st.columns(3)
    for i, symbol in enumerate(busiest):
        its = counts[symbol]
        good, bad = (sum(s["tone"] == t for s in its) for t in ("good", "bad"))
        checks = analysis.judge(measured[symbol], limits) if symbol in measured else []
        passed, known = analysis.score(checks)
        with columns[i % 3], st.container(key=f"card-news{i}"):
            ui.html(f'<div class="sa-top"><h3 title="{escape(names[symbol])}">{escape(names[symbol])}</h3>'
                    f'<div class="n">{len(its)} {"story" if len(its) == 1 else "stories"}: '
                    f'{good} good, {bad} bad, {len(its) - good - bad} other</div>'
                    f'<div class="n">{f"Passes {passed} of {known} checklist rules" if known else "Checklist not run today"}'
                    f'</div>{ui.segments(checks)}</div>')
            if st.button("Open analysis", key=f"news-{symbol}", width="stretch"):
                open_company(symbol)


def all_news(stories, now, names):
    st.subheader("All news")
    left, middle, right = st.columns([1.3, 1.3, 1.2])
    text = left.text_input("Search", placeholder="A company or topic").strip().lower()
    subject = middle.segmented_control("Subject", list(news.SUBJECTS), format_func=news.SUBJECTS.get)
    tones = right.multiselect("Tone", list(TONES), format_func=lambda t: TONES[t][1], placeholder="Any")
    found = [s for s in sorted(stories, key=lambda s: s["first_seen"], reverse=True)
             if (not subject or s["subject"] == subject) and (not tones or s["tone"] in tones)
             and text in " ".join([s["headline"], *(a["title"] for a in s["articles"]),
                                   *(names.get(x, x) for x in s["symbols"]), *s["symbols"]]).lower()]
    if not found:
        st.write("No stories match. Try a shorter search or fewer filters.")
        return
    pages = st.session_state.get("news-pages", 1)
    with st.container(key="card-all"):
        ui.html("".join(story_html(s, now, names) for s in found[:pages * PAGE]))
    st.caption(f"Showing {min(len(found), pages * PAGE)} of {len(found)} stories, newest first.")
    if len(found) > pages * PAGE and st.button("Show more"):
        st.session_state["news-pages"] = pages + 1
        st.rerun()


def main():
    index = cached.nifty(500)
    names = dict(zip(index["Symbol"], index["Company"].str.replace(r" Ltd\.?$", "", regex=True)))
    head = st.container()
    refresh = st.button("Check for new stories", icon=":material/refresh:")
    if refresh or news.is_due():
        with st.spinner("Collecting the latest news…"):
            st.session_state["news-failed"] = news.collect(index)
    updated, now = news.status()["updated"], dt.datetime.now(news.IST)
    with head:
        ui.page_header("Bazaar Beat", "What moved the Indian market, and which way it pushed.",
                       f'<p class="muted">Updated {when_text(updated.astimezone(news.IST), now).lower()}</p>'
                       if updated else "")
    if failed := st.session_state.get("news-failed"):
        st.warning(f"Could not reach: {', '.join(failed)}. Other outlets are shown.")
    stories = news.stories(HOURS)
    if not stories:
        st.write("No stories yet. Check your internet connection, then press 'Check for new stories'.")
        return
    count = {t: sum(s["tone"] == t for s in stories) for t in TONES}
    ui.stat_strip([("Stories in two days", f"{len(stories)}", ""), ("Good news", f"{count['good']}", ""),
                   ("Bad news", f"{count['bad']}", ""),
                   ("Mixed or neutral", f"{count['mixed'] + count['neutral']}", "")])
    analyse_panel(stories)
    timeline(stories, now)
    top_stories(stories, now, names)
    companies_in_news(stories, names)
    all_news(stories, now, names)
    st.caption("Headlines belong to the outlets linked beside them. Tone and impact are estimates and can be "
               "wrong, so read the original before acting. This is information, not investment advice.")


try:
    main()
except Exception as error:
    st.error("The news page could not load. Your saved data has not been changed.")
    st.exception(error)
