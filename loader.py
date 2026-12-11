import re
from datetime import datetime
from difflib import SequenceMatcher
import pandas as pd

def clean_title(t):
    return "" if pd.isna(t) else re.sub(r"[^a-z0-9\s]", "", str(t).lower()).strip()

def find_col(cols, cands):
    low = {str(c).strip().lower(): c for c in cols}
    for k in cands:
        if k in low: return low[k]
    for k in cands:
        for l, orig in low.items():
            if k in l: return orig
    return None

def safe_int(val):
    num = pd.to_numeric(val, errors="coerce")
    return 0 if pd.isna(num) else int(num)

def extract_yearly(df, t_col, y_cols, label):
    if not y_cols: return pd.DataFrame()
    return pd.DataFrame([
        {"title": (str(r[t_col]).strip()[:42] + "..." if len(str(r[t_col]).strip()) > 42 else str(r[t_col]).strip()),
         "full_title": str(r[t_col]).strip(), "year": int(yc), "Citations": safe_int(r[yc]), "Source": label}
        for _, r in df.iterrows() for yc in y_cols
    ])

def load_wos(path):
    raw = pd.read_excel(path, header=None)
    h_row = next((i for i, r in raw.iterrows() if "title" in " ".join(str(v).lower() for v in r.values if pd.notna(v)) and any(w in " ".join(str(v).lower() for v in r.values if pd.notna(v)) for w in ["year", "total"])), 0)
    df = pd.read_excel(path, header=h_row)
    df.columns = [str(c).strip() for c in df.columns]
    t_col = find_col(df.columns, ["title", "article title", "document title"])
    j_col = find_col(df.columns, ["source title", "journal", "publication name"])
    y_col = find_col(df.columns, ["publication year", "year", "pub year"])
    tot_col = find_col(df.columns, ["total citations", "times cited", "total"])
    y_cols = sorted([c for c in df.columns if re.fullmatch(r"(19|20)\d{2}", str(c).strip())], key=int)
    if not t_col: return pd.DataFrame(), pd.DataFrame()
    df = df[df[t_col].notna()].copy()
    df["clean_title"] = df[t_col].apply(clean_title)
    df = df[df["clean_title"] != ""]
    pubs = pd.DataFrame({
        "title": df[t_col].astype(str).str.strip(), "clean_title": df["clean_title"],
        "journal": df[j_col].fillna("Unknown") if j_col else "Unknown",
        "pub_year": pd.to_numeric(df[y_col], errors="coerce").fillna(datetime.now().year).astype(int) if y_col else datetime.now().year,
        "wos_citations": pd.to_numeric(df[tot_col], errors="coerce").fillna(0).astype(int) if tot_col else (df[y_cols].apply(pd.to_numeric, errors="coerce").fillna(0).sum(axis=1).astype(int) if y_cols else 0),
        "citations_last_12m": pd.to_numeric(df[y_cols[-1]], errors="coerce").fillna(0).astype(int) if len(y_cols) >= 1 else 0,
        "citations_prev_12m": pd.to_numeric(df[y_cols[-2]], errors="coerce").fillna(0).astype(int) if len(y_cols) >= 2 else 0,
    })
    return pubs, extract_yearly(df, t_col, y_cols, "Web of Science")

def load_gs(path):
    df = pd.read_csv(path)
    df.columns = [str(c).strip() for c in df.columns]
    t_col = find_col(df.columns, ["title", "article", "publication"])
    c_col = find_col(df.columns, ["cites", "citations", "cited by", "total citations"])
    y_col = find_col(df.columns, ["year", "pub year", "publication year"])
    j_col = find_col(df.columns, ["source", "journal", "venue", "publication"])
    y_cols = sorted([c for c in df.columns if re.fullmatch(r"(19|20)\d{2}", str(c).strip())], key=int)
    if not t_col: return pd.DataFrame(), pd.DataFrame()
    df = df[df[t_col].notna()].copy()
    pubs = pd.DataFrame({
        "title": df[t_col].astype(str).str.strip(), "clean_title": df[t_col].apply(clean_title),
        "gs_citations": pd.to_numeric(df[c_col], errors="coerce").fillna(0).astype(int) if c_col else (df[y_cols].apply(pd.to_numeric, errors="coerce").fillna(0).sum(axis=1).astype(int) if y_cols else 0),
        "gs_year": pd.to_numeric(df[y_col], errors="coerce").fillna(datetime.now().year).astype(int) if y_col else datetime.now().year,
        "gs_journal": df[j_col].fillna("Unknown") if j_col else "Unknown"
    })
    return pubs, extract_yearly(df, t_col, y_cols, "Google Scholar")

def merge_sources(gs_df, wos_df):
    if gs_df.empty and wos_df.empty: return pd.DataFrame()
    if wos_df.empty:
        m = gs_df.rename(columns={"gs_year": "pub_year", "gs_journal": "journal"}).copy()
        m["wos_citations"] = m["citations_last_12m"] = m["citations_prev_12m"] = 0
        return m
    if gs_df.empty:
        m = wos_df.copy()
        m["gs_citations"] = 0
        return m
    rows, used = [], set()
    for _, g in gs_df.iterrows():
        best_s, best_i = 0.0, None
        for i, w in wos_df.iterrows():
            if i not in used:
                s = SequenceMatcher(None, g["clean_title"], w["clean_title"]).ratio()
                if s > best_s: best_s, best_i = s, i
        if best_s >= 0.82 and best_i is not None:
            used.add(best_i)
            w = wos_df.loc[best_i]
            rows.append({"title": w["title"], "journal": w["journal"] if w["journal"] != "Unknown" else g["gs_journal"], "pub_year": int(w["pub_year"]), "gs_citations": int(g["gs_citations"]), "wos_citations": int(w["wos_citations"]), "citations_last_12m": int(w["citations_last_12m"]), "citations_prev_12m": int(w["citations_prev_12m"])})
        else:
            rows.append({"title": g["title"], "journal": g["gs_journal"], "pub_year": int(g["gs_year"]), "gs_citations": int(g["gs_citations"]), "wos_citations": 0, "citations_last_12m": 0, "citations_prev_12m": 0})
    for i, w in wos_df.iterrows():
        if i not in used:
            rows.append({"title": w["title"], "journal": w["journal"], "pub_year": int(w["pub_year"]), "gs_citations": 0, "wos_citations": int(w["wos_citations"]), "citations_last_12m": int(w["citations_last_12m"]), "citations_prev_12m": int(w["citations_prev_12m"])})
    return pd.DataFrame(rows)
def load_citers(base_dir):
    import os
    for fname in ["citing.xlsx", "citing.xls", "citing.csv"]:
        fpath = os.path.join(base_dir, fname)
        if os.path.exists(fpath):
            df = pd.read_excel(fpath) if fname.endswith(("xlsx", "xls")) else pd.read_csv(fpath)
            df.columns = [str(c).strip() for c in df.columns]
            t_col = find_col(df.columns, ["article title", "title", "document title"])
            a_col = find_col(df.columns, ["authors", "author"])
            j_col = find_col(df.columns, ["source title", "journal", "publication name"])
            y_col = find_col(df.columns, ["publication year", "year"])
            aff_col = find_col(df.columns, ["addresses", "affiliations", "reprint addresses", "institution"])
            if not t_col:
                return pd.DataFrame()
            out = pd.DataFrame({
                "Citing Title": df[t_col].fillna("Unknown").astype(str),
                "Authors": df[a_col].fillna("Unknown").astype(str) if a_col else "Unknown",
                "Journal": df[j_col].fillna("Unknown").astype(str) if j_col else "Unknown",
                "Year": pd.to_numeric(df[y_col], errors="coerce").fillna(0).astype(int) if y_col else 0,
                "Affiliation": df[aff_col].fillna("Unknown").astype(str) if aff_col else "Unknown",
            })
            return out[out["Citing Title"] != "Unknown"]
    return pd.DataFrame()
STYLE_CSS = """
<style>
[data-testid="stAppViewContainer"] { background: #f4f6fb; }
[data-testid="stSidebar"] { background: #1e293b; }
[data-testid="stSidebar"] * { color: #f8fafc !important; }
[data-testid="stSidebar"] input { color: #0f172a !important; }
.block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
.profile-card {
    background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 55%, #2563eb 100%);
    padding: 1.8rem 2.2rem; border-radius: 16px; color: white; margin-bottom: 1.4rem;
    box-shadow: 0 10px 25px rgba(30, 58, 138, 0.2);
}
.profile-card h1 { margin: 0; font-size: 2rem; font-weight: 700; color: white; }
.profile-sub { margin: 0.3rem 0 0.3rem 0; font-size: 1.05rem; color: #bfdbfe; font-weight: 500; }
.profile-bio { margin: 0 0 1rem 0; font-size: 0.95rem; color: #e2e8f0; max-width: 850px; line-height: 1.5; }
.badge-row a {
    display: inline-block; background: rgba(255,255,255,0.15); color: #ffffff !important;
    text-decoration: none; padding: 0.35rem 0.85rem; border-radius: 20px; font-size: 0.85rem;
    margin-right: 0.5rem; margin-bottom: 0.3rem; border: 1px solid rgba(255,255,255,0.25);
}
.badge-row a:hover { background: rgba(255,255,255,0.3); }
div[data-testid="stMetric"] {
    background: #ffffff; border: 1px solid #e2e8f0; border-top: 4px solid #2563eb;
    padding: 0.85rem 1rem; border-radius: 10px;
}
.feat-card {
    background: #ffffff; border: 1px solid #e2e8f0; border-left: 5px solid #f59e0b;
    padding: 1rem 1.2rem; border-radius: 12px; height: 100%;
    box-shadow: 0 4px 12px rgba(0,0,0,0.04);
}
.feat-tag {
    display: inline-block; background: #fef3c7; color: #92400e; font-size: 0.75rem;
    font-weight: 700; padding: 0.15rem 0.6rem; border-radius: 12px; margin-bottom: 0.45rem;
}
.feat-title { font-weight: 600; font-size: 0.96rem; color: #0f172a; margin-bottom: 0.35rem; line-height: 1.35; }
.feat-meta { font-size: 0.83rem; color: #475569; }
.card-blue { background: #dbeafe; padding: 1rem 1.2rem; border-radius: 12px; border: 1px solid #bfdbfe; }
.card-amber { background: #fef3c7; padding: 1rem 1.2rem; border-radius: 12px; border: 1px solid #fde68a; }
.card-green { background: #d1fae5; padding: 1rem 1.2rem; border-radius: 12px; border: 1px solid #a7f3d0; }
.card-purple { background: #ede9fe; padding: 1rem 1.2rem; border-radius: 12px; border: 1px solid #ddd6fe; }
.card-slate { background: #e2e8f0; padding: 1rem 1.2rem; border-radius: 12px; border: 1px solid #cbd5e1; }
</style>
"""
def render_profile(name, title, aff, bio, gs, wos, orcid):
    return f'<div class="profile-card"><h1>{name}</h1><div class="profile-sub">{title}</div><div style="font-size:0.95rem;color:#93c5fd;margin-bottom:0.65rem;">{aff}</div><div class="profile-bio">{bio}</div><div class="badge-row"><a href="{gs}" target="_blank">🎓 Google Scholar</a><a href="{wos}" target="_blank">🔬 Web of Science</a><a href="{orcid}" target="_blank">🆔 ORCID Profile</a></div></div>'

def render_feat(pub):
    link_html = f'<div style="margin-top:0.55rem;"><a href="{pub["url"]}" target="_blank" style="display:inline-block;background:#eff6ff;color:#1d4ed8;text-decoration:none;padding:0.25rem 0.65rem;border-radius:8px;font-size:0.8rem;font-weight:600;border:1px solid #bfdbfe;">🔗 Read Article ↗</a></div>' if pub.get("url") else ""
    return f'<div class="feat-card" style="margin-bottom:0.8rem;"><div class="feat-tag">{pub["badge"]}</div><div class="feat-title">{pub["title"]}</div><div class="feat-meta"><i>{pub["journal"]}</i> ({pub["pub_year"]})<br><b>GS Cites:</b> {pub["gs_citations"]} &nbsp;|&nbsp; <b>WoS Cites:</b> {pub["wos_citations"]}</div>{link_html}</div>'

