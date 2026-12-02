"""Streamlit chat UI for the multi-model LLM router."""

from __future__ import annotations

import os
from typing import Any

import requests
import streamlit as st

DEFAULT_API_URL = os.getenv("ROUTER_API_URL", "http://127.0.0.1:8080").rstrip("/")
REQUEST_TIMEOUT = float(os.getenv("UI_REQUEST_TIMEOUT", "180"))


def check_ready(api_url: str) -> tuple[bool, str]:
    try:
        resp = requests.get(f"{api_url}/readyz", timeout=10)
        resp.raise_for_status()
        body = resp.json()
        if body.get("ready"):
            return True, "Router ready · Ollama reachable"
        return False, body.get("detail") or "Router not ready"
    except requests.RequestException as exc:
        return False, f"Cannot reach API: {exc}"


def call_chat(api_url: str, message: str, force_model: str) -> dict[str, Any]:
    resp = requests.post(
        f"{api_url}/chat",
        json={"message": message, "force_model": force_model},
        timeout=REQUEST_TIMEOUT,
    )
    if resp.status_code != 200:
        detail = resp.text[:500]
        try:
            detail = resp.json().get("detail", detail)
        except Exception:
            pass
        raise RuntimeError(f"HTTP {resp.status_code}: {detail}")
    return resp.json()


def main() -> None:
    st.set_page_config(
        page_title="Multi-Model LLM Router",
        page_icon=":robot_face:",
        layout="centered",
    )

    st.title("Multi-Model LLM Router")
    st.caption("Simple chat → **qwen3:0.6b** · Technical work → **qwen3:1.7b**")

    if "messages" not in st.session_state:
        st.session_state.messages = []

    with st.sidebar:
        st.header("Settings")
        api_url = st.text_input("Router API URL", value=DEFAULT_API_URL)
        force_model = st.selectbox(
            "Force model",
            options=["auto", "fast", "complex"],
            index=0,
            help="auto = rule-based routing; fast/complex = manual override",
        )
        if st.button("Check connection"):
            ok, msg = check_ready(api_url)
            if ok:
                st.success(msg)
            else:
                st.error(msg)

        st.divider()
        st.markdown(
            "**Local use:** run `make port-forward`, then use "
            "`http://127.0.0.1:8080`"
        )
        st.markdown(
            "**In cluster:** UI uses `http://llm-router.llm-lab.svc:8080`"
        )

        if st.button("Clear chat"):
            st.session_state.messages = []
            st.rerun()

    ok, status_msg = check_ready(api_url)
    if ok:
        st.success(status_msg)
    else:
        st.warning(status_msg)

    for entry in st.session_state.messages:
        with st.chat_message(entry["role"]):
            st.markdown(entry["content"])
            if entry.get("meta"):
                with st.expander("Routing details"):
                    st.json(entry["meta"])

    prompt = st.chat_input("Ask anything…")
    if not prompt:
        return

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Routing and generating…"):
            try:
                data = call_chat(api_url, prompt, force_model)
            except RuntimeError as exc:
                st.error(str(exc))
                return

        answer = data.get("response") or "_No text returned._"
        st.markdown(answer)

        meta = {
            "model": data.get("model"),
            "route": data.get("route"),
            "reason": data.get("reason"),
            "latency_seconds": data.get("latency_seconds"),
        }
        st.caption(
            f"`{meta['model']}` · route **{meta['route']}** · "
            f"{meta['latency_seconds']}s"
        )
        with st.expander("Routing details"):
            st.json(meta)

    st.session_state.messages.append(
        {"role": "assistant", "content": answer, "meta": meta}
    )


if __name__ == "__main__":
    main()