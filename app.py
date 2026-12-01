import streamlit as st
from graph import audit_graph

st.set_page_config(page_title="LangGraph Code Auditor", layout="wide")
st.title("Self-Correcting Code & PR Auditor")
st.caption("Stateful Cyclic Agent built with LangGraph, Pydantic Structured Outputs, and AST Static Analysis")

DEFAULT_CODE = '''def fetch_user_data(user_id, query_filter):
    API_KEY = "sk-live-9988776655"
    if user_id == None:
        return eval(query_filter)
    users = ["alice", "bob"]
    return users[user_id]
'''

col1, col2 = st.columns([1, 1])

with col1:
    st.subheader("Input Code & Requirements")
    requirements = st.text_input(
        "Target Requirements",
        value="Safely fetch user by integer index without hardcoded secrets, eval, or IndexError.",
    )
    code_input = st.text_area("Python Snippet", value=DEFAULT_CODE, height=220)
    run_btn = st.button("Run Agent Audit", type="primary")

    with st.expander("View Compiled LangGraph Topology (Mermaid)"):
        st.code(audit_graph.get_graph().draw_mermaid(), language="mermaid")

with col2:
    st.subheader("Live Graph Execution Trace")
    if run_btn:
        initial_state = {
            "code": code_input,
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