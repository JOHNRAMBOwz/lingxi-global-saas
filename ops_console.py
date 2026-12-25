"""内部调试台。只给自己查看网关原始步骤，不给客户打开。"""

import os

import streamlit as st

from backend.ops_log import LOG_PATH, read_ops_events

st.set_page_config(page_title="内部调试台 / Internal Console", page_icon="🛠️", layout="wide")
st.title("内部调试台 / Internal Console")
st.caption("客户页面不会显示这些步骤。This console is not part of the customer page.")

expected = os.environ.get("LINGXI_OPS_CODE", "LX-OPS-2026")
code = st.text_input("内部调试码 / Internal code", type="password")
if code != expected:
    st.warning("请输入内部调试码后查看。Enter the internal code to continue.")
    st.stop()

st.success("已进入内部调试台 / Internal console unlocked")
st.caption(f"日志文件 / Log file: {LOG_PATH}")
limit = st.slider("显示条数 / Rows", min_value=20, max_value=400, value=120, step=20)
events = read_ops_events(limit)
if not events:
    st.info("还没有内部日志。No internal logs yet.")
else:
    st.json(events)
