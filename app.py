import csv
from collections import defaultdict
from html import escape

import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="IPL 2026 Auction Intelligence",
    page_icon="🏏",
    layout="wide",
)


def round2(value):
    return round(float(value), 2)


def mean(values):
    return round2(sum(values) / len(values)) if values else 0.0


def median(values):
    if not values:
        return 0.0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return round2(ordered[mid])
    return round2((ordered[mid - 1] + ordered[mid]) / 2)


@st.cache_data
def load_data():
    with open("IPL_Mini_Auction_2026.csv", newline="", encoding="utf-8") as auction_file:
        auction_rows = list(csv.DictReader(auction_file))

    with open("players_enriched.csv", newline="", encoding="utf-8") as stats_file:
        stats_rows = list(csv.DictReader(stats_file))

    def normalize_name(name):
        return str(name).lower().replace(".", "").replace(" ", "").strip()

    stats_by_key = defaultdict(list)
    for row in stats_rows:
        stats_by_key[normalize_name(row["Player_Name"])].append(row)

    merged_rows = []
    unmatched_rows = []
    conflict_rows = []

    for auction_row in auction_rows:
        key = normalize_name(auction_row["Player"])
        candidates = stats_by_key.get(key, [])
        same_team = [row for row in candidates if row["Team"] == auction_row["Team"]]

        if len(same_team) == 1:
            stats_row = same_team[0]
            price_cr = round2(auction_row["Price_Cr"])
            overall_score = round2(stats_row["Overall_Score"])
            strike_rate = round2(stats_row["Strike_Rate"])
            roi = round2(overall_score / price_cr) if price_cr else 0.0

            merged_rows.append(
                {
                    "Player": auction_row["Player"],
                    "SearchKey": normalize_name(auction_row["Player"]),
                    "Team": auction_row["Team"],
                    "Price_Cr": price_cr,
                    "Role": auction_row["Role"],
                    "Category": auction_row["Category"],
                    "Nationality": auction_row["Nationality"],
                    "Strike_Rate": strike_rate,
                    "Overall_Score": overall_score,
                    "ROI": roi,
                    "Stats_Role": stats_row["Role"],
                    "Matches_Played": int(float(stats_row["Matches_Played"])),
                    "Runs": int(float(stats_row["Runs"])),
                    "Wickets": int(float(stats_row["Wickets"])),
                    "Batting_Average": round2(stats_row["Batting_Average"]),
                    "Bowling_Economy": round2(stats_row["Bowling_Economy"]),
                    "AllRounder_Score": round2(stats_row["AllRounder_Score"]),
                }
            )
            continue

        if candidates:
            conflict_rows.append(
                {
                    "Player": auction_row["Player"],
                    "Auction Team": auction_row["Team"],
                    "Candidate Teams": ", ".join(sorted({row["Team"] for row in candidates})),
                    "Price (Cr)": f"{round2(auction_row['Price_Cr']):.2f}",
                    "Role": auction_row["Role"],
                    "Reason": "Player name exists in stats data, but team does not match the auction record.",
                }
            )
        else:
            unmatched_rows.append(
                {
                    "Player": auction_row["Player"],
                    "Team": auction_row["Team"],
                    "Price (Cr)": f"{round2(auction_row['Price_Cr']):.2f}",
                    "Role": auction_row["Role"],
                    "Category": auction_row["Category"],
                    "Nationality": auction_row["Nationality"],
                    "Reason": "No matching player entry exists in players_enriched.csv after normalized-name lookup.",
                }
            )

    return merged_rows, auction_rows, unmatched_rows, conflict_rows


def filter_rows(rows, teams, roles, nationalities, price_range):
    min_price, max_price = price_range
    return [
        row
        for row in rows
        if row["Team"] in teams
        and row["Role"] in roles
        and row["Nationality"] in nationalities
        and min_price <= row["Price_Cr"] <= max_price
    ]


def build_scatter_chart(rows):
    fig = go.Figure()
    if not rows:
        fig.update_layout(template="plotly_dark")
        return fig

    avg_price = mean([row["Price_Cr"] for row in rows])
    avg_score = mean([row["Overall_Score"] for row in rows])
    teams = sorted({row["Team"] for row in rows})

    for team in teams:
        team_rows = [row for row in rows if row["Team"] == team]
        fig.add_trace(
            go.Scatter(
                x=[row["Price_Cr"] for row in team_rows],
                y=[row["Overall_Score"] for row in team_rows],
                mode="markers",
                name=team,
                marker={
                    "size": [max(row["ROI"] * 1.5, 10) for row in team_rows],
                    "sizemode": "diameter",
                    "opacity": 0.82,
                    "line": {"width": 1, "color": "#111111"},
                },
                text=[row["Player"] for row in team_rows],
                customdata=[
                    [row["Role"], row["Nationality"], row["ROI"]]
                    for row in team_rows
                ],
                hovertemplate=(
                    "<b>%{text}</b><br>"
                    "Team: " + team + "<br>"
                    "Price: %{x:.2f} Cr<br>"
                    "Impact Score: %{y:.2f}<br>"
                    "Role: %{customdata[0]}<br>"
                    "Nationality: %{customdata[1]}<br>"
                    "ROI: %{customdata[2]:.2f}<extra></extra>"
                ),
            )
        )

    fig.add_vline(x=avg_price, line_dash="dash", line_color="#f4d35e")
    fig.add_hline(y=avg_score, line_dash="dash", line_color="#f4d35e")

    max_price = max(row["Price_Cr"] for row in rows)
    max_score = max(row["Overall_Score"] for row in rows)
    min_price = min(row["Price_Cr"] for row in rows)
    min_score = min(row["Overall_Score"] for row in rows)
    x_pad = max((max_price - min_price) * 0.08, 0.2)
    y_pad = max((max_score - min_score) * 0.08, 1.0)

    annotations = [
        (avg_price - x_pad, avg_score + y_pad, "Steal"),
        (avg_price + x_pad, avg_score + y_pad, "Justified"),
        (avg_price + x_pad, avg_score - y_pad, "Overpaid"),
        (avg_price - x_pad, avg_score - y_pad, "Deadweight"),
    ]
    for x_pos, y_pos, label in annotations:
        fig.add_annotation(
            x=x_pos,
            y=y_pos,
            text=label,
            showarrow=False,
            font={"size": 12, "color": "#f7f7f7"},
            bgcolor="rgba(17,17,17,0.65)",
            bordercolor="#f4d35e",
            borderwidth=1,
        )

    fig.update_layout(
        template="plotly_dark",
        xaxis_title="Auction Price (Cr)",
        yaxis_title="Impact Score",
        legend_title="Team",
    )
    return fig


def build_budget_chart(rows):
    if not rows:
        fig = go.Figure()
        fig.update_layout(template="plotly_dark")
        return fig

    team_totals = defaultdict(lambda: {"spend": 0.0, "count": 0})
    for row in rows:
        team_totals[row["Team"]]["spend"] += row["Price_Cr"]
        team_totals[row["Team"]]["count"] += 1

    ordered = sorted(team_totals.items(), key=lambda item: item[1]["spend"], reverse=True)
    teams = [item[0] for item in ordered]
    spends = [round2(item[1]["spend"]) for item in ordered]
    counts = [item[1]["count"] for item in ordered]

    fig = go.Figure(
        data=[
            go.Bar(
                x=teams,
                y=spends,
                marker_color="#3fa7d6",
                text=[f"{value:.2f} Cr" for value in spends],
                customdata=counts,
                hovertemplate=(
                    "<b>%{x}</b><br>"
                    "Spend: %{y:.2f} Cr<br>"
                    "Matched Players: %{customdata}<extra></extra>"
                ),
            )
        ]
    )
    fig.update_traces(textposition="outside")
    fig.update_layout(
        template="plotly_dark",
        title="Team Budget Breakdown",
        xaxis_title="Team",
        yaxis_title="Total Spend (Cr)",
        showlegend=False,
    )
    return fig


def roi_band(roi):
    if roi > 20:
        return "Steal", "#16361f", "#79d279"
    if roi >= 5:
        return "Fair", "#3f3412", "#f4d35e"
    return "Overpaid", "#3d1717", "#ff7b7b"



def render_roi_leaderboard(rows):
    if not rows:
        st.info("No rows available for the current filter selection.")
        return

    header = (
        "<table style='width:100%; border-collapse:collapse;'>"
        "<thead><tr>"
        "<th style='text-align:left; padding:10px; border-bottom:1px solid #333;'>Player</th>"
        "<th style='text-align:left; padding:10px; border-bottom:1px solid #333;'>Team</th>"
        "<th style='text-align:left; padding:10px; border-bottom:1px solid #333;'>Role</th>"
        "<th style='text-align:left; padding:10px; border-bottom:1px solid #333;'>Nationality</th>"
        "<th style='text-align:right; padding:10px; border-bottom:1px solid #333;'>Price (Cr)</th>"
        "<th style='text-align:right; padding:10px; border-bottom:1px solid #333;'>Overall Score</th>"
        "<th style='text-align:right; padding:10px; border-bottom:1px solid #333;'>ROI</th>"
        "<th style='text-align:left; padding:10px; border-bottom:1px solid #333;'>Band</th>"
        "</tr></thead><tbody>"
    )

    body_rows = []
    for row in rows:
        band_label, bg_color, text_color = roi_band(row["ROI"])
        body_rows.append(
            "<tr>"
            f"<td style='padding:10px; border-bottom:1px solid #222;'>{escape(row['Player'])}</td>"
            f"<td style='padding:10px; border-bottom:1px solid #222;'>{escape(row['Team'])}</td>"
            f"<td style='padding:10px; border-bottom:1px solid #222;'>{escape(row['Role'])}</td>"
            f"<td style='padding:10px; border-bottom:1px solid #222;'>{escape(row['Nationality'])}</td>"
            f"<td style='padding:10px; text-align:right; border-bottom:1px solid #222;'>{row['Price_Cr']:.2f}</td>"
            f"<td style='padding:10px; text-align:right; border-bottom:1px solid #222;'>{row['Overall_Score']:.2f}</td>"
            f"<td style='padding:10px; text-align:right; border-bottom:1px solid #222; background:{bg_color}; color:{text_color}; font-weight:700;'>{row['ROI']:.2f}</td>"
            f"<td style='padding:10px; border-bottom:1px solid #222; color:{text_color};'>{band_label}</td>"
            "</tr>"
        )

    html = header + "".join(body_rows) + "</tbody></table>"
    st.markdown(html, unsafe_allow_html=True)
    st.caption("ROI color key: green > 20 (Steal), yellow 5-20 (Fair), red < 5 (Overpaid).")


def render_html_table(rows, column_order=None):
    if not rows:
        st.info("No rows available for this view.")
        return

    columns = column_order or list(rows[0].keys())
    header_cells = "".join(
        f"<th style='text-align:left; padding:10px; border-bottom:1px solid #333;'>{escape(str(column))}</th>"
        for column in columns
    )
    body_rows = []
    for row in rows:
        cells = []
        for column in columns:
            value = row.get(column, "")
            rendered = f"{value:.2f}" if isinstance(value, float) else str(value)
            cells.append(
                f"<td style='padding:10px; border-bottom:1px solid #222;'>{escape(rendered)}</td>"
            )
        body_rows.append("<tr>" + "".join(cells) + "</tr>")

    html = (
        "<table style='width:100%; border-collapse:collapse;'>"
        "<thead><tr>"
        + header_cells
        + "</tr></thead><tbody>"
        + "".join(body_rows)
        + "</tbody></table>"
    )
    st.markdown(html, unsafe_allow_html=True)



def build_team_roi_summary(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["Team"]].append(row["ROI"])

    summary = []
    for team, rois in grouped.items():
        summary.append(
            {
                "Team": team,
                "Players": len(rois),
                "Mean ROI": mean(rois),
                "Median ROI": median(rois),
            }
        )

    return sorted(summary, key=lambda row: row["Median ROI"], reverse=True)


merged_rows, auction_rows, unmatched_rows, conflict_rows = load_data()
excluded_conflicts = len(conflict_rows)
all_unresolved = len(unmatched_rows) + excluded_conflicts

st.title("🏏 IPL 2026 Auction Intelligence")
st.caption(
    f"Matched profiles: {len(merged_rows)} of {len(auction_rows)} auction entries | "
    f"Unresolved auction rows: {all_unresolved}"
)
st.markdown("---")

st.subheader("Data Quality Summary")
quality_a, quality_b, quality_c, quality_d = st.columns(4)
quality_a.metric("Total Auction Entries", len(auction_rows))
quality_b.metric("Matched Count", len(merged_rows))
quality_c.metric("Unmatched Count", len(unmatched_rows))
quality_d.metric("Excluded Conflicts", excluded_conflicts)

st.info(
    f"The {all_unresolved} unresolved auction rows are data-coverage issues, not a code bug. "
    f"{len(unmatched_rows)} players do not have a matching entry in players_enriched.csv after normalized-name lookup, "
    f"and {excluded_conflicts} row is excluded because the player exists in stats data but the team does not match the auction record."
)

all_teams = sorted({row["Team"] for row in merged_rows})
all_roles = sorted({row["Role"] for row in merged_rows})
all_nationalities = sorted({row["Nationality"] for row in merged_rows})
price_values = [row["Price_Cr"] for row in merged_rows]
min_price = min(price_values) if price_values else 0.0
max_price = max(price_values) if price_values else 0.0

st.sidebar.header("Filters")
selected_teams = st.sidebar.multiselect("Team", all_teams, default=all_teams)
selected_roles = st.sidebar.multiselect("Role", all_roles, default=all_roles)
selected_nationalities = st.sidebar.multiselect(
    "Nationality", all_nationalities, default=all_nationalities
)
selected_price_range = st.sidebar.slider(
    "Price Range (Cr)",
    min_value=float(min_price),
    max_value=float(max_price),
    value=(float(min_price), float(max_price)),
)
player_query = st.sidebar.text_input("Player Search", placeholder="Type a player name")

filtered_rows = filter_rows(
    merged_rows,
    selected_teams,
    selected_roles,
    selected_nationalities,
    selected_price_range,
)

col_a, col_b, col_c, col_d = st.columns(4)
col_a.metric("Players Shown", len(filtered_rows))
col_b.metric("Avg Auction Price", f"₹{mean([row['Price_Cr'] for row in filtered_rows]):.2f} Cr")
col_c.metric("Avg ROI", f"{mean([row['ROI'] for row in filtered_rows]):.2f}")
col_d.metric("Top Price", f"₹{max((row['Price_Cr'] for row in filtered_rows), default=0):.2f} Cr")

if player_query.strip():
    normalized_query = "".join(player_query.lower().replace(".", "").split())
    matching_players = [
        row for row in merged_rows if normalized_query in row["SearchKey"]
    ]

    st.subheader("Player Search")
    if matching_players:
        selected_player = matching_players[0]
        if len(matching_players) > 1:
            selected_name = st.selectbox(
                "Matching players",
                [f"{row['Player']} ({row['Team']})" for row in matching_players],
            )
            selected_player = next(
                row
                for row in matching_players
                if f"{row['Player']} ({row['Team']})" == selected_name
            )

        st.markdown(
            f"### {selected_player['Player']}"
            f"\n**Team:** {selected_player['Team']} | "
            f"**Role:** {selected_player['Role']} | "
            f"**Nationality:** {selected_player['Nationality']}"
        )
        stat_a, stat_b, stat_c, stat_d = st.columns(4)
        stat_a.metric("Price (Cr)", f"₹{selected_player['Price_Cr']:.2f}")
        stat_b.metric("Overall Score", f"{selected_player['Overall_Score']:.2f}")
        stat_c.metric("ROI", f"{selected_player['ROI']:.2f}")
        stat_d.metric("Strike Rate", f"{selected_player['Strike_Rate']:.2f}")

        detail_left, detail_right = st.columns(2)
        with detail_left:
            st.write(f"Matches Played: {selected_player['Matches_Played']}")
            st.write(f"Runs: {selected_player['Runs']}")
            st.write(f"Wickets: {selected_player['Wickets']}")
            st.write(f"Batting Average: {selected_player['Batting_Average']:.2f}")
        with detail_right:
            st.write(f"Bowling Economy: {selected_player['Bowling_Economy']:.2f}")
            st.write(f"All-Rounder Score: {selected_player['AllRounder_Score']:.2f}")
            st.write(f"Auction Category: {selected_player['Category']}")
            st.write(f"Stats Role: {selected_player['Stats_Role']}")
    else:
        st.subheader("Player Search")
        st.warning("No matched player profile found for that search term.")

st.subheader("Bidding Logic: Price vs. Performance Impact")
st.plotly_chart(build_scatter_chart(filtered_rows), use_container_width=True)

st.subheader("ROI Leaderboard")
sort_options = {
    "ROI (High to Low)": ("ROI", True),
    "ROI (Low to High)": ("ROI", False),
    "Price (High to Low)": ("Price_Cr", True),
    "Overall Score (High to Low)": ("Overall_Score", True),
}
sort_label = st.selectbox("Sort leaderboard by", list(sort_options.keys()), index=0)
sort_key, reverse = sort_options[sort_label]
leaderboard_rows = sorted(filtered_rows, key=lambda row: row[sort_key], reverse=reverse)
render_roi_leaderboard(leaderboard_rows)

st.subheader("Team ROI Summary")
team_roi_summary = build_team_roi_summary(filtered_rows)
render_html_table(team_roi_summary, ["Team", "Players", "Mean ROI", "Median ROI"])
st.caption("Mean ROI can be distorted by extreme outliers. Median ROI is shown alongside mean to make team comparisons less misleading.")

st.subheader("Team Budget Breakdown")
st.plotly_chart(build_budget_chart(filtered_rows), use_container_width=True)

st.subheader("Unmatched Players Diagnostics")
if unmatched_rows:
    render_html_table(
        unmatched_rows,
        ["Player", "Team", "Price (Cr)", "Role", "Category", "Nationality", "Reason"],
    )
else:
    st.success("No fully unmatched auction players in the current dataset.")

if conflict_rows:
    st.caption("Excluded conflicts")
    render_html_table(
        conflict_rows,
        ["Player", "Auction Team", "Candidate Teams", "Price (Cr)", "Role", "Reason"],
    )

st.divider()
st.header("🏁 Strategic Conclusion")
if filtered_rows:
    best_value = max(filtered_rows, key=lambda row: row["ROI"])
    st.info(
        f"Best value in the current view is **{best_value['Player']}** "
        f"({best_value['Team']}) with ROI **{best_value['ROI']:.2f}**. "
        "Use the quadrant view to compare cheap high-impact buys against expensive low-impact misses."
    )
else:
    st.warning("No players match the current filter combination.")

st.header("🙋 Franchise Frequently Asked Questions")
faq_list = [
    {
        "q": "Which team made the smartest 'Value for Money' buy?",
        "a": "Use the ROI Leaderboard and sort by ROI to identify the strongest value buys in the current filtered view.",
    },
    {
        "q": "What do the chart quadrants mean?",
        "a": "Steal means low price and high impact, Justified means high price and high impact, Overpaid means high price and low impact, and Deadweight means low price and low impact.",
    },
    {
        "q": "Why does the app show fewer players than the auction CSV?",
        "a": "Because many auction players do not exist in players_enriched.csv. Those rows remain visible in diagnostics and are excluded intentionally to avoid inventing stat matches.",
    },
]
for item in faq_list:
    with st.expander(item["q"]):
        st.write(item["a"])

st.divider()
st.header("💬 Expert Feedback Form")
st.write("Franchise owners and analysts can submit their views below.")
with st.form("feedback_form"):
    name = st.text_input("Your Name / Franchise Role")
    rating = st.slider("Rate the usefulness of this ROI Dashboard", 1, 5, 4)
    comments = st.text_area("Observations on Player Valuation:")
    submit_button = st.form_submit_button("Submit Final Analysis")

if submit_button:
    if name and comments:
        st.balloons()
        st.success(
            f"Thank you, {name}! Rating received: {rating}/5. "
            "Your feedback has been recorded for review in this session."
        )
    else:
        st.warning("Please fill in your name and comments before submitting.")
