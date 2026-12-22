"""Streamlit page renderers and user-scoped persistence helpers."""

from __future__ import annotations

import html
import logging
from pathlib import Path
import tempfile

import networkx as nx
import plotly.graph_objects as go
import streamlit as st

from nexora_career_navigator.agents.resume_analyzer import extract_text
from nexora_career_navigator.agents.roadmap import refresh_roadmap_youtube_links
from nexora_career_navigator.api.client import CareerAPIClient
from nexora_career_navigator.core.branding import (
    ACCENT_BLUE, EDGE, LIGHT_SLATE, LOGO_SVG, NEUTRAL,
    TAGLINE, TEAM_NAME, TEXT, WARNING,
)
from nexora_career_navigator.core.skill_graph import SkillGraph
from nexora_career_navigator.core.schemas import (
    InterviewSubmissionInput, Job, Roadmap, StudentState,
)

logger = logging.getLogger(__name__)


def load_state(api_client: CareerAPIClient) -> StudentState:
    """Load career state from the authenticated FastAPI backend."""
    return api_client.load_state()


def save_state(api_client: CareerAPIClient, state: StudentState) -> StudentState:
    """Persist the complete state through FastAPI and return the validated result."""
    return api_client.save_state(state)


def roadmap_markdown(roadmap: Roadmap) -> str:
    """Serialize a personalized roadmap for download."""
    lines = [f"# Learning Roadmap: {roadmap.target_job}", "",
             f"**Timeline:** {roadmap.deadline_weeks} weeks · **Time:** {roadmap.weekly_hours} hours/week", ""]
    for phase in roadmap.phases:
        lines.extend([
            f"## Week {phase.week}: {phase.title}",
            f"- **Skills:** {', '.join(phase.skills)}",
            f"- **Milestone:** {phase.milestone}",
            f"- **Mini project:** {phase.mini_project}",
            "- **Free resources:** " + "; ".join(phase.free_resources),
            f"- **Complete:** {'Yes' if phase.completed else 'No'}", "",
        ])
    lines.append(f"Built by {TEAM_NAME}")
    return "\n".join(lines)


def _render_job_matches(state: StudentState) -> None:
    st.subheader("Your career matches")
    st.caption("Ranked by readiness, then reviewed for realism and market fit.")
    if not state.recommendations:
        st.info("Analyze a resume to generate reviewed job matches.")
    for recommendation in state.recommendations:
        with st.container(border=True):
            title_column, score_column = st.columns([4, 1])
            title_column.markdown(f"### {recommendation.job.title}")
            title_column.caption(
                f"{recommendation.job.category} · "
                f"{recommendation.job.seniority.title()} · "
                f"{recommendation.job.demand:.0%} demand signal"
            )
            score_column.metric("Readiness", f"{recommendation.readiness.final_score:.0f}/100")
            st.progress(int(recommendation.readiness.final_score))
            reason_column, gap_column = st.columns(2)
            with reason_column:
                st.markdown("**Why it fits**")
                for reason in recommendation.why_this_job:
                    st.markdown(f"- {reason}")
            with gap_column:
                st.markdown("**Next skills to build**")
                if recommendation.missing_skills:
                    st.markdown(" · ".join(
                        f"`{html.escape(skill)}`"
                        for skill in recommendation.missing_skills[:5]
                    ))
                else:
                    st.success("Your profile covers the core requirements.")
            with st.expander("See transparent score breakdown and critic review"):
                cols = st.columns(3)
                cols[0].metric("Skill match", f"{recommendation.readiness.skill_match:.0f}%")
                cols[1].metric("Evidence strength", f"{recommendation.readiness.evidence_strength:.0f}%")
                cols[2].metric("Project / experience", f"{recommendation.readiness.project_experience_fit:.0f}%")
                st.markdown("**Critic Agent**")
                for note in recommendation.critic_notes:
                    st.markdown(f"- {note}")


def _show_skill_graph(state: StudentState, api_client: CareerAPIClient) -> None:
    if not state.recommendations:
        st.info("Upload a resume to build your skill graph and job matches.")
        return
    job = st.selectbox(
        "Target job",
        [item.job for item in state.recommendations],
        format_func=lambda item: item.title,
        key="gap_target",
    )
    gaps = api_client.skill_gaps(state.profile, job)
    st.caption("Ranked by unlock value: how many roles list each missing skill.")
    if not gaps.missing_skills:
        st.success("Your profile covers the listed skills for this role.")
        return
    top_gaps = st.columns(min(3, len(gaps.missing_skills)))
    for column, gap in zip(top_gaps, gaps.missing_skills[:3]):
        with column:
            st.metric(gap.skill, f"{gap.unlock_value} roles unlocked")
            st.caption("Prerequisites: " + (", ".join(gap.prerequisites) or "None"))
    if len(gaps.missing_skills) > 3:
        with st.expander(f"See all {len(gaps.missing_skills)} ranked skill gaps"):
            for index, gap in enumerate(gaps.missing_skills, start=1):
                st.markdown(
                    f"{index}. **{gap.skill}** · unlocks {gap.unlock_value} roles · "
                    f"prerequisites: {', '.join(gap.prerequisites) or 'none'}"
                )
    target_skills = set(job.required_skills)
    missing = {item.skill for item in gaps.missing_skills}
    known = {item.name for item in state.profile.skills}
    graph_data = SkillGraph.from_file().prerequisites
    graph = nx.DiGraph()
    for skill in target_skills:
        graph.add_node(skill)
        for prereq in graph_data.get(skill.casefold(), []):
            pretty = next((name for name in graph_data if name.casefold() == prereq), prereq)
            graph.add_edge(pretty, skill)
            graph.add_node(pretty)
    if not graph.nodes:
        return
    positions = nx.spring_layout(graph, seed=13)
    edge_x, edge_y = [], []
    for start, end in graph.edges:
        edge_x.extend([positions[start][0], positions[end][0], None])
        edge_y.extend([positions[start][1], positions[end][1], None])
    node_x, node_y, labels, colors = [], [], [], []
    for node in graph.nodes:
        node_x.append(positions[node][0])
        node_y.append(positions[node][1])
        labels.append(node)
        colors.append(ACCENT_BLUE if node.casefold() in {item.casefold() for item in known}
                      else WARNING if node in missing else NEUTRAL)
    figure = go.Figure()
    figure.add_trace(go.Scatter(x=edge_x, y=edge_y, mode="lines", line={"color": EDGE, "width": 1}, hoverinfo="none"))
    figure.add_trace(go.Scatter(
        x=node_x, y=node_y, mode="markers+text", text=labels, textposition="bottom center",
        marker={"size": 20, "color": colors, "line": {"color": TEXT, "width": 1}},
        hovertext=[f"{label}: {'gap' if label in missing else 'in profile' if label.casefold() in {item.casefold() for item in known} else 'prerequisite'}" for label in labels],
        hoverinfo="text",
    ))
    figure.update_layout(
        showlegend=False, height=440, margin={"l": 10, "r": 10, "t": 20, "b": 60},
        paper_bgcolor=LIGHT_SLATE, plot_bgcolor=LIGHT_SLATE, xaxis={"visible": False}, yaxis={"visible": False},
    )
    st.plotly_chart(figure, use_container_width=True)


def render_app(state: StudentState, api_client: CareerAPIClient, username: str) -> None:
    """Render the authenticated five-tab workspace and private trace panel."""
    with st.sidebar:
        st.markdown(LOGO_SVG, unsafe_allow_html=True)
        initials = "".join(part[0] for part in username.strip().split() if part)[:2].upper()
        st.markdown(
            f"""
            <div class="nexora-user-card">
              <div class="nexora-user-avatar">{html.escape(initials or "S")}</div>
              <div>
                <div class="nexora-user-label">STUDENT PROFILE</div>
                <div class="nexora-user-name">{html.escape(username)}</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Logout", use_container_width=True):
            st.session_state.clear()
            st.rerun()
        with st.expander("Profile overview"):
            st.caption(state.profile.source_name or "Resume not uploaded")
            st.write(f"Skills identified: **{len(state.profile.skills)}**")
            st.write(f"Projects: **{len(state.profile.projects)}**")
            st.write(f"Experience entries: **{len(state.profile.experience)}**")
        with st.expander("Agent Trace", expanded=False):
            if not state.trace:
                st.caption("No agent handoffs yet.")
            for entry in state.trace:
                st.markdown(f"**{entry.agent}** · {entry.latency_ms:.1f} ms · {entry.status}")
                st.caption(f"Input: {entry.input_summary}")
                st.caption(f"Output: {entry.output_summary}")

    st.markdown(
        f"""
        <div style="display:flex;align-items:center;gap:1.15rem;padding:.2rem 0 1.1rem">
          {LOGO_SVG}
          <div>
            <div style="font-size:1.8rem;font-weight:750;letter-spacing:-.04em;color:{ACCENT_BLUE}">AI Career Navigator</div>
            <div style="font-size:.92rem;color:#9BA8C2">{TAGLINE} · Built by {TEAM_NAME}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    profile_count = sum(skill.status == "verified" for skill in state.profile.skills)
    roadmap_done = sum(phase.completed for phase in state.roadmap.phases) if state.roadmap else 0
    roadmap_total = len(state.roadmap.phases) if state.roadmap else 0
    summary = st.columns(3)
    summary[0].metric("Evidence-backed skills", profile_count)
    summary[1].metric("Reviewed job matches", len(state.recommendations))
    summary[2].metric(
        "Roadmap progress",
        f"{roadmap_done}/{roadmap_total}" if roadmap_total else "Not started",
    )
    upload_tab, matches_tab, gaps_tab, roadmap_tab, interview_tab = st.tabs(
        ["Upload Resume", "Job Matches", "Skill Gaps", "Roadmap", "Mock Interview"]
    )

    with upload_tab:
        st.subheader("Build your career profile")
        st.caption("Upload a resume to extract skills with their supporting evidence.")
        resume_file = st.file_uploader("Upload PDF, DOCX, or TXT resume", type=["pdf", "docx", "txt"])
        if resume_file and st.button("Analyze resume", type="primary"):
            suffix = Path(resume_file.name).suffix.casefold()
            temporary_handle = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
            temporary = Path(temporary_handle.name)
            temporary_handle.close()
            try:
                temporary.write_bytes(resume_file.getvalue())
                profile = api_client.analyze_resume(
                    extract_text(temporary), resume_file.name
                )
                state = api_client.recommend(profile)
                state = save_state(api_client, state)
                st.session_state.career_state = state
                st.success("Resume analyzed. Each skill below includes its source evidence.")
            except (ValueError, OSError) as exc:
                logger.exception("Resume analysis failed.")
                st.error(f"Could not analyze this resume: {exc}")
            finally:
                if temporary.exists():
                    temporary.unlink()
        if st.button("Try the sample resume"):
            sample = (Path(__file__).parent / "data" / "sample_resume.txt").read_text(encoding="utf-8")
            profile = api_client.analyze_resume(sample, "sample_resume.txt")
            state = api_client.recommend(profile)
            state = save_state(api_client, state)
            st.session_state.career_state = state
            st.rerun()
        if state.profile.skills:
            st.markdown("---")
            st.markdown(f"**Profile source:** {html.escape(state.profile.source_name or 'Resume')}")
            profile_metrics = st.columns(4)
            profile_metrics[0].metric(
                "Evidence-backed", sum(skill.status == "verified" for skill in state.profile.skills)
            )
            profile_metrics[1].metric(
                "Unverified claims",
                sum(skill.status == "claimed, unverified" for skill in state.profile.skills),
            )
            profile_metrics[2].metric("Projects", len(state.profile.projects))
            profile_metrics[3].metric("Experience", len(state.profile.experience))
            profile_sections = [
                bool(state.profile.education),
                bool(state.profile.skills),
                bool(state.profile.projects),
                bool(state.profile.experience),
                bool(state.profile.interests),
            ]
            sections_found = sum(profile_sections)
            st.progress(
                sections_found / len(profile_sections),
                text=f"Resume profile coverage · {sections_found} of {len(profile_sections)} sections found",
            )

            with st.expander("Skills and resume evidence", expanded=True):
                skill_columns = st.columns(2)
                for index, skill in enumerate(state.profile.skills):
                    with skill_columns[index % 2].container(border=True):
                        title, confidence = st.columns([3, 1])
                        title.markdown(f"**{html.escape(skill.name)}**")
                        confidence.caption(f"{skill.confidence:.0%}")
                        if skill.evidence:
                            st.markdown(f"> {html.escape(skill.evidence)}")
                        else:
                            st.caption("Claimed, unverified — no supporting quote found.")

            profile_left, profile_right = st.columns(2)
            with profile_left:
                st.markdown("#### Education")
                if state.profile.education:
                    for education in state.profile.education:
                        st.markdown(f"- {html.escape(education)}")
                else:
                    st.caption("No education details found in the resume.")
            with profile_right:
                st.markdown("#### Interests")
                if state.profile.interests:
                    st.markdown(" · ".join(
                        f"`{html.escape(interest)}`" for interest in state.profile.interests
                    ))
                else:
                    st.caption("No interests found in the resume.")

            st.markdown("#### Projects")
            if state.profile.projects:
                project_columns = st.columns(2)
                for index, project in enumerate(state.profile.projects):
                    with project_columns[index % 2].container(border=True):
                        st.markdown(f"**{html.escape(project.name)}**")
                        if project.description:
                            st.write(html.escape(project.description))
                        if project.skills:
                            st.caption("Skills: " + " · ".join(
                                html.escape(skill) for skill in project.skills
                            ))
            else:
                st.caption("No projects found in the resume.")

            st.markdown("#### Experience")
            if state.profile.experience:
                for experience in state.profile.experience:
                    with st.container(border=True):
                        st.markdown(f"**{html.escape(experience.title)}**")
                        if experience.organization:
                            st.caption(html.escape(experience.organization))
                        if experience.description:
                            st.write(html.escape(experience.description))
            else:
                st.caption("No experience details found in the resume.")
        else:
            st.info("Upload a resume or use the sample resume to start.")

    with matches_tab:
        _render_job_matches(state)

    with gaps_tab:
        st.subheader("Skill gaps and prerequisite graph")
        _show_skill_graph(state, api_client)

    with roadmap_tab:
        st.subheader("Your learning roadmap")
        if not state.recommendations:
            st.info("Analyze a resume before creating a roadmap.")
        else:
            hours = st.slider("Hours available per week", 1, 40, state.roadmap.weekly_hours if state.roadmap else 8)
            weeks = st.slider("Deadline (weeks)", 1, 24, state.roadmap.deadline_weeks if state.roadmap else 8)
            target = st.selectbox(
                "Roadmap target",
                [item.job for item in state.recommendations],
                format_func=lambda item: item.title,
                key="roadmap_target",
            )
            if st.button("Generate / update roadmap"):
                state.roadmap = api_client.create_roadmap(
                    state.profile, target, weekly_hours=hours, deadline_weeks=weeks
                )
                state = save_state(api_client, state)
                st.session_state.career_state = state
                st.rerun()
            if state.roadmap:
                refresh_roadmap_youtube_links(state.roadmap)
                phases = state.roadmap.phases
                completed_count = sum(phase.completed for phase in phases)
                st.progress(
                    completed_count / len(phases) if phases else 0,
                    text=f"{completed_count} of {len(phases)} weeks complete",
                )
                for phase in phases:
                    with st.container(border=True):
                        title_column, check_column = st.columns([4, 1])
                        title_column.markdown(f"**Week {phase.week}** · {phase.title}")
                        phase.completed = check_column.checkbox(
                            "Complete",
                            value=phase.completed,
                            key=f"roadmap_{state.user_id}_{phase.week}",
                        )
                        st.caption(
                            f"{state.roadmap.weekly_hours} hours this week · "
                            f"Skills: {', '.join(phase.skills)}"
                        )
                        detail_columns = st.columns(2)
                        detail_columns[0].markdown(f"**Milestone**  \n{phase.milestone}")
                        detail_columns[1].markdown(f"**Mini project**  \n{phase.mini_project}")
                        with st.expander("YouTube video links", expanded=True):
                            for resource in phase.free_resources:
                                label, url = resource.rsplit("https://", 1)
                                full_url = f"https://{url}"
                                st.caption(label.rstrip(": "))
                                st.code(full_url, language=None)
                    st.caption(
                        "Use the copy button on a link, then paste it into your browser."
                    )
                state = save_state(api_client, state)
                st.session_state.career_state = state
                st.download_button(
                    "Download roadmap (Markdown)", roadmap_markdown(state.roadmap),
                    file_name="nexora-career-roadmap.md", mime="text/markdown",
                )

    with interview_tab:
        st.subheader("Adaptive mock interview")
        if not state.recommendations:
            st.info("Analyze a resume to choose an interview role.")
        else:
            target = st.selectbox(
                "Interview role",
                [item.job for item in state.recommendations],
                format_func=lambda item: item.title,
                key="interview_target",
            )
            session_key = f"interview_{state.user_id}"
            interview_session = st.session_state.get(session_key)
            if st.button("Start / restart interview"):
                question = api_client.interview_question(target, 0)
                state = save_state(api_client, state)
                st.session_state.career_state = state
                interview_session = {"job_id": target.id, "turns": [], "question": question}
                st.session_state[session_key] = interview_session
            if interview_session and interview_session["job_id"] == target.id:
                previous_turns = interview_session["turns"]
                for turn in previous_turns:
                    with st.chat_message("assistant"):
                        st.write(turn.question.prompt)
                    with st.chat_message("user"):
                        st.write(turn.answer)
                    st.caption(
                        f"Correctness {turn.evaluation.correctness:.0f} · "
                        f"Clarity {turn.evaluation.clarity:.0f} · Depth {turn.evaluation.depth:.0f}"
                    )
                if len(previous_turns) >= 5:
                    report = api_client.interview_report(target, previous_turns)
                    st.success(f"Interview complete · overall score {report.overall_score:.0f}/100")
                    st.write("Strengths:", report.strengths or ["Keep practicing with specific examples."])
                    st.write("Practice next:", report.practice_next or ["Try a more advanced scenario."])
                else:
                    question = interview_session["question"]
                    with st.chat_message("assistant"):
                        st.write(f"**{question.category.title()} · {question.difficulty}**")
                        st.write(question.prompt)
                    with st.form(f"answer_form_{state.user_id}"):
                        answer = st.text_area("Your answer", height=120)
                        submitted = st.form_submit_button("Submit answer", type="primary")
                    if submitted:
                        submission = api_client.submit_interview_answer(
                            InterviewSubmissionInput(
                                state=state,
                                job=target,
                                question=question,
                                answer=answer,
                                previous_turns=previous_turns,
                            )
                        )
                        report, updated = submission.report, submission.state
                        new_turns = report.turns
                        score = report.overall_score
                        next_question = api_client.interview_question(
                            target,
                            turn_number=len(new_turns),
                            previous_score=score,
                        )
                        updated = save_state(api_client, updated)
                        st.session_state.career_state = updated
                        st.session_state[session_key] = {
                            "job_id": target.id, "turns": new_turns, "question": next_question,
                        }
                        st.rerun()
            if state.interview_history:
                with st.expander("Saved interview history"):
                    for report in reversed(state.interview_history):
                        st.write(f"{report.target_job}: {report.overall_score:.0f}/100")

    st.markdown(
        f"<div style='text-align:center;color:#8f9ab3;padding:1.5rem 0'>Built by {TEAM_NAME}</div>",
        unsafe_allow_html=True,
    )
