import os
from datetime import datetime
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from loader import STYLE_CSS, load_citers, load_gs, load_wos, merge_sources

st.set_page_config(page_title="Research Impact Studio", page_icon="🎓", layout="wide")
st.markdown(STYLE_CSS, unsafe_allow_html=True)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GS_PATH, WOS_PATH = os.path.join(BASE_DIR, "gs.csv"), os.path.join(BASE_DIR, "wos.xlsx")
GS_COLOR, WOS_COLOR = "#2563eb", "#7c3aed"

def h_index(s): return sum(c >= i + 1 for i, c in enumerate(sorted(s, reverse=True)))
def i10_index(s): return sum(c >= 10 for c in s)

gs_ok, wos_ok = os.path.exists(GS_PATH), os.path.exists(WOS_PATH)
citers_df = load_citers(BASE_DIR)

with st.sidebar:
    st.header("🎛️ Studio Controls")
    st.success("gs.csv: Connected") if gs_ok else st.error("gs.csv: Missing")
    st.success("wos.xlsx: Connected") if wos_ok else st.error("wos.xlsx: Missing")
    st.success(f"citing file: {len(citers_df)} rows") if not citers_df.empty else st.info("citing.xlsx: Optional")
    start_year = st.number_input("📅 Chart Start Year:", 1990, datetime.now().year, 2017, 1)
    if st.button("🔄 Refresh Data", use_container_width=True): st.rerun()

if not gs_ok and not wos_ok: st.error("Place gs.csv and wos.xlsx inside " + BASE_DIR); st.stop()

try:
    gs_df, gs_yr = load_gs(GS_PATH) if gs_ok else (pd.DataFrame(), pd.DataFrame())
    wos_df, wos_yr = load_wos(WOS_PATH) if wos_ok else (pd.DataFrame(), pd.DataFrame())
    pubs_df = merge_sources(gs_df, wos_df)
except Exception as e:
    st.error(f"Error reading files: {e}"); st.stop()

if pubs_df.empty: st.warning("No publication rows detected."); st.stop()
if not wos_yr.empty: wos_yr = wos_yr[wos_yr["year"] >= start_year]
if not gs_yr.empty: gs_yr = gs_yr[gs_yr["year"] >= start_year]

pubs_df["age"] = (datetime.now().year - pubs_df["pub_year"] + 1).clip(lower=1)
pubs_df["vel_gs"] = (pubs_df["gs_citations"] / pubs_df["age"]).round(2)
pubs_df["vel_wos"] = (pubs_df["wos_citations"] / pubs_df["age"]).round(2)
pubs_df["yoy"] = pubs_df["citations_last_12m"] - pubs_df["citations_prev_12m"]
pubs_df["gap"] = pubs_df["gs_citations"] - pubs_df["wos_citations"]

st.markdown(f'<div class="banner"><h1>🎓 Research Impact & Citation Studio</h1><p>Google Scholar & Web of Science Analytics • {len(pubs_df)} Publications ({start_year}–Present)</p></div>', unsafe_allow_html=True)

t_gs, t_wos = int(pubs_df["gs_citations"].sum()), int(pubs_df["wos_citations"].sum())
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total Citations (GS / WoS)", f"{t_gs:,} / {t_wos:,}")
c2.metric("h-index (GS / WoS)", f"{h_index(pubs_df['gs_citations'])} / {h_index(pubs_df['wos_citations'])}")
c3.metric("i10-index (GS / WoS)", f"{i10_index(pubs_df['gs_citations'])} / {i10_index(pubs_df['wos_citations'])}")
c4.metric("Avg Velocity", f"{round(pubs_df['vel_gs' if t_gs > 0 else 'vel_wos'].mean(), 1)} / yr")
c5.metric("Tracked Papers", len(pubs_df))
st.write("")

tab1, tab2, tab3, tab4, tab5 = st.tabs(["📈 Growth & Trends", "🏆 Impact Leaderboard", "🔍 Who Cited Me", "🏛️ Journals", "📋 Raw Data"])

with tab1:
    st.markdown('<div class="card-blue"><strong>📈 Growth & Yearly Trajectory</strong></div>', unsafe_allow_html=True)
    src = st.radio("Data Source:", ["Web of Science", "Google Scholar", "Compare Both"], horizontal=True)
    top_n = st.slider("Papers in trajectory chart:", 1, min(12, len(pubs_df)), min(5, len(pubs_df)))
    col1, col2 = st.columns(2)
    yr_data = wos_yr if src == "Web of Science" else (gs_yr if src == "Google Scholar" else pd.concat([wos_yr, gs_yr], ignore_index=True))
    bar_col = WOS_COLOR if src == "Web of Science" else GS_COLOR
    if not yr_data.empty and src != "Compare Both":
        agg = yr_data.groupby("year")["Citations"].sum().reset_index().sort_values("year")
        agg["Cumulative"] = agg["Citations"].cumsum()
        with col1:
            fig = go.Figure()
            fig.add_trace(go.Bar(x=agg["year"], y=agg["Citations"], name="Annual", marker_color=bar_col, text=agg["Citations"], textposition="outside"))
            fig.add_trace(go.Scatter(x=agg["year"], y=agg["Cumulative"], name="Cumulative", yaxis="y2", mode="lines+markers", line=dict(color="#0f172a", width=2.5)))
            fig.update_layout(title=f"Annual & Cumulative ({src})", paper_bgcolor="#dbeafe", plot_bgcolor="#ffffff", xaxis_type="category", yaxis2=dict(overlaying="y", side="right"), legend=dict(orientation="h", y=1.12), height=400)
            st.plotly_chart(fig, use_container_width=True)
        with col2:
            sort_c = "wos_citations" if src == "Web of Science" else "gs_citations"
            top_t = pubs_df.sort_values(sort_c, ascending=False).head(top_n)["title"].tolist()
            fig2 = px.line(yr_data[yr_data["full_title"].isin(top_t)], x="year", y="Citations", color="title", markers=True, title="Per-Paper Yearly Trajectory")
            fig2.update_layout(paper_bgcolor="#dbeafe", plot_bgcolor="#ffffff", xaxis_type="category", legend=dict(orientation="h", y=-0.3), height=400)
            st.plotly_chart(fig2, use_container_width=True)
    elif not yr_data.empty:
        with col1:
            st.plotly_chart(px.bar(yr_data.groupby(["year", "Source"])["Citations"].sum().reset_index(), x="year", y="Citations", color="Source", barmode="group", text_auto=True, title="Annual Citations: GS vs WoS", color_discrete_map={"Google Scholar": GS_COLOR, "Web of Science": WOS_COLOR}).update_layout(paper_bgcolor="#dbeafe", plot_bgcolor="#ffffff", xaxis_type="category", height=380), use_container_width=True)
        with col2:
            top_p = pubs_df.sort_values("gs_citations", ascending=False).head(top_n).copy()
            top_p["short"] = top_p["title"].str[:32] + "..."
            st.plotly_chart(px.bar(top_p, x="short", y=["gs_citations", "wos_citations"], barmode="group", title="Top Papers: GS vs WoS", color_discrete_sequence=[GS_COLOR, WOS_COLOR]).update_layout(paper_bgcolor="#dbeafe", plot_bgcolor="#ffffff", height=380), use_container_width=True)

with tab2:
    st.markdown('<div class="card-amber"><strong>🏆 Publication Impact Leaderboard</strong></div>', unsafe_allow_html=True)
    sort_by = st.selectbox("Sort Leaderboard By:", ["gs_citations", "wos_citations", "vel_gs", "vel_wos", "yoy", "gap"])
    ranked = pubs_df.sort_values(by=sort_by, ascending=False).reset_index(drop=True)
    ranked.index += 1
    st.dataframe(ranked[["title", "journal", "pub_year", "gs_citations", "wos_citations", "vel_gs", "vel_wos", "yoy", "gap"]], use_container_width=True, height=480)

with tab3:
    st.markdown('<div class="card-green"><strong>🔍 Who Cited Me</strong></div>', unsafe_allow_html=True)
    if citers_df.empty:
        st.info("Export your Citing Articles from Web of Science as citing.xlsx (or citing.csv), place it in CitationTracker, and click Refresh Data.")
    else:
        q = st.text_input("🔎 Search citing papers by author, title, journal, or institution:")
        fc = citers_df[citers_df["Year"] >= start_year] if citers_df["Year"].max() > 0 else citers_df
        if q: fc = fc[fc.apply(lambda r: q.lower() in " ".join(r.astype(str)).lower(), axis=1)]
        cl, cr = st.columns([3, 2])
        with cl:
            st.dataframe(fc, use_container_width=True, height=420)
        with cr:
            tj = fc[fc["Journal"] != "Unknown"]["Journal"].value_counts().head(10).reset_index()
            tj.columns = ["Journal", "Citations"]
            st.plotly_chart(px.bar(tj, x="Citations", y="Journal", orientation="h", title="Top Citing Journals", color_discrete_sequence=[GS_COLOR]).update_layout(paper_bgcolor="#d1fae5", plot_bgcolor="#ffffff", yaxis=dict(autorange="reversed"), height=420), use_container_width=True)

with tab4:
    st.markdown('<div class="card-purple"><strong>🏛️ Journals & Publication Venues</strong></div>', unsafe_allow_html=True)
    j_df = pubs_df[pubs_df["journal"] != "Unknown"].groupby("journal").agg(Papers=("title", "count"), GS=("gs_citations", "sum"), WoS=("wos_citations", "sum")).reset_index().sort_values("GS", ascending=False).head(12)
    ca, cb = st.columns([3, 2])
    with ca:
        st.plotly_chart(px.bar(j_df, y="journal", x=["GS", "WoS"], orientation="h", barmode="group", title="Top Journals by Citations", color_discrete_sequence=[GS_COLOR, WOS_COLOR]).update_layout(paper_bgcolor="#ede9fe", plot_bgcolor="#ffffff", yaxis=dict(autorange="reversed"), height=420), use_container_width=True)
    with cb:
        st.plotly_chart(px.bar(j_df.head(10), x="Papers", y="journal", orientation="h", title="Papers Published per Journal", color_discrete_sequence=[GS_COLOR]).update_layout(paper_bgcolor="#ede9fe", plot_bgcolor="#ffffff", yaxis=dict(autorange="reversed"), height=420), use_container_width=True)

with tab5:
    st.markdown('<div class="card-slate"><strong>📋 Raw Merged Dataset</strong></div>', unsafe_allow_html=True)
    st.dataframe(pubs_df, use_container_width=True)
