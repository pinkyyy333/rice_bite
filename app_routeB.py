import time
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
from datetime import datetime

import cv2
import streamlit as st
from streamlit_image_coordinates import streamlit_image_coordinates

PAGE_TITLE = "Feeding UI (Route A)"
IMAGE_PATH = "latest_frame.jpg"
SELECTED_COLOR = (0, 255, 0)     # 綠色框框
UNSELECTED_COLOR = (255, 0, 0)   # 沒被選到的框框
BOX_THICKNESS = 3
FONT_SCALE = 0.9
LOG_MAX_LINES = 20


st.set_page_config(page_title=PAGE_TITLE, layout="wide")

def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    st.session_state.log.insert(0, f"[{ts}] {msg}")

@dataclass
class BiteProposal:
    image_path: str
    # 每個detection應該會長這樣:{"label":"A", "bbox":[x1,y1,x2,y2], "name":"a fresh strawberry"}
    detections: List[Dict[str, Any]]
    default_index: int
    meta: Dict[str, Any]

# 假資料，之後要換成真實的照片，可以下一口的時候機器幫盤子換個照片嗎？
class BackendAPI:
    def get_proposal(self) -> Optional[BiteProposal]:
        img_path = IMAGE_PATH
        img = cv2.imread(img_path)
        if img is None:
            return None

        H, W = img.shape[:2]
        # 寫死的ABC框框
        detections = [
            {"label": "A", "bbox": [int(0.10*W), int(0.15*H), int(0.35*W), int(0.45*H)], "name": "a fresh strawberry"},
            {"label": "B", "bbox": [int(0.55*W), int(0.15*H), int(0.80*W), int(0.45*H)], "name": "a fresh strawberry"},
            {"label": "C", "bbox": [int(0.55*W), int(0.55*H), int(0.80*W), int(0.85*H)], "name": "a fresh strawberry"},
        ]
        return BiteProposal(
            image_path=img_path,
            detections=detections,
            default_index=0,
            meta={}
        )

    def commit_choice(self, proposal: BiteProposal, chosen_index: int) -> Dict[str, Any]:
        time.sleep(0.8)
        return {"ok": True, "message": "Feeding action completed."}

api = BackendAPI()

#紀錄目前狀態的東東
def init_state():
    ss = st.session_state
    ss.setdefault("proposal", None)
    ss.setdefault("selected_index", None)
    ss.setdefault("mode", "preview")
    ss.setdefault("log", [])
    ss.setdefault("img_key_seed", 0)
    ss.setdefault("last_click", None)

init_state()

#處理圖片的地方
def load_proposal():
    p = api.get_proposal()
    if p is None:
        st.error(f"找不到圖片：{IMAGE_PATH}")
        return
    st.session_state.proposal = p
    st.session_state.selected_index = p.default_index
    st.session_state.mode = "preview"
    st.session_state.last_click = None
    st.session_state.img_key_seed += 1

if st.session_state.proposal is None:
    load_proposal()


left, right = st.columns([0.58, 0.42])

with left:
    st.subheader("餐盤")
    p = st.session_state.proposal
    if p:
        # 讀圖片之後畫框框
        img_bgr = cv2.imread(p.image_path)
        if img_bgr is None:
            st.error(f"讀取圖片失敗：{p.image_path}")
        else:
            img = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
            vis = img.copy()

            # 畫出框框(選中的綠色)
            for i, det in enumerate(p.detections):
                x1, y1, x2, y2 = det["bbox"]
                color = SELECTED_COLOR if i == st.session_state.selected_index else UNSELECTED_COLOR
                cv2.rectangle(vis, (x1, y1), (x2, y2), color, BOX_THICKNESS)
                cv2.putText(
                    vis, det["label"],
                    (x1, max(y1-8, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    FONT_SCALE,
                    color, 2
                )

            # 標座標為紅色點點
            if st.session_state.last_click is not None and st.session_state.mode != "choose":
                cx, cy = st.session_state.last_click
                cv2.circle(vis, (cx, cy), radius=8, color=(255, 0, 0), thickness=-1)

            coords = streamlit_image_coordinates(vis, key=f"pick-{st.session_state.img_key_seed}")

            # 只有按下換一口才能點圖片
            if coords and st.session_state.mode == "choose":
                x, y = int(coords["x"]), int(coords["y"])
                st.session_state.last_click = (x, y)

                # 看點地落在哪個框框裡面
                chosen = None
                for i, det in enumerate(p.detections):
                    x1, y1, x2, y2 = det["bbox"]
                    if x1 <= x <= x2 and y1 <= y <= y2:
                        chosen = i
                        break

                if chosen is not None and chosen != st.session_state.selected_index:
                    st.session_state.selected_index = chosen
                    st.toast(f"已改選：{p.detections[chosen]['label']} (x={x}, y={y})")
                else:
                    st.toast(f"未點到可用食物 (x={x}, y={y})")

                st.session_state.mode = "preview"
                st.session_state.img_key_seed += 1
                st.rerun()

            # 提示user去點圖片
            if st.session_state.mode == "choose":
                st.info("請在左側面板點選食物。")

with right:
    st.subheader("下一口")
    p = st.session_state.proposal
    if p:
        sel_idx = st.session_state.selected_index
        current_slot = p.detections[sel_idx]["label"]
        current_name = p.detections[sel_idx].get("name", "food")
        default_slot = p.detections[p.default_index]["label"]

        st.write(f"預設（policy）：**{default_slot}** 區")
        st.write(f"目前選擇：**{current_slot}** 區（{current_name}）")

        if st.session_state.last_click is not None:
            x, y = st.session_state.last_click
            st.caption(f"目前座標：x={x}, y={y}")

        c1, c2 = st.columns(2)

        # 餵食，這邊是要跟機器配合的地方、包括案座標選擇食物、重拍照片QAQ
        with c1:
            if st.button("確認", use_container_width=True):
                with st.spinner("餵食中…"):
                    result = api.commit_choice(p, sel_idx)
                if result.get("ok"):
                    log(f"餵食：{current_name}（來自 {current_slot} 區）")
                    load_proposal()
                    st.rerun()
                else:
                    st.error(result.get("message", "餵食失敗"))

        with c2:
            if st.button("換一口", use_container_width=True):
                st.session_state.mode = "choose"
                log("使用者想更換這一口的來源區塊")

    st.divider()
    st.markdown("### 操作紀錄")
    if st.session_state.log:
        for line in st.session_state.log[:LOG_MAX_LINES]:
            st.write("• " + line)
    else:
        st.caption("尚無紀錄")
