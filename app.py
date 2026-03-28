import streamlit as st
from pathlib import Path
from engine import OmnisearchEngine
import base64
import os

st.set_page_config(page_title="Omnisearch", page_icon="O", layout="wide")

# ── Styling ───────────────────────────────────────────────────────

st.markdown(
    """
    <style>
    .main-header {
        font-size: 3rem;
        font-weight: 700;
        letter-spacing: -0.02em;
        margin-bottom: 0;
    }
    .sub-header {
        font-size: 1.1rem;
        color: #888;
        margin-top: -0.5rem;
        margin-bottom: 2rem;
    }
    .result-card {
        border: 1px solid #333;
        border-radius: 12px;
        padding: 1rem 1.2rem;
        margin-bottom: 0.75rem;
        background: #0e1117;
    }
    .result-score {
        font-size: 0.8rem;
        color: #888;
        float: right;
    }
    .result-type {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 600;
        margin-right: 0.5rem;
    }
    .type-text { background: #1a3a2a; color: #4ade80; }
    .type-image { background: #3a2a1a; color: #fb923c; }
    .type-pdf { background: #2a1a3a; color: #c084fc; }
    .type-video { background: #1a2a3a; color: #60a5fa; }
    .type-audio { background: #3a1a2a; color: #f472b6; }
    .result-path {
        font-size: 0.8rem;
        color: #666;
        margin-top: 0.25rem;
        word-break: break-all;
    }
    .result-preview {
        font-size: 0.9rem;
        color: #ccc;
        margin-top: 0.5rem;
        white-space: pre-wrap;
        max-height: 120px;
        overflow: hidden;
    }
    .stat-number {
        font-size: 2rem;
        font-weight: 700;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ── Type icons ────────────────────────────────────────────────────

TYPE_LABELS = {
    "text": ("TEXT", "type-text"),
    "image": ("IMAGE", "type-image"),
    "pdf": ("PDF", "type-pdf"),
    "video": ("VIDEO", "type-video"),
    "audio": ("AUDIO", "type-audio"),
}


# ── Session state ─────────────────────────────────────────────────

if "engine" not in st.session_state:
    st.session_state.engine = OmnisearchEngine()
if "indexed" not in st.session_state:
    st.session_state.indexed = False
if "results" not in st.session_state:
    st.session_state.results = []
if "index_dir" not in st.session_state:
    st.session_state.index_dir = ""

engine: OmnisearchEngine = st.session_state.engine

# ── Sidebar ───────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("### Index a directory")
    index_dir = st.text_input(
        "Directory path",
        value=st.session_state.index_dir,
        placeholder="/path/to/your/files",
    )

    col1, col2 = st.columns(2)
    with col1:
        index_btn = st.button("Index", use_container_width=True, type="primary")
    with col2:
        clear_btn = st.button("Clear", use_container_width=True)

    if clear_btn:
        st.session_state.engine = OmnisearchEngine()
        st.session_state.indexed = False
        st.session_state.results = []
        engine = st.session_state.engine
        st.rerun()

    if index_btn and index_dir:
        if not Path(index_dir).is_dir():
            st.error("Not a valid directory")
        else:
            st.session_state.index_dir = index_dir
            files = engine.discover_files(index_dir)
            if not files:
                st.warning("No supported files found")
            else:
                progress_bar = st.progress(0, text="Indexing...")
                status_text = st.empty()

                def on_progress(current, total, name):
                    progress_bar.progress(current / total, text=f"{current}/{total}")
                    status_text.text(name)

                engine.index_directory(index_dir, progress_callback=on_progress)
                progress_bar.progress(1.0, text="Done!")
                status_text.empty()
                st.session_state.indexed = True
                st.rerun()

    # Load saved index
    st.markdown("---")
    st.markdown("### Saved index")
    load_dir = st.text_input("Index path", placeholder=".omnisearch_index")
    lcol1, lcol2 = st.columns(2)
    with lcol1:
        if st.button("Save", use_container_width=True):
            if engine.indexed_count > 0 and load_dir:
                engine.save(load_dir)
                st.success(f"Saved {engine.indexed_count} chunks")
    with lcol2:
        if st.button("Load", use_container_width=True):
            if load_dir and engine.load(load_dir):
                st.session_state.indexed = True
                st.rerun()
            else:
                st.error("No index found")

    # Stats
    if engine.indexed_count > 0:
        st.markdown("---")
        st.markdown("### Index stats")
        counts = engine.file_type_counts
        total_files = sum(counts.values())
        st.markdown(f"**{total_files}** files / **{engine.indexed_count}** chunks")
        for ftype, count in sorted(counts.items()):
            label, css_class = TYPE_LABELS.get(ftype, (ftype, ""))
            st.markdown(f"- {label}: **{count}**")

# ── Main area ─────────────────────────────────────────────────────

st.markdown('<div class="main-header">Omnisearch</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sub-header">Semantic search across every file type.</div>',
    unsafe_allow_html=True,
)

query = st.text_input(
    "Search",
    placeholder="Describe what you're looking for...",
    label_visibility="collapsed",
)

if query and engine.indexed_count > 0:
    with st.spinner("Searching..."):
        results = engine.search(query, top_k=20)
    st.session_state.results = results

    st.markdown(f"**{len(results)}** results")
    st.markdown("---")

    for r in results:
        chunk_type = r["chunk_type"]
        label, css_class = TYPE_LABELS.get(chunk_type, (chunk_type, ""))
        score = r["score"]
        file_path = r["file_path"]
        file_name = r["file_name"]
        preview = r.get("preview", "")

        st.markdown(
            f"""<div class="result-card">
            <span class="result-score">{score:.3f}</span>
            <span class="result-type {css_class}">{label}</span>
            <strong>{file_name}</strong>
            {"(chunk " + str(r['chunk_index'] + 1) + "/" + str(r['total_chunks']) + ")" if r['total_chunks'] > 1 else ""}
            <div class="result-path">{file_path}</div>
            </div>""",
            unsafe_allow_html=True,
        )

        # Inline previews
        if chunk_type == "image" and os.path.exists(file_path):
            st.image(file_path, width=400)
        elif chunk_type == "text" and preview:
            st.code(preview, language=None)
        elif chunk_type == "pdf" and os.path.exists(file_path):
            with open(file_path, "rb") as f:
                pdf_data = base64.b64encode(f.read()).decode()
            st.markdown(
                f'<iframe src="data:application/pdf;base64,{pdf_data}" '
                f'width="100%" height="400" type="application/pdf"></iframe>',
                unsafe_allow_html=True,
            )
        elif chunk_type == "video" and os.path.exists(file_path):
            st.video(file_path)
        elif chunk_type == "audio" and os.path.exists(file_path):
            st.audio(file_path)

elif query and engine.indexed_count == 0:
    st.info("Index a directory first using the sidebar.")
elif not query and engine.indexed_count > 0:
    st.markdown("*Type a query above to search across all your indexed files.*")
else:
    st.markdown("*Point the sidebar at a directory to get started.*")
