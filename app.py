import streamlit as st
from graph import audit_graph
from samples import SAMPLES, strip_issue_comments

st.set_page_config(page_title="LangGraph Code Auditor", layout="wide")
st.title("Self-Correcting Code & PR Auditor")
st.caption("Stateful Cyclic Agent built with LangGraph, Pydantic Structured Outputs, and AST Static Analysis")

col1, col2 = st.columns([1, 1])

with col1:
    st.subheader("Input Code & Requirements")
    sample_name = st.selectbox("Choose a flawed code sample", list(SAMPLES.keys()))
    sample = SAMPLES[sample_name]
    # Keys include the sample name so the widgets reset when the selection changes
    requirements = st.text_input(
        "Target Requirements",
        value=sample["requirements"],
        key=f"req_{sample_name}",
    )
    code_input = st.text_area(
        "Python Snippet (issues are annotated with `# ISSUE:` comments; you can edit freely)",
        value=sample["code"],
        height=320,
        key=f"code_{sample_name}",
    )
    blind = st.checkbox(
        "Blind audit: hide the `# ISSUE:` comments from the agent",
        value=True,
        help="On: the agent only sees the raw code. Off: the hints are sent along with it.",
    )
    run_btn = st.button("Run Agent Audit", type="primary")

    with st.expander("View Compiled LangGraph Topology (Mermaid)"):
        st.code(audit_graph.get_graph().draw_mermaid(), language="mermaid")

with col2:
    st.subheader("Live Graph Execution Trace")
    if run_btn:
        initial_state = {
            "code": strip_issue_comments(code_input) if blind else code_input,
            "requirements": requirements,
            "static_findings": [],
            "draft_review": {},
            "critique_notes": "",
            "is_approved": False,
            "iteration": 0,
        }
        final_state = dict(initial_state)

        try:
            for step in audit_graph.stream(initial_state):
                for node_name, node_output in step.items():
                    final_state.update(node_output)
                    with st.status(f"Executed Node: `{node_name}`", expanded=True):
                        st.json(node_output)
        except Exception as e:
            st.error(f"Agent run failed: {e}")
            st.stop()

        st.divider()
        st.subheader("Final Verified Audit Report")
        draft = final_state.get("draft_review", {})

        if final_state.get("is_approved"):
            st.success(f"Approved after {final_state['iteration']} iteration(s).")
        else:
            st.warning(
                f"Not approved after {final_state['iteration']} iteration(s). "
                f"Critic notes: {final_state.get('critique_notes', '')}"
            )

        st.markdown("**Static findings**")
        for f in final_state.get("static_findings", []) or ["None"]:
            st.write(f"- {f}")
        st.markdown("**Bugs**")
        for b in draft.get("bugs", []) or ["None"]:
            st.write(f"- {b}")
        st.markdown("**Security risks**")
        for s in draft.get("security_risks", []) or ["None"]:
            st.write(f"- {s}")
        st.markdown("**Suggested patch**")
        st.code(draft.get("suggested_patch", ""), language="python")