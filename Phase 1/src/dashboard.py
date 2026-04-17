"""Streamlit dashboard for the accessibility auditor.

The layout mirrors the reference project: a left navigation rail, KPI cards,
distribution panels, stop-level analysis, grievance themes, and a report/export
section. The interface is intentionally light and uses a premium card-based
visual system.
"""

from __future__ import annotations

import logging
import sys
import tempfile
from pathlib import Path
from typing import Optional

# Fix Python path for imports when running via Streamlit.
sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd
import streamlit as st

try:
    import folium
    from streamlit_folium import st_folium

    HAS_FOLIUM = True
except Exception:  # pragma: no cover - optional dependency fallback
    folium = None
    st_folium = None
    HAS_FOLIUM = False

try:
    import plotly.express as px

    HAS_PLOTLY = True
except Exception:  # pragma: no cover - optional dependency fallback
    px = None
    HAS_PLOTLY = False

from src.pipeline import run_audit_pipeline
from src.pdf_reporter import generate_pdf_report
from src.utils import setup_logging, get_logger, format_duration


APP_TITLE = "AccessAudit"
APP_SUBTITLE = "Transit accessibility intelligence in a Streamlit shell"
NAVIGATION_PAGES = ["Dashboard", "Transit Stops", "Grievances", "Reports", "About"]
PRIORITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]


setup_logging(logging.INFO)
logger = get_logger(__name__)


st.set_page_config(
    page_title="AccessAudit | Streamlit",
    page_icon="♿",
    layout="wide",
    initial_sidebar_state="expanded",
)


def inject_styles() -> None:
    """Inject the light visual system used across the app."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Sora:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap');

        :root {
          --bg: #f0f4fa;
          --bg-accent: #e5eef9;
          --surface: rgba(255, 255, 255, 0.86);
          --surface-strong: #ffffff;
          --surface-soft: #f7faff;
          --ink: #0a1628;
          --ink-secondary: #3b4a63;
          --muted: #64748b;
          --line: #d6e2f0;
          --line-soft: #e8eef8;
          --blue: #2563eb;
          --blue-soft: #dbeafe;
          --indigo: #4f46e5;
          --teal: #0d9488;
          --critical: #ef4444;
          --high: #f97316;
          --medium: #eab308;
          --low: #22c55e;
          --shadow-sm: 0 1px 3px rgba(15, 23, 42, 0.06), 0 1px 2px rgba(15, 23, 42, 0.04);
          --shadow-md: 0 4px 16px rgba(15, 23, 42, 0.08), 0 2px 6px rgba(15, 23, 42, 0.04);
          --shadow-lg: 0 12px 36px rgba(15, 23, 42, 0.10), 0 4px 12px rgba(15, 23, 42, 0.05);
          --radius-sm: 8px;
          --radius-md: 14px;
          --radius-lg: 20px;
          --radius-xl: 28px;
        }

        html, body, [class*="css"]  {
          font-family: 'Manrope', system-ui, -apple-system, sans-serif;
        }

        .stApp {
          background:
            radial-gradient(ellipse at 12% 8%, rgba(37, 99, 235, 0.08) 0, transparent 48%),
            radial-gradient(ellipse at 88% 4%, rgba(249, 115, 22, 0.06) 0, transparent 38%),
            radial-gradient(ellipse at 40% 95%, rgba(13, 148, 136, 0.06) 0, transparent 36%),
            var(--bg);
          color: var(--ink);
        }

                /* Remove Streamlit's default top chrome bar. */
                header[data-testid="stHeader"] {
                    height: 0 !important;
                    background: transparent !important;
                }

                div[data-testid="stToolbar"],
                div[data-testid="stDecoration"],
                div[data-testid="stStatusWidget"],
                #MainMenu {
                    visibility: hidden !important;
                    height: 0 !important;
                    position: fixed !important;
                }

                /* Force readable contrast in Streamlit widgets and labels. */
                .stApp, .stApp p, .stApp li, .stApp label, .stApp span,
                .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp h6 {
                    color: var(--ink) !important;
                }

                section[data-testid="stSidebar"] * {
                    color: var(--ink) !important;
                }

                input, textarea,
                [data-baseweb="input"] input,
                [data-baseweb="textarea"] textarea,
                [data-baseweb="select"] input,
                [data-baseweb="select"] span {
                    color: var(--ink) !important;
                }

                [data-baseweb="input"] > div,
                [data-baseweb="textarea"] > div,
                [data-baseweb="select"] > div {
                    background: #ffffff !important;
                    border: 1px solid var(--line) !important;
                }

                .stRadio > div,
                .stSelectbox > div,
                .stTextInput > div,
                .stFileUploader > div {
                    color: var(--ink) !important;
                }

        .block-container {
          padding-top: 1.15rem;
          padding-bottom: 2rem;
        }

        section[data-testid="stSidebar"] {
          background: linear-gradient(180deg, #f8faff 0%, #f1f6ff 38%, #eaf2ff 100%);
          border-right: 1px solid var(--line);
        }

        section[data-testid="stSidebar"] > div {
          padding-top: 1.1rem;
        }

        .layout-shell {
          border: 1px solid var(--line);
          border-radius: 28px;
          background: rgba(255, 255, 255, 0.74);
          box-shadow: 0 24px 60px rgba(15, 23, 42, 0.10);
          padding: 1.1rem 1.1rem 1.4rem 1.1rem;
          backdrop-filter: blur(18px) saturate(1.3);
        }

        .hero-card {
          display: flex;
          align-items: flex-start;
          justify-content: space-between;
          gap: 1rem;
          border: 1px solid var(--line);
          border-radius: 24px;
          background: linear-gradient(135deg, rgba(255,255,255,0.96), rgba(244,248,255,0.95));
          box-shadow: var(--shadow-lg);
          padding: 1.2rem 1.25rem;
          margin-bottom: 1rem;
        }

        .hero-copy h1 {
          margin: 0;
          font-family: 'Sora', sans-serif;
          font-size: 2.0rem;
          letter-spacing: -0.03em;
          line-height: 1.1;
          color: var(--ink);
        }

        .hero-copy p {
          margin: 0.55rem 0 0;
          color: var(--ink-secondary);
          max-width: 68ch;
        }

        .hero-status {
          display: inline-flex;
          gap: 0.5rem;
          align-items: center;
          flex-wrap: wrap;
          margin-top: 0.85rem;
        }

        .status-chip {
          display: inline-flex;
          align-items: center;
          gap: 0.4rem;
          padding: 0.38rem 0.7rem;
          border-radius: 999px;
          border: 1px solid var(--line);
          background: #fff;
          color: var(--ink-secondary);
          font-size: 0.82rem;
          font-weight: 700;
        }

        .status-chip.emphasis {
          background: var(--blue-soft);
          color: var(--blue);
          border-color: rgba(37, 99, 235, 0.20);
        }

        .status-chip.critical {
          background: #fee2e2;
          color: var(--critical);
          border-color: rgba(239, 68, 68, 0.18);
        }

        .section-title {
          margin: 0 0 0.35rem 0;
          font-family: 'Sora', sans-serif;
          font-size: 1.02rem;
          color: var(--ink);
          letter-spacing: -0.02em;
        }

        .section-subtitle {
          margin: 0 0 1rem 0;
          color: var(--muted);
          font-size: 0.92rem;
        }

        .kpi-grid {
          display: grid;
          grid-template-columns: repeat(6, minmax(0, 1fr));
          gap: 0.85rem;
          margin-bottom: 1rem;
        }

        .kpi-card {
          border-radius: 20px;
          border: 1px solid var(--line);
          background: linear-gradient(145deg, #ffffff, #f5f9ff);
          box-shadow: var(--shadow-sm);
          padding: 0.95rem 1rem;
          min-height: 112px;
          position: relative;
          overflow: hidden;
        }

        .kpi-card::before {
          content: "";
          position: absolute;
          inset: 0 auto 0 0;
          width: 4px;
          background: var(--blue);
        }

        .kpi-label {
          color: var(--muted);
          font-size: 0.8rem;
          font-weight: 700;
          text-transform: uppercase;
          letter-spacing: 0.08em;
        }

        .kpi-value {
          margin-top: 0.55rem;
          color: var(--ink);
          font-size: 1.7rem;
          line-height: 1;
          font-weight: 800;
          font-family: 'Sora', sans-serif;
        }

        .kpi-sub {
          margin-top: 0.45rem;
          color: var(--ink-secondary);
          font-size: 0.88rem;
        }

        .tone-critical::before { background: var(--critical); }
        .tone-high::before { background: var(--high); }
        .tone-medium::before { background: var(--medium); }
        .tone-low::before { background: var(--low); }
        .tone-blue::before { background: var(--blue); }
        .tone-teal::before { background: var(--teal); }

        .panel-shell {
          border: 1px solid var(--line);
          border-radius: 22px;
          background: rgba(255,255,255,0.88);
          box-shadow: var(--shadow-md);
          padding: 1rem 1rem 0.9rem;
          height: 100%;
        }

        .panel-head {
          display: flex;
          align-items: flex-start;
          justify-content: space-between;
          gap: 0.8rem;
          margin-bottom: 0.85rem;
        }

        .panel-head h3 {
          margin: 0;
          font-family: 'Sora', sans-serif;
          font-size: 0.98rem;
          letter-spacing: -0.02em;
        }

        .panel-head span {
          color: var(--muted);
          font-size: 0.84rem;
        }

        .action-item {
          border: 1px solid var(--line-soft);
          border-radius: 16px;
          background: var(--surface-soft);
          padding: 0.8rem 0.85rem;
        }

        .action-item strong {
          display: block;
          color: var(--ink);
          margin-bottom: 0.22rem;
        }

        .action-item span {
          color: var(--muted);
          font-size: 0.88rem;
        }

        .metric-row {
          display: flex;
          justify-content: space-between;
          gap: 0.8rem;
          padding: 0.65rem 0.75rem;
          border: 1px solid var(--line-soft);
          border-radius: 14px;
          background: #fff;
          margin-bottom: 0.55rem;
        }

        .metric-row span {
          color: var(--muted);
          font-size: 0.86rem;
        }

        .metric-row strong {
          color: var(--ink);
          font-size: 0.92rem;
        }

        .mini-note {
          color: var(--muted);
          font-size: 0.85rem;
          margin-top: 0.25rem;
        }

        div[data-testid="stMetric"] {
          background: linear-gradient(145deg, #ffffff, #f6f9ff);
          border: 1px solid var(--line);
          border-radius: 18px;
          padding: 0.85rem 0.9rem;
          box-shadow: var(--shadow-sm);
        }

        div[data-testid="stMetric"] label {
          color: var(--muted) !important;
        }

        div[data-testid="stDataFrame"] {
          border: 1px solid var(--line);
          border-radius: 16px;
          overflow: hidden;
        }

        .report-grid {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 0.85rem;
        }

        .report-card {
          border: 1px solid var(--line);
          border-radius: 18px;
          background: #fff;
          padding: 1rem;
        }

        .sidebar-brand {
          border: 1px solid var(--line);
          border-radius: 18px;
          background: linear-gradient(145deg, #ffffff, #eff5ff);
          padding: 0.9rem;
          box-shadow: var(--shadow-sm);
          margin-bottom: 1rem;
        }

        .sidebar-brand h2 {
          margin: 0;
          font-family: 'Sora', sans-serif;
          font-size: 1.05rem;
        }

        .sidebar-brand p {
          margin: 0.2rem 0 0;
          color: var(--muted);
          font-size: 0.85rem;
        }

        .sidebar-divider {
          margin: 1rem 0;
          border-top: 1px solid var(--line);
        }

        .sidebar-label {
          color: var(--muted);
          font-size: 0.78rem;
          font-weight: 800;
          text-transform: uppercase;
          letter-spacing: 0.08em;
          margin: 0 0 0.4rem 0;
        }

        .sidebar-note {
          color: var(--ink-secondary);
          font-size: 0.88rem;
          line-height: 1.5;
          margin: 0.25rem 0 0;
        }

        .chart-shell {
          min-height: 320px;
        }

        .compact-table thead th {
          background: #eff4ff;
          color: var(--ink);
        }

        .compact-table tbody tr:hover {
          background: #f8fbff;
        }

        @media (max-width: 1100px) {
          .kpi-grid,
          .report-grid {
            grid-template-columns: 1fr 1fr;
          }
        }

        @media (max-width: 760px) {
          .hero-card,
          .report-grid,
          .kpi-grid {
            grid-template-columns: 1fr;
          }

          .hero-card {
            flex-direction: column;
          }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def init_state() -> None:
    """Initialize the session state used by the dashboard."""
    defaults = {
        "report": None,
        "pipeline": None,
        "scores": [],
        "active_page": "Dashboard",
        "analysis_message": None,
        "analysis_error": None,
        "temp_upload_dir": None,
        "pdf_bytes": None,
        "pdf_report_id": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def render_brand_block() -> None:
    """Render the sidebar brand block."""
    st.sidebar.markdown(
        f"""
        <div class="sidebar-brand">
          <h2>{APP_TITLE}</h2>
          <p>Transit Accessibility</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_status_chips(report) -> None:
    """Render high-level chips in the hero area."""
    chips = [
        '<span class="status-chip emphasis">Streamlit Light</span>',
        f'<span class="status-chip">{report.data_source.upper()}</span>' if report else '<span class="status-chip">DEMO READY</span>',
    ]
    if report and report.stops_by_priority.get("CRITICAL", 0) > 0:
        chips.append('<span class="status-chip critical">Critical findings present</span>')
    elif report:
        chips.append('<span class="status-chip">No critical alarms</span>')

    st.markdown('<div class="hero-status">' + "".join(chips) + '</div>', unsafe_allow_html=True)


def render_hero(report) -> None:
    """Render the main hero header."""
    summary_line = f"{APP_SUBTITLE}. Load the demo dataset or upload CSV files to begin."
    if report:
        summary_line = (
            f"Report {report.report_id} covers {report.total_stops_audited} stops, "
            f"{report.total_grievances_analyzed} grievances, and {report.coverage_percent:.1f}% coverage."
        )

    st.markdown(
        f"""
        <div class="hero-card">
          <div class="hero-copy">
            <h1>Accessibility Dashboard</h1>
            <p>{summary_line}</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    render_status_chips(report)


def make_metric_cards(report) -> None:
    """Render the KPI row at the top of the dashboard."""
    if report:
        cards = [
            ("tone-blue", "Total Stops", f"{report.total_stops_audited}", "Audited transit nodes"),
            ("tone-critical", "Critical Gaps", f"{report.stops_by_priority.get('CRITICAL', 0)}", "Need immediate action"),
            ("tone-high", "High Priority", f"{report.stops_by_priority.get('HIGH', 0)}", "Escalation tier"),
            ("tone-medium", "Average Gap", f"{report.avg_gap_score:.1f}", "/ 100 network score"),
            ("tone-teal", "Coverage", f"{report.coverage_percent:.1f}%", "Network analyzed"),
            ("tone-low", "Report Time", format_duration(report.generation_time_seconds), "Pipeline runtime"),
        ]
    else:
        cards = [
            ("tone-blue", "Total Stops", "--", "Run demo or upload data"),
            ("tone-critical", "Critical Gaps", "--", "Will appear after analysis"),
            ("tone-high", "High Priority", "--", "Will appear after analysis"),
            ("tone-medium", "Average Gap", "--", "Will appear after analysis"),
            ("tone-teal", "Coverage", "--", "Will appear after analysis"),
            ("tone-low", "Report Time", "--", "Will appear after analysis"),
        ]

    columns = st.columns(6)
    for column, (tone_class, label, value, sublabel) in zip(columns, cards):
        with column:
            st.markdown(
                f"""
                <div class="kpi-card {tone_class}">
                  <div class="kpi-label">{label}</div>
                  <div class="kpi-value">{value}</div>
                  <div class="kpi-sub">{sublabel}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def prepare_uploaded_file(uploaded_file, destination_dir: Path, target_name: str) -> Optional[Path]:
    """Persist an uploaded file to a temporary directory and return the path."""
    if uploaded_file is None:
        return None

    target_path = destination_dir / target_name
    with target_path.open("wb") as output_file:
        output_file.write(uploaded_file.getbuffer())
    return target_path


def normalize_optional_file_path(path_value: Optional[Path]) -> Optional[str]:
    """Convert a path to string only when it exists."""
    if path_value is None:
        return None
    return str(path_value)


def format_remediation_cost(cost_value) -> str:
    """Normalize remediation cost values for safe UI display."""
    if cost_value is None:
        return "N/A"

    # Handle pandas/numpy NaN safely.
    try:
        if pd.isna(cost_value):
            return "N/A"
    except Exception:
        pass

    normalized = str(cost_value).strip()
    if not normalized or normalized.lower() in {"nan", "none", "null"}:
        return "N/A"

    return normalized


def run_analysis(
    city_name: str,
    use_mock: bool,
    clustering_method: str,
    stops_file,
    grievances_file,
    ground_truth_file,
) -> None:
    """Run the core pipeline and cache the outputs in session state."""
    temp_root = Path(tempfile.mkdtemp(prefix="accessaudit_"))
    st.session_state.temp_upload_dir = temp_root

    stops_path = None
    grievances_path = None
    ground_truth_path = None

    if not use_mock:
        stops_path = prepare_uploaded_file(stops_file, temp_root, "stops.csv")
        grievances_path = prepare_uploaded_file(grievances_file, temp_root, "grievances.csv")
        ground_truth_path = prepare_uploaded_file(ground_truth_file, temp_root, "ground_truth.csv")

        if stops_path is None or grievances_path is None:
            st.warning("Upload both stops and grievances CSV files, or switch to the demo dataset.")
            return

    with st.spinner("Running accessibility audit..."):
        report, pipeline = run_audit_pipeline(
            city_name=city_name,
            stops_source=normalize_optional_file_path(stops_path),
            grievances_source=normalize_optional_file_path(grievances_path),
            ground_truth_source=normalize_optional_file_path(ground_truth_path),
            use_mock=use_mock,
            clustering_method=clustering_method,
        )

    st.session_state.report = report
    st.session_state.pipeline = pipeline
    st.session_state.scores = pipeline.scores
    st.session_state.pdf_bytes = None
    st.session_state.pdf_report_id = None
    st.session_state.analysis_message = f"Analysis complete. Report {report.report_id} is ready."
    st.session_state.analysis_error = None


def render_sidebar() -> None:
    """Render the control sidebar and handle run actions."""
    render_brand_block()

    st.sidebar.markdown('<div class="sidebar-divider"></div>', unsafe_allow_html=True)

    st.sidebar.markdown('<div class="sidebar-label">Navigation</div>', unsafe_allow_html=True)
    st.session_state.active_page = st.sidebar.radio(
        "Select view",
        NAVIGATION_PAGES,
        index=NAVIGATION_PAGES.index(st.session_state.active_page),
        label_visibility="collapsed",
    )

    st.sidebar.markdown('<div class="sidebar-divider"></div>', unsafe_allow_html=True)
    st.sidebar.markdown('<div class="sidebar-label">Analysis Inputs</div>', unsafe_allow_html=True)

    city_name = st.sidebar.text_input("City Name", value="Sample City", help="City label used in the report.")
    data_source = st.sidebar.radio(
        "Data Source",
        ["Demo / Synthetic", "Upload CSV Files"],
        index=0,
        help="Use the bundled mock dataset or upload custom CSVs.",
    )
    use_mock = data_source == "Demo / Synthetic"

    clustering_method = st.sidebar.selectbox(
        "Clustering Method",
        ["tfidf", "embedding"],
        index=0,
        help="TF-IDF is lighter; embeddings are richer when installed.",
    )

    stops_file = None
    grievances_file = None
    ground_truth_file = None

    if not use_mock:
        stops_file = st.sidebar.file_uploader("Stops CSV", type=["csv"], key="stops_upload")
        grievances_file = st.sidebar.file_uploader("Grievances CSV", type=["csv"], key="grievances_upload")
        ground_truth_file = st.sidebar.file_uploader("Ground Truth CSV", type=["csv"], key="ground_truth_upload")

    st.sidebar.markdown('<div class="sidebar-divider"></div>', unsafe_allow_html=True)
    action_left, action_right = st.sidebar.columns(2)
    with action_left:
        load_demo_clicked = st.button("Load Demo", use_container_width=True)
    with action_right:
        run_clicked = st.button("Run Analysis", type="primary", use_container_width=True)

    if load_demo_clicked:
        try:
            run_analysis(
                city_name=city_name,
                use_mock=True,
                clustering_method=clustering_method,
                stops_file=None,
                grievances_file=None,
                ground_truth_file=None,
            )
            st.sidebar.success("Demo dataset loaded.")
            st.rerun()
        except Exception as exc:
            st.session_state.analysis_error = str(exc)
            logger.exception("Demo analysis failed")

    if run_clicked:
        try:
            run_analysis(
                city_name=city_name,
                use_mock=use_mock,
                clustering_method=clustering_method,
                stops_file=stops_file,
                grievances_file=grievances_file,
                ground_truth_file=ground_truth_file,
            )
            st.sidebar.success("Analysis complete.")
            st.rerun()
        except Exception as exc:
            st.session_state.analysis_error = str(exc)
            st.sidebar.error("Analysis failed.")
            logger.exception("Pipeline error")

    st.sidebar.markdown('<div class="sidebar-divider"></div>', unsafe_allow_html=True)

    report = st.session_state.get("report")
    if report:
        st.sidebar.markdown('<div class="sidebar-label">Latest Report</div>', unsafe_allow_html=True)
        st.sidebar.markdown(
            f"""
            <p class="sidebar-note">
            <strong>{report.report_id}</strong><br/>
            {report.total_stops_audited} stops, {report.total_grievances_analyzed} grievances,<br/>
            {report.coverage_percent:.1f}% coverage
            </p>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.sidebar.markdown(
            '<p class="sidebar-note">Use the demo dataset for an immediate walkthrough, or upload CSV files for your own audit.</p>',
            unsafe_allow_html=True,
        )


def report_to_frame(report) -> pd.DataFrame:
    """Convert priority distribution into a compact dataframe."""
    return pd.DataFrame(
        [
            {"Priority": level, "Count": report.stops_by_priority.get(level, 0)}
            for level in PRIORITY_ORDER
        ]
    )


def render_distribution_chart(report) -> None:
    """Render the priority distribution chart."""
    priority_frame = report_to_frame(report)
    if HAS_PLOTLY:
        figure = px.bar(
            priority_frame,
            x="Priority",
            y="Count",
            color="Priority",
            color_discrete_map={
                "CRITICAL": "#ef4444",
                "HIGH": "#f97316",
                "MEDIUM": "#eab308",
                "LOW": "#22c55e",
            },
            text_auto=True,
        )
        figure.update_layout(
            title=None,
            height=320,
            margin=dict(l=0, r=0, t=10, b=0),
            showlegend=False,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(figure, use_container_width=True)
    else:
        st.bar_chart(priority_frame.set_index("Priority"))


def render_gap_histogram(scores) -> None:
    """Render the gap score distribution chart."""
    gap_scores = [score.gap_score for score in scores]
    if not gap_scores:
        st.info("No scores available yet.")
        return

    if HAS_PLOTLY:
        histogram = px.histogram(x=gap_scores, nbins=18, labels={"x": "Gap Score", "y": "Stops"})
        histogram.update_layout(
            height=300,
            margin=dict(l=0, r=0, t=10, b=0),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(histogram, use_container_width=True)
    else:
        st.bar_chart(pd.DataFrame({"gap_score": gap_scores}))


def render_folium_map(scores) -> None:
    """Render the stop map or a graceful fallback when folium is unavailable."""
    if not scores:
        st.info("Run an analysis to populate the map.")
        return

    if not HAS_FOLIUM:
        st.warning("Map rendering requires folium and streamlit-folium in the current environment.")
        return

    center_latitude = sum(score.latitude for score in scores) / len(scores)
    center_longitude = sum(score.longitude for score in scores) / len(scores)

    map_object = folium.Map(location=[center_latitude, center_longitude], zoom_start=12, tiles="OpenStreetMap")
    color_map = {"CRITICAL": "red", "HIGH": "orange", "MEDIUM": "yellow", "LOW": "green"}

    for score in scores:
        marker_color = color_map.get(score.priority_level.value, "blue")
        popup_html = f"""
        <b>{score.stop_name}</b><br/>
        Gap Score: {score.gap_score:.1f}/100<br/>
        Priority: {score.priority_level.value}<br/>
        Grievances: {score.grievance_count}<br/>
        Top Issues: {', '.join(score.top_themes[:2]) if score.top_themes else 'N/A'}
        """
        folium.CircleMarker(
            location=[score.latitude, score.longitude],
            radius=7,
            popup=folium.Popup(popup_html, max_width=320),
            color=marker_color,
            fill=True,
            fillColor=marker_color,
            fillOpacity=0.8,
            weight=2,
        ).add_to(map_object)

    st_folium(map_object, width=None, height=510)


def render_dashboard_view(report, scores) -> None:
    """Render the main dashboard view."""
    render_hero(report)
    make_metric_cards(report)

    if report is None:
        st.markdown(
            """
            <div class="layout-shell">
              <div class="report-card">
                <h3 class="section-title">Start Here</h3>
                <p class="section-subtitle">Load the demo dataset for a one-click walkthrough or upload your own CSV files from the sidebar.</p>
                <div class="report-grid">
                  <div class="action-item"><strong>1. Load data</strong><span>Demo or custom CSV files</span></div>
                  <div class="action-item"><strong>2. Run analysis</strong><span>Clustering, scoring, and report generation</span></div>
                  <div class="action-item"><strong>3. Inspect hotspots</strong><span>Stops, map, grievance themes, export</span></div>
                  <div class="action-item"><strong>4. Download report</strong><span>PDF summary with recommendations</span></div>
                </div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    st.markdown('<div class="layout-shell">', unsafe_allow_html=True)
    left_column, center_column, right_column = st.columns([1.05, 1.9, 1.05])

    with left_column:
        st.markdown(
            '<div class="panel-shell chart-shell"><div class="panel-head"><h3>Distribution Snapshot</h3><span>Priority mix</span></div></div>',
            unsafe_allow_html=True,
        )
        render_distribution_chart(report)

    with center_column:
        st.markdown(
            '<div class="panel-shell chart-shell"><div class="panel-head"><h3>Network Map Overview</h3><span>Spatial gap view</span></div></div>',
            unsafe_allow_html=True,
        )
        render_folium_map(scores)

    with right_column:
        st.markdown(
            '<div class="panel-shell chart-shell"><div class="panel-head"><h3>Top Risk Stops</h3><span>Immediate focus</span></div></div>',
            unsafe_allow_html=True,
        )
        for index, score in enumerate(report.top_priority_stops[:6], 1):
            st.markdown(
                f"""
                <div class="metric-row">
                  <span>#{index} {score.stop_name}</span>
                  <strong>{score.priority_level.value}</strong>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown('</div>', unsafe_allow_html=True)

    lower_left, lower_right = st.columns([1.35, 1.0])
    with lower_left:
        with st.container(border=True):
            st.markdown('<h3 class="section-title">Suggested Actions</h3>', unsafe_allow_html=True)
            st.markdown('<p class="section-subtitle">Auto-generated interventions for the highest-priority stops.</p>', unsafe_allow_html=True)
            for index, score in enumerate(report.top_priority_stops[:5], 1):
                improvement_hint = []
                if score.gap_score >= 80:
                    improvement_hint.append("Immediate structural remediation")
                if score.grievance_count > 8:
                    improvement_hint.append("High complaint pressure")
                if not improvement_hint:
                    improvement_hint.append("Routine accessibility inspection")

                st.markdown(
                    f"""
                    <div class="action-item">
                      <strong>{index}. {score.stop_name}</strong>
                      <span>{'; '.join(improvement_hint)} • Gap {score.gap_score:.1f}/100</span>
                    </div>
                    <div style="height: 0.45rem"></div>
                    """,
                    unsafe_allow_html=True,
                )

    with lower_right:
        with st.container(border=True):
            st.markdown('<h3 class="section-title">Key Findings</h3>', unsafe_allow_html=True)
            st.markdown('<p class="section-subtitle">Summary from the generated report.</p>', unsafe_allow_html=True)
            for finding in report.key_findings:
                st.markdown(f"- {finding}")
            if report.evaluation_metrics:
                st.markdown('<div style="height: 0.5rem"></div>', unsafe_allow_html=True)
                st.markdown('<h3 class="section-title">Evaluation</h3>', unsafe_allow_html=True)
                st.markdown(
                    f"Precision {report.evaluation_metrics.get('precision', 0):.3f} · "
                    f"Recall {report.evaluation_metrics.get('recall', 0):.3f} · "
                    f"F1 {report.evaluation_metrics.get('f1_score', 0):.3f}"
                )


def render_stops_view(scores) -> None:
    """Render the stop detail analysis page."""
    st.markdown('<div class="layout-shell">', unsafe_allow_html=True)
    st.markdown('<h3 class="section-title">Transit Stops</h3>', unsafe_allow_html=True)
    st.markdown('<p class="section-subtitle">Filter the stop list, inspect a selected location, and review remediation cues.</p>', unsafe_allow_html=True)

    if not scores:
        st.info("Run an analysis first to populate stop-level results.")
        st.markdown('</div>', unsafe_allow_html=True)
        return

    filter_columns = st.columns([1, 1, 1])
    with filter_columns[0]:
        priority_filter = st.multiselect("Priority", PRIORITY_ORDER, default=["CRITICAL", "HIGH"])
    with filter_columns[1]:
        minimum_score = st.slider("Min Gap Score", 0.0, 100.0, 0.0)
        maximum_score = st.slider("Max Gap Score", 0.0, 100.0, 100.0)
    with filter_columns[2]:
        search_term = st.text_input("Search stop name")

    filtered_scores = [
        score
        for score in scores
        if score.priority_level.value in priority_filter
        and minimum_score <= score.gap_score <= maximum_score
        and (not search_term or search_term.lower() in score.stop_name.lower())
    ]

    display_frame = pd.DataFrame(
        [
            {
                "Stop Name": score.stop_name,
                "Gap Score": f"{score.gap_score:.1f}",
                "Priority": score.priority_level.value,
                "Grievances": score.grievance_count,
                "Top Issues": ", ".join(score.top_themes[:2]) if score.top_themes else "N/A",
                "Cost": format_remediation_cost(score.remediation_cost_estimate),
            }
            for score in filtered_scores
        ]
    )

    st.dataframe(display_frame, use_container_width=True, hide_index=True)

    if filtered_scores:
        selected_stop_name = st.selectbox("Select a stop", [score.stop_name for score in filtered_scores])
        selected_stop = next(score for score in filtered_scores if score.stop_name == selected_stop_name)

        details_left, details_right, details_extra = st.columns(3)
        with details_left:
            st.metric("Gap Score", f"{selected_stop.gap_score:.1f}/100")
            st.metric("Priority", selected_stop.priority_level.value)
        with details_right:
            st.metric("Grievances", selected_stop.grievance_count)
            st.metric("Remediation Cost", format_remediation_cost(selected_stop.remediation_cost_estimate))
        with details_extra:
            st.metric("Latitude", f"{selected_stop.latitude:.4f}")
            st.metric("Longitude", f"{selected_stop.longitude:.4f}")

        sub_left, sub_right = st.columns(2)
        with sub_left:
            st.markdown('<h3 class="section-title">Top Themes</h3>', unsafe_allow_html=True)
            if selected_stop.top_themes:
                for theme in selected_stop.top_themes:
                    st.markdown(f"- {theme}")
            else:
                st.write("No grievance themes identified.")
        with sub_right:
            st.markdown('<h3 class="section-title">Recommendations</h3>', unsafe_allow_html=True)
            for recommendation in selected_stop.recommendations:
                st.markdown(f"- {recommendation}")

    st.markdown('</div>', unsafe_allow_html=True)


def render_grievances_view(report) -> None:
    """Render the grievance theme analysis page."""
    st.markdown('<div class="layout-shell">', unsafe_allow_html=True)
    st.markdown('<h3 class="section-title">Grievance Themes</h3>', unsafe_allow_html=True)
    st.markdown('<p class="section-subtitle">Cluster output and keyword summaries for complaint review.</p>', unsafe_allow_html=True)

    if not report:
        st.info("Run an analysis first to view grievance clusters.")
        st.markdown('</div>', unsafe_allow_html=True)
        return

    clusters = sorted(report.grievance_themes, key=lambda cluster: cluster.count, reverse=True)
    theme_frame = pd.DataFrame(
        [
            {
                "Theme": cluster.theme,
                "Count": cluster.count,
                "Top Keywords": ", ".join(cluster.top_keywords[:5]) if cluster.top_keywords else "N/A",
                "Coherence": f"{cluster.silhouette_score:.2f}" if cluster.silhouette_score is not None else "N/A",
            }
            for cluster in clusters
        ]
    )

    if HAS_PLOTLY and not theme_frame.empty:
        theme_chart = px.bar(theme_frame.head(10), x="Theme", y="Count", text_auto=True)
        theme_chart.update_layout(
            height=320,
            margin=dict(l=0, r=0, t=10, b=0),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(theme_chart, use_container_width=True)

    st.dataframe(theme_frame, use_container_width=True, hide_index=True)

    if report.evaluation_metrics:
        left_metric, middle_metric, right_metric = st.columns(3)
        with left_metric:
            st.metric("Precision", f"{report.evaluation_metrics.get('precision', 0):.4f}")
        with middle_metric:
            st.metric("Recall", f"{report.evaluation_metrics.get('recall', 0):.4f}")
        with right_metric:
            st.metric("F1 Score", f"{report.evaluation_metrics.get('f1_score', 0):.4f}")

    st.markdown('</div>', unsafe_allow_html=True)


def render_reports_view(report) -> None:
    """Render the PDF export and report summary page."""
    st.markdown('<div class="layout-shell">', unsafe_allow_html=True)
    st.markdown('<h3 class="section-title">Reports</h3>', unsafe_allow_html=True)
    st.markdown('<p class="section-subtitle">Review the generated audit and export a PDF summary.</p>', unsafe_allow_html=True)

    if not report:
        st.info("Run an analysis first to generate a report.")
        st.markdown('</div>', unsafe_allow_html=True)
        return

    summary_left, summary_right = st.columns([1.2, 1])
    with summary_left:
        st.markdown(
            f"""
            <div class="report-card">
              <div class="panel-head"><h3>Report Overview</h3><span>{report.report_id}</span></div>
              <div class="metric-row"><span>City</span><strong>{report.city}</strong></div>
              <div class="metric-row"><span>Generated</span><strong>{report.generated_at.strftime('%b %d, %Y')}</strong></div>
              <div class="metric-row"><span>Data Source</span><strong>{report.data_source.upper()}</strong></div>
              <div class="metric-row"><span>Runtime</span><strong>{format_duration(report.generation_time_seconds)}</strong></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with summary_right:
        st.markdown(
            f"""
            <div class="report-card">
              <div class="panel-head"><h3>Coverage</h3><span>{report.coverage_percent:.1f}%</span></div>
              <div class="metric-row"><span>Stops audited</span><strong>{report.total_stops_audited}</strong></div>
              <div class="metric-row"><span>Grievances analyzed</span><strong>{report.total_grievances_analyzed}</strong></div>
              <div class="metric-row"><span>Average gap score</span><strong>{report.avg_gap_score:.1f}/100</strong></div>
              <div class="metric-row"><span>Critical stops</span><strong>{report.stops_by_priority.get('CRITICAL', 0)}</strong></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if report.evaluation_metrics:
        st.markdown('<div style="height: 0.8rem"></div>', unsafe_allow_html=True)
        st.markdown('<h3 class="section-title">Evaluation Metrics</h3>', unsafe_allow_html=True)
        eval_columns = st.columns(4)
        eval_columns[0].metric("Precision", f"{report.evaluation_metrics.get('precision', 0):.4f}")
        eval_columns[1].metric("Recall", f"{report.evaluation_metrics.get('recall', 0):.4f}")
        eval_columns[2].metric("F1 Score", f"{report.evaluation_metrics.get('f1_score', 0):.4f}")
        eval_columns[3].metric("Evaluated Stops", f"{int(report.evaluation_metrics.get('evaluated_stops', 0))}")

    generate_col, download_col = st.columns([1, 1])
    with generate_col:
        generate_clicked = st.button("Generate PDF", type="primary", use_container_width=True)

    if generate_clicked:
        try:
            st.session_state.pdf_bytes = generate_pdf_report(report)
            st.session_state.pdf_report_id = report.report_id
            st.success("PDF generated. Use the download button to save it.")
        except Exception as exc:
            st.error(f"Failed to generate PDF: {exc}")

    with download_col:
        can_download = (
            st.session_state.pdf_bytes is not None
            and st.session_state.pdf_report_id == report.report_id
        )
        st.download_button(
            label="Download PDF",
            data=st.session_state.pdf_bytes if can_download else b"",
            file_name=f"{report.report_id}.pdf",
            mime="application/pdf",
            disabled=not can_download,
            use_container_width=True,
        )

    st.markdown('</div>', unsafe_allow_html=True)


def render_about_view() -> None:
    """Render the explanatory page."""
    st.markdown('<div class="layout-shell">', unsafe_allow_html=True)
    st.markdown('<h3 class="section-title">About</h3>', unsafe_allow_html=True)
    st.markdown(
        """
        <p class="section-subtitle">
        This Streamlit rewrite keeps the pipeline intact while translating the reference app's polished light design
        into a single Python dashboard.
        </p>
        """,
        unsafe_allow_html=True,
    )

    about_left, about_right = st.columns(2)
    with about_left:
        st.markdown(
            """
            <div class="report-card">
              <div class="panel-head"><h3>Core Flow</h3><span>Same backend pipeline</span></div>
              <p class="mini-note">Data loading, grievance clustering, stop scoring, and report generation are all preserved.</p>
              <div class="action-item"><strong>Demo mode</strong><span>Runs against bundled synthetic data</span></div>
              <div style="height: 0.45rem"></div>
              <div class="action-item"><strong>CSV mode</strong><span>Accepts stops, grievances, and optional ground truth files</span></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with about_right:
        st.markdown(
            """
            <div class="report-card">
              <div class="panel-head"><h3>Reference Alignment</h3><span>Final project parity</span></div>
              <p class="mini-note">The sidebar-first layout, card grids, top risk lists, map view, theme analysis, and export flow are modeled after the final project's dashboard structure.</p>
              <p class="mini-note">The palette is intentionally light, with glassy surfaces and strong accent colors instead of a dark-mode default.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('</div>', unsafe_allow_html=True)


def render_active_page() -> None:
    """Render the selected page."""
    report = st.session_state.get("report")
    scores = st.session_state.get("scores") or []

    if st.session_state.analysis_error:
        st.error(st.session_state.analysis_error)

    if st.session_state.analysis_message:
        st.success(st.session_state.analysis_message)

    if st.session_state.active_page == "Dashboard":
        render_dashboard_view(report, scores)
    elif st.session_state.active_page == "Transit Stops":
        render_stops_view(scores)
    elif st.session_state.active_page == "Grievances":
        render_grievances_view(report)
    elif st.session_state.active_page == "Reports":
        render_reports_view(report)
    else:
        render_about_view()


def main() -> None:
    """Entry point for the Streamlit dashboard."""
    init_state()
    inject_styles()
    render_sidebar()
    render_active_page()


if __name__ == "__main__":
    main()