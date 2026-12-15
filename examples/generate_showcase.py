#!/usr/bin/env python3
"""Generate 5 Pinterest/ADA-grade dynamic 4-card App Store screenshot showcases with real Blender 3D hardware.

- Synthesizes 20 rich native 1320x2868 mock iOS UIs (4 screens x 5 fictional apps, zero private data).
- Renders all 20 poses in ONE headless Blender Cycles (Metal GPU) batch using `screenshot_kit.blender_rig`.
- Composes 5 genuinely distinct multi-card spreads (`3d-diptych`, `kinetic-scurve`, `cinema-flightdeck`,
  `bento-popout`, `fintech-duet`) into `docs/examples/`.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from screenshot_kit.blender_rig import render_3d_device_batch
from screenshot_kit.compositor import compose_family, load_locale_font
from screenshot_kit.schema import load_project_config

OUT_DIR = ROOT / "docs/examples"
RAW_W, RAW_H = 1320, 2868


def fnt(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    f, _ = load_locale_font("ko", size, bold=bold)
    return f


def draw_status_bar(draw: ImageDraw.ImageDraw, *, dark: bool = False) -> None:
    fg = "#F8FAFC" if dark else "#111827"
    draw.text((92, 62), "9:41", font=fnt(44, True), fill=fg)
    for i in range(4):
        bh = 14 + i * 7
        bx = 1050 + i * 16
        draw.rounded_rectangle((bx, 96 - bh, bx + 10, 96), radius=3, fill=fg)
    draw.rounded_rectangle((1140, 68, 1226, 102), radius=8, outline=fg, width=4)
    draw.rounded_rectangle((1148, 76, 1216, 94), radius=4, fill=fg)


def draw_tab_bar(draw: ImageDraw.ImageDraw, tabs: list[str], active: int, *, dark: bool, accent: str) -> None:
    bg = "#141923" if dark else "#FFFFFF"
    line = "#242C3D" if dark else "#E5E7EB"
    muted = "#64748B" if dark else "#94A3B8"
    draw.rectangle((0, RAW_H - 210, RAW_W, RAW_H), fill=bg)
    draw.line((0, RAW_H - 210, RAW_W, RAW_H - 210), fill=line, width=2)
    step = RAW_W // len(tabs)
    for idx, label in enumerate(tabs):
        cx = step * idx + step // 2
        col = accent if idx == active else muted
        draw.rounded_rectangle((cx - 26, RAW_H - 178, cx + 26, RAW_H - 126), radius=14, fill=col)
        tw = draw.textlength(label, font=fnt(28, idx == active))
        draw.text((cx - tw / 2, RAW_H - 112), label, font=fnt(28, idx == active), fill=col)


# --- 1. FolioNote (4 screens: Reader, Archive, Search, Export) ---
def make_folionote_screens(base: Path) -> list[Path]:
    paths: list[Path] = []
    # 01 Reader
    im = Image.new("RGB", (RAW_W, RAW_H), "#FCFBF7")
    d = ImageDraw.Draw(im)
    draw_status_bar(d)
    d.text((76, 178), "서재  ·  읽는 중", font=fnt(34, True), fill="#C4552D")
    d.text((76, 234), "사유의 기술", font=fnt(74, True), fill="#1F1D1A")
    d.text((76, 330), "3장 · 집중의 리듬  |  68% 읽음", font=fnt(34), fill="#7A7267")
    d.line((76, 402, RAW_W - 76, 402), fill="#E9E3D8", width=3)
    d.rounded_rectangle((76, 448, RAW_W - 76, 860), radius=34, fill="#F5EDE1")
    d.rounded_rectangle((76, 448, 96, 860), radius=10, fill="#C4552D")
    d.text((130, 492), "“좋은 도구는 사용법을 설명하지 않는다.", font=fnt(44, True), fill="#26211D")
    d.text((130, 560), "열자마자 다음 행동이 보일 뿐이다.”", font=fnt(44, True), fill="#26211D")
    d.text((130, 650), "메모: 온보딩 3단계를 1화면으로 줄인 뒤", font=fnt(34), fill="#6B5E52")
    d.text((130, 704), "첫 문장 저장 시간이 절반으로 줄었다.", font=fnt(34), fill="#6B5E52")
    d.rounded_rectangle((130, 774, 340, 824), radius=25, fill="#FFFFFF")
    d.text((160, 784), "#제품설계", font=fnt(28, True), fill="#C4552D")
    y = 928
    for ln in [
        "매일 쏟아지는 글 중에서 정작 일주일 뒤에도",
        "기억나는 문장은 손에 꼽습니다. 밑줄을 그은 뒤",
        "한 줄 감상을 바로 붙여 두면 검색할 때 맥락이",
        "그대로 되살아납니다.",
        "",
        "• 폴더 대신 태그 2개로 자동 묶기",
        "• 오프라인에서도 전문 검색 0.1초 이내",
        "• Markdown과 PDF로 한 번에 내보내기",
    ]:
        d.text((84, y), ln, font=fnt(40), fill="#2C2925")
        y += 72
    draw_tab_bar(d, ["서재", "노트", "태그", "설정"], 0, dark=False, accent="#C4552D")
    p1 = base / "01-reader-raw.png"; im.save(p1, "PNG"); paths.append(p1)

    # 02 Archive
    im2 = Image.new("RGB", (RAW_W, RAW_H), "#FCFBF7")
    d2 = ImageDraw.Draw(im2)
    draw_status_bar(d2)
    d2.text((76, 178), "문장 아카이브", font=fnt(72, True), fill="#1F1D1A")
    d2.rounded_rectangle((76, 290, RAW_W - 76, 384), radius=26, fill="#F1ECE2")
    d2.text((118, 316), "검색어 또는 #태그 입력...", font=fnt(34), fill="#8D8377")
    for idx, (ct, cnt, bgc, acc) in enumerate([("제품 설계", "42 문장", "#FCECE4", "#C4552D"), ("개발 회고", "28 문장", "#EBF3EE", "#2F6F4E"), ("마케팅 카피", "19 문장", "#EDF1F8", "#2B5B9E"), ("경제 · 투자", "35 문장", "#F4EEF8", "#6D3E91")]):
        x0, y0 = 76 + (idx % 2) * 598, 438 + (idx // 2) * 340
        d2.rounded_rectangle((x0, y0, x0 + 570, y0 + 306), radius=34, fill=bgc)
        d2.rounded_rectangle((x0 + 34, y0 + 34, x0 + 186, y0 + 84), radius=24, fill="#FFFFFF")
        d2.text((x0 + 58, y0 + 44), cnt, font=fnt(26, True), fill=acc)
        d2.text((x0 + 34, y0 + 140), ct, font=fnt(48, True), fill="#1F1D1A")
        d2.text((x0 + 34, y0 + 216), "최근 수정 · 오늘", font=fnt(28), fill="#6B6258")
    for idx, (q, src) in enumerate([("측정할 수 없는 자동화는 개선할 수 없다.", "시스템 사고 노트"), ("작은 실험을 매일 기록하면 방향이 선명해진다.", "1인 개발 일지")]):
        ry = 1200 + idx * 246
        d2.rounded_rectangle((76, ry, RAW_W - 76, ry + 216), radius=30, fill="#FFFFFF", outline="#E7E0D4", width=3)
        d2.text((118, ry + 42), q, font=fnt(38, True), fill="#221F1B")
        d2.text((118, ry + 128), src, font=fnt(30), fill="#857A6D")
    draw_tab_bar(d2, ["서재", "노트", "태그", "설정"], 2, dark=False, accent="#C4552D")
    p2 = base / "02-archive-raw.png"; im2.save(p2, "PNG"); paths.append(p2)

    # 03 Smart Graph Links (Dark)
    im3 = Image.new("RGB", (RAW_W, RAW_H), "#1B1D1A")
    d3 = ImageDraw.Draw(im3)
    draw_status_bar(d3, dark=True)
    d3.text((76, 178), "연결된 생각 그래프", font=fnt(68, True), fill="#FAF8F2")
    d3.text((76, 270), "비슷한 맥락의 밑줄을 자동으로 이어 줍니다", font=fnt(34), fill="#A3A69E")
    d3.rounded_rectangle((76, 368, RAW_W - 76, 1180), radius=38, fill="#242722", outline="#383C35", width=3)
    nodes = [(660, 740, "제품 설계", "#F29D6B", 110), (310, 560, "타이포", "#86EFAC", 76), (980, 540, "온보딩", "#93C5FD", 82), (340, 960, "회고", "#FDE047", 74), (960, 960, "카피", "#F9A8D4", 78)]
    for nx, ny, _, _, _ in nodes[1:]:
        d3.line((660, 740, nx, ny), fill="#4E544A", width=6)
    for nx, ny, lbl, col, rad in nodes:
        d3.ellipse((nx - rad, ny - rad, nx + rad, ny + rad), fill=col)
        tw = d3.textlength(lbl, font=fnt(30, True))
        d3.text((nx - tw / 2, ny - 18), lbl, font=fnt(30, True), fill="#171816")
    for idx, (a, b) in enumerate([("디자인 시스템 타이포 원칙 ↔ 사유의 기술", "유사도 94%"), ("1인 개발 일지 ↔ 온보딩 3단계 축소", "유사도 89%")]):
        ry = 1250 + idx * 210
        d3.rounded_rectangle((76, ry, RAW_W - 76, ry + 178), radius=30, fill="#262924", outline="#383C35", width=2)
        d3.text((118, ry + 36), a, font=fnt(36, True), fill="#FAF8F2")
        d3.text((118, ry + 102), b, font=fnt(30, True), fill="#F29D6B")
    draw_tab_bar(d3, ["서재", "노트", "태그", "설정"], 1, dark=True, accent="#F29D6B")
    p3 = base / "03-graph-raw.png"; im3.save(p3, "PNG"); paths.append(p3)

    # 04 Export & Sync (Dark)
    im4 = Image.new("RGB", (RAW_W, RAW_H), "#1B1D1A")
    d4 = ImageDraw.Draw(im4)
    draw_status_bar(d4, dark=True)
    d4.text((76, 178), "내보내기 · 동기화", font=fnt(70, True), fill="#FAF8F2")
    d4.text((76, 272), "모든 기기에서 오프라인으로 안전하게 보관", font=fnt(34), fill="#A3A69E")
    for idx, (title, sub, badge) in enumerate([("Markdown 일괄 내보내기", "Obsidian · Notion 바로 호환", "즉시 생성"), ("iCloud 종단간 동기화", "iPhone · iPad · Mac 실시간 반영", "연결됨"), ("주간 요약 PDF 리포트", "밑줄 24개 · 메모 11개 자동 편집", "준비됨")]):
        ry = 380 + idx * 270
        d4.rounded_rectangle((76, ry, RAW_W - 76, ry + 232), radius=34, fill="#262924", outline="#383C35", width=3)
        d4.text((120, ry + 46), title, font=fnt(44, True), fill="#FAF8F2")
        d4.text((120, ry + 116), sub, font=fnt(32), fill="#A6AAA2")
        d4.rounded_rectangle((RAW_W - 310, ry + 48, RAW_W - 116, ry + 106), radius=29, fill="#C4552D")
        d4.text((RAW_W - 274, ry + 60), badge, font=fnt(28, True), fill="#FFFFFF")
    d4.rounded_rectangle((76, 1240, RAW_W - 76, 1740), radius=36, fill="#232621", outline="#383C35", width=3)
    d4.text((120, 1292), "로컬 보관 용량", font=fnt(38, True), fill="#FAF8F2")
    d4.text((120, 1364), "18.4 MB", font=fnt(82, True), fill="#E9B872")
    d4.text((120, 1480), "노트 412건 · 이미지 64장 · 오프라인 색인 완료", font=fnt(32), fill="#A6AAA2")
    d4.rounded_rectangle((120, 1574, RAW_W - 120, 1664), radius=45, fill="#FAF8F2")
    d4.text((430, 1598), "지금 백업 파일 저장", font=fnt(38, True), fill="#1B1D1A")
    draw_tab_bar(d4, ["서재", "노트", "태그", "설정"], 3, dark=True, accent="#E9B872")
    p4 = base / "04-export-raw.png"; im4.save(p4, "PNG"); paths.append(p4)
    return paths


# --- 2. VeloTrack (4 screens: GPS Route, Splits, HR Zones, Weekly Volume) ---
def make_velotrack_screens(base: Path) -> list[Path]:
    paths: list[Path] = []
    # 01 Route
    im = Image.new("RGB", (RAW_W, RAW_H), "#0F172A")
    d = ImageDraw.Draw(im)
    draw_status_bar(d, dark=True)
    d.text((76, 174), "HAN RIVER LOOP · 10.2 KM", font=fnt(32, True), fill="#A3E635")
    d.text((76, 224), "42:18", font=fnt(118, True), fill="#FFFFFF")
    d.rounded_rectangle((76, 404, RAW_W - 76, 1280), radius=36, fill="#1E293B", outline="#334155", width=3)
    for gx in range(140, RAW_W - 100, 160):
        d.line((gx, 410, gx, 1274), fill="#263449", width=2)
    for gy in range(470, 1270, 160):
        d.line((82, gy, RAW_W - 82, gy), fill="#263449", width=2)
    route = [(210, 1080), (340, 860), (540, 740), (740, 820), (960, 620), (1090, 560)]
    d.line(route, fill="#A3E635", width=20)
    d.ellipse((190, 1060, 230, 1100), fill="#38BDF8")
    d.ellipse((1070, 540, 1110, 580), fill="#FACC15")
    for idx, (k, v) in enumerate([("평균 페이스", "4'08\""), ("심박수", "158 bpm"), ("고도 상승", "+84 m")]):
        x0 = 76 + idx * 398
        d.rounded_rectangle((x0, 1344, x0 + 374, 1590), radius=30, fill="#1E293B")
        d.text((x0 + 32, 1384), k, font=fnt(30), fill="#94A3B8")
        d.text((x0 + 32, 1456), v, font=fnt(52, True), fill="#FFFFFF")
    draw_tab_bar(d, ["기록", "코스", "구간", "설정"], 1, dark=True, accent="#A3E635")
    p1 = base / "01-route-raw.png"; im.save(p1, "PNG"); paths.append(p1)

    # 02 Splits
    im2 = Image.new("RGB", (RAW_W, RAW_H), "#0F172A")
    d2 = ImageDraw.Draw(im2)
    draw_status_bar(d2, dark=True)
    d2.text((76, 174), "KM SPLITS", font=fnt(32, True), fill="#38BDF8")
    d2.text((76, 224), "구간별 페이스", font=fnt(74, True), fill="#FFFFFF")
    for idx, (km, pace, ratio) in enumerate([("1 km", "4'16\"", 0.72), ("2 km", "4'11\"", 0.78), ("3 km", "4'06\"", 0.85), ("4 km", "4'02\"", 0.92), ("5 km", "3'58\"", 0.98)]):
        ry = 374 + idx * 214
        d2.rounded_rectangle((76, ry, RAW_W - 76, ry + 180), radius=28, fill="#1E293B")
        d2.text((120, ry + 36), km, font=fnt(40, True), fill="#94A3B8")
        d2.text((310, ry + 34), pace, font=fnt(44, True), fill="#FFFFFF")
        d2.rounded_rectangle((540, ry + 64, RAW_W - 120, ry + 110), radius=23, fill="#0F172A")
        d2.rounded_rectangle((540, ry + 64, 540 + round((RAW_W - 660) * ratio), ry + 110), radius=23, fill="#A3E635" if ratio > 0.9 else "#38BDF8")
    draw_tab_bar(d2, ["기록", "코스", "구간", "설정"], 2, dark=True, accent="#A3E635")
    p2 = base / "02-splits-raw.png"; im2.save(p2, "PNG"); paths.append(p2)

    # 03 HR Zones
    im3 = Image.new("RGB", (RAW_W, RAW_H), "#0F172A")
    d3 = ImageDraw.Draw(im3)
    draw_status_bar(d3, dark=True)
    d3.text((76, 174), "HEART RATE ZONES", font=fnt(32, True), fill="#FB7185")
    d3.text((76, 224), "164 BPM", font=fnt(108, True), fill="#FFFFFF")
    d3.rounded_rectangle((76, 396, RAW_W - 76, 820), radius=34, fill="#1E293B", outline="#334155", width=3)
    d3.text((120, 444), "ZONE 4 · 무산소 역치 구간", font=fnt(42, True), fill="#FB7185")
    d3.text((120, 520), "유지 시간 18분 42초 (전체의 44%)", font=fnt(34), fill="#CBD5E1")
    for idx, (z, pct, col) in enumerate([("Z5 최대", 0.14, "#F43F5E"), ("Z4 역치", 0.44, "#FB923C"), ("Z3 유산소", 0.28, "#FACC15"), ("Z2 회복", 0.14, "#38BDF8")]):
        ry = 890 + idx * 170
        d3.text((88, ry), z, font=fnt(36, True), fill="#E2E8F0")
        d3.rounded_rectangle((310, ry + 6, RAW_W - 92, ry + 56), radius=25, fill="#1E293B")
        d3.rounded_rectangle((310, ry + 6, 310 + round((RAW_W - 402) * pct * 1.9), ry + 56), radius=25, fill=col)
    draw_tab_bar(d3, ["기록", "코스", "구간", "설정"], 0, dark=True, accent="#A3E635")
    p3 = base / "03-zones-raw.png"; im3.save(p3, "PNG"); paths.append(p3)

    # 04 Weekly Volume
    im4 = Image.new("RGB", (RAW_W, RAW_H), "#0F172A")
    d4 = ImageDraw.Draw(im4)
    draw_status_bar(d4, dark=True)
    d4.text((76, 174), "WEEKLY VOLUME", font=fnt(32, True), fill="#A3E635")
    d4.text((76, 224), "이번 주 38.4 km", font=fnt(76, True), fill="#FFFFFF")
    d4.rounded_rectangle((76, 366, RAW_W - 76, 1140), radius=36, fill="#1E293B")
    for idx, (day, val) in enumerate([("월", 0.45), ("화", 0.72), ("수", 0.30), ("목", 0.88), ("금", 0.52), ("토", 1.00), ("일", 0.40)]):
        bx = 148 + idx * 156
        bh = round(540 * val)
        d4.rounded_rectangle((bx, 980 - bh, bx + 92, 980), radius=22, fill="#A3E635" if val >= 0.85 else "#38BDF8")
        d4.text((bx + 26, 1018), day, font=fnt(34, True), fill="#CBD5E1")
    d4.rounded_rectangle((76, 1210, RAW_W - 76, 1620), radius=36, fill="#1E293B", outline="#334155", width=3)
    d4.text((124, 1272), "월간 목표 150 km", font=fnt(40, True), fill="#94A3B8")
    d4.text((124, 1352), "74% 완료 · 39 km 남음", font=fnt(54, True), fill="#A3E635")
    d4.rounded_rectangle((124, 1478, RAW_W - 124, 1524), radius=23, fill="#0F172A")
    d4.rounded_rectangle((124, 1478, 920, 1524), radius=23, fill="#A3E635")
    draw_tab_bar(d4, ["기록", "코스", "구간", "설정"], 0, dark=True, accent="#A3E635")
    p4 = base / "04-weekly-raw.png"; im4.save(p4, "PNG"); paths.append(p4)
    return paths


# --- 3. PulseMetrics (4 screens: Telemetry, Traces, Incident Guard, Live Activity) ---
def make_pulsemetrics_screens(base: Path) -> list[Path]:
    paths: list[Path] = []
    # 01 Telemetry
    im = Image.new("RGB", (RAW_W, RAW_H), "#0B0F17")
    d = ImageDraw.Draw(im)
    draw_status_bar(d, dark=True)
    d.text((76, 178), "PRODUCTION · US-EAST", font=fnt(30, True), fill="#34D399")
    d.text((76, 228), "API 클러스터 상태", font=fnt(68, True), fill="#F8FAFC")
    for idx, (lbl, val, col) in enumerate([("가동률", "99.98%", "#34D399"), ("P95 응답", "11.4ms", "#38BDF8")]):
        x0 = 76 + idx * 598
        d.rounded_rectangle((x0, 344, x0 + 570, 566), radius=34, fill="#131B29", outline="#22304A", width=3)
        d.text((x0 + 38, 384), lbl, font=fnt(32), fill="#94A3B8")
        d.text((x0 + 38, 446), val, font=fnt(72, True), fill=col)
    d.rounded_rectangle((76, 608, RAW_W - 76, 1260), radius=36, fill="#131B29", outline="#22304A", width=3)
    d.text((120, 654), "실시간 응답 시간 (최근 1시간)", font=fnt(38, True), fill="#F8FAFC")
    pts = [(126 + i * 62, 1020 - int(math.sin(i * 0.65) * 95 + (i % 4) * 28)) for i in range(18)]
    d.line(pts, fill="#38BDF8", width=9)
    for px, py in pts[::3]:
        d.ellipse((px - 10, py - 10, px + 10, py + 10), fill="#34D399")
    for idx, (ep, ms) in enumerate([("POST /v2/translate", "12 ms"), ("GET  /v2/catalog", "8 ms"), ("POST /v2/webhooks", "19 ms")]):
        ry = 1340 + idx * 180
        d.rounded_rectangle((76, ry, RAW_W - 76, ry + 150), radius=28, fill="#131B29", outline="#1F2C44", width=2)
        d.text((118, ry + 34), ep, font=fnt(34, True), fill="#E2E8F0")
        d.text((118, ry + 88), f"응답 {ms}  ·  오류율 0.00%", font=fnt(28), fill="#64748B")
        d.rounded_rectangle((RAW_W - 290, ry + 44, RAW_W - 114, ry + 104), radius=28, fill="#0D3B2E")
        d.text((RAW_W - 260, ry + 56), "200 OK", font=fnt(28, True), fill="#34D399")
    draw_tab_bar(d, ["개요", "트레이스", "알림", "노드"], 0, dark=True, accent="#34D399")
    p1 = base / "01-telemetry-raw.png"; im.save(p1, "PNG"); paths.append(p1)

    # 02 Traces
    im2 = Image.new("RGB", (RAW_W, RAW_H), "#0B0F17")
    d2 = ImageDraw.Draw(im2)
    draw_status_bar(d2, dark=True)
    d2.text((76, 178), "LIVE LOG STREAM", font=fnt(30, True), fill="#38BDF8")
    d2.text((76, 228), "요청별 트레이스 추적", font=fnt(68, True), fill="#F8FAFC")
    d2.rounded_rectangle((76, 350, RAW_W - 76, 1520), radius=36, fill="#0F1724", outline="#22304A", width=3)
    for idx, (ts, lvl, msg, col) in enumerate([("00:14:02", "INFO", "req_98a2 POST /v2/jobs 201", "#34D399"), ("00:14:03", "INFO", "req_98a3 GET /v2/plan 200", "#34D399"), ("00:14:04", "INFO", "req_98a4 POST /v2/push 200", "#38BDF8"), ("00:14:05", "WARN", "req_98a5 retry=1 120ms", "#FBBF24"), ("00:14:05", "INFO", "req_98a5 recovered 200", "#34D399")]):
        ry = 418 + idx * 204
        d2.text((118, ry), ts, font=fnt(28), fill="#64748B")
        d2.rounded_rectangle((280, ry - 4, 390, ry + 42), radius=12, fill="#1E293B")
        d2.text((302, ry + 2), lvl, font=fnt(26, True), fill=col)
        d2.text((118, ry + 62), msg, font=fnt(34, True), fill="#E2E8F0")
    draw_tab_bar(d2, ["개요", "트레이스", "알림", "노드"], 1, dark=True, accent="#34D399")
    p2 = base / "02-traces-raw.png"; im2.save(p2, "PNG"); paths.append(p2)

    # 03 Alerts
    im3 = Image.new("RGB", (RAW_W, RAW_H), "#0B0F17")
    d3 = ImageDraw.Draw(im3)
    draw_status_bar(d3, dark=True)
    d3.text((76, 178), "INCIDENT GUARD", font=fnt(30, True), fill="#F59E0B")
    d3.text((76, 228), "이상 징후 즉시 감지", font=fnt(68, True), fill="#F8FAFC")
    d3.rounded_rectangle((76, 350, RAW_W - 76, 760), radius=36, fill="#221912", outline="#78350F", width=3)
    d3.text((120, 398), "WARN · 메모리 사용량 84% 도달", font=fnt(40, True), fill="#FBBF24")
    d3.text((120, 472), "worker-eu-west-02 · 2분 전 감지", font=fnt(32), fill="#D6D3D1")
    d3.text((120, 546), "자동 조치: 대기 큐 분산 및 캐시 정리 완료", font=fnt(34, True), fill="#34D399")
    d3.rounded_rectangle((120, 634, 520, 712), radius=36, fill="#34D399")
    d3.text((178, 654), "정상 복구 확인됨", font=fnt(34, True), fill="#0B0F17")
    for idx, (node, mem) in enumerate([("api-core-01", 44), ("api-core-02", 48), ("worker-01", 71)]):
        ry = 824 + idx * 240
        d3.rounded_rectangle((76, ry, RAW_W - 76, ry + 206), radius=30, fill="#131B29", outline="#22304A", width=2)
        d3.text((118, ry + 34), node, font=fnt(38, True), fill="#F8FAFC")
        d3.rounded_rectangle((118, ry + 118, RAW_W - 118, ry + 152), radius=17, fill="#1E293B")
        d3.rounded_rectangle((118, ry + 118, 118 + round((RAW_W - 236) * mem / 100), ry + 152), radius=17, fill="#38BDF8" if mem < 70 else "#F59E0B")
    draw_tab_bar(d3, ["개요", "트레이스", "알림", "노드"], 2, dark=True, accent="#34D399")
    p3 = base / "03-alerts-raw.png"; im3.save(p3, "PNG"); paths.append(p3)

    # 04 Live Activity / Lock Screen Status (Upper half = In-App Dynamic Island, Lower half = Lock Screen Live Activity)
    im4 = Image.new("RGB", (RAW_W, RAW_H), "#0B0F17")
    d4 = ImageDraw.Draw(im4)
    draw_status_bar(d4, dark=True)
    d4.rounded_rectangle((140, 210, RAW_W - 140, 446), radius=54, fill="#162033", outline="#38BDF8", width=4)
    d4.text((200, 254), "DEPLOY v2.14.0  ·  LIVE", font=fnt(34, True), fill="#38BDF8")
    d4.text((200, 326), "6 / 6 리전 헬스체크 통과 (100%)", font=fnt(40, True), fill="#FFFFFF")
    d4.text((76, 536), "실시간 배포 현황", font=fnt(62, True), fill="#F8FAFC")
    for idx, (reg, st) in enumerate([("Seoul (ap-northeast-2)", "Healthy · 9ms"), ("Tokyo (ap-northeast-1)", "Healthy · 14ms"), ("Virginia (us-east-1)", "Healthy · 18ms")]):
        ry = 656 + idx * 196
        d4.rounded_rectangle((76, ry, RAW_W - 76, ry + 168), radius=30, fill="#131B29", outline="#22304A", width=2)
        d4.text((118, ry + 32), reg, font=fnt(38, True), fill="#F8FAFC")
        d4.text((118, ry + 96), st, font=fnt(32, True), fill="#34D399")
    # Lower half (y=1480..2868): Rich Lock-Screen Live Activity atmosphere for Flighty-style top bleed
    for gy in range(1480, RAW_H):
        t = (gy - 1480) / max(1, RAW_H - 1480)
        r = round(18 + 38 * t)
        g = round(24 + 28 * t)
        b = round(58 + 56 * (1.0 - abs(t - 0.5)))
        d4.line((0, gy, RAW_W, gy), fill=(r, g, b))
    d4.rounded_rectangle((84, 1630, RAW_W - 84, 2240), radius=54, fill="#0D1424", outline="#38BDF8", width=4)
    d4.rounded_rectangle((132, 1684, 492, 1744), radius=30, fill="#0E3A54")
    d4.text((166, 1696), "LIVE ACTIVITY · v2.14", font=fnt(28, True), fill="#38BDF8")
    d4.text((132, 1790), "무중단 롤링 배포 완료", font=fnt(52, True), fill="#FFFFFF")
    d4.text((132, 1876), "6 / 6 리전 정상  ·  평균 P95 11.4ms", font=fnt(36), fill="#94A3B8")
    d4.rounded_rectangle((132, 1984, RAW_W - 132, 2022), radius=19, fill="#1E293B")
    d4.rounded_rectangle((132, 1984, RAW_W - 132, 2022), radius=19, fill="#34D399")
    d4.text((132, 2076), "오류율 0.00%  ·  자동 롤백 대기 해제", font=fnt(34, True), fill="#34D399")
    # Lock Screen circular Flashlight & Camera buttons + Home Indicator
    d4.ellipse((140, 2410, 290, 2560), fill="#1E2942", outline="#475569", width=3)
    d4.rounded_rectangle((202, 2450, 228, 2520), radius=8, fill="#E2E8F0")
    d4.ellipse((RAW_W - 290, 2410, RAW_W - 140, 2560), fill="#1E2942", outline="#475569", width=3)
    d4.rounded_rectangle((RAW_W - 252, 2456, RAW_W - 178, 2514), radius=12, fill="#E2E8F0")
    d4.rounded_rectangle((RAW_W // 2 - 220, 2784, RAW_W // 2 + 220, 2802), radius=9, fill="#F8FAFC")
    p4 = base / "04-live-raw.png"; im4.save(p4, "PNG"); paths.append(p4)
    return paths


# --- 4. Dayloop (4 screens: Routine, Streak, Focus Timer, Insights) ---
def make_dayloop_screens(base: Path) -> list[Path]:
    paths: list[Path] = []
    # 01 Routine
    im = Image.new("RGB", (RAW_W, RAW_H), "#FDFCFF")
    d = ImageDraw.Draw(im)
    draw_status_bar(d)
    d.text((76, 176), "오늘의 루틴", font=fnt(74, True), fill="#1E1B2E")
    d.text((76, 272), "5개 중 4개 완료  ·  연속 24일째", font=fnt(36, True), fill="#FF5A36")
    for idx, (hname, meta, bgc, acc, done) in enumerate([("물 2L 마시기", "아침 · 완료됨", "#EDE9FE", "#7C3AED", True), ("원서 20분 읽기", "오전 · 완료됨", "#DCFCE7", "#15803D", True), ("30분 가볍게 달리기", "오후 · 완료됨", "#E0F2FE", "#0369A1", True), ("취침 전 스트레칭", "저녁 · 예정", "#FEF3C7", "#B45309", False)]):
        ry = 376 + idx * 256
        d.rounded_rectangle((76, ry, RAW_W - 76, ry + 220), radius=38, fill=bgc)
        d.ellipse((118, ry + 66, 206, ry + 154), fill=acc if done else "#FFFFFF", outline=acc, width=6)
        if done:
            d.text((146, ry + 84), "V", font=fnt(40, True), fill="#FFFFFF")
        d.text((246, ry + 56), hname, font=fnt(44, True), fill="#1E1B2E")
        d.text((246, ry + 124), meta, font=fnt(32), fill="#5B556E")
    draw_tab_bar(d, ["오늘", "스트릭", "통계", "프로필"], 0, dark=False, accent="#FF5A36")
    p1 = base / "01-routine-raw.png"; im.save(p1, "PNG"); paths.append(p1)

    # 02 Streak
    im2 = Image.new("RGB", (RAW_W, RAW_H), "#FDFCFF")
    d2 = ImageDraw.Draw(im2)
    draw_status_bar(d2)
    d2.text((76, 176), "12월 스트릭", font=fnt(74, True), fill="#1E1B2E")
    d2.rounded_rectangle((76, 306, RAW_W - 76, 1180), radius=42, fill="#FFF1EC", outline="#FFD6C9", width=3)
    d2.text((120, 356), "달성률 91%  ·  최장 24일 연속", font=fnt(40, True), fill="#E13F1E")
    shades = ["#FFE4DC", "#FFB7A3", "#FF8566", "#FF5A36"]
    for row in range(5):
        for col in range(7):
            x0, y0 = 128 + col * 154, 468 + row * 130
            d2.rounded_rectangle((x0, y0, x0 + 124, y0 + 104), radius=24, fill=shades[(row * 3 + col * 2 + 1) % 4])
    d2.rounded_rectangle((76, 1246, RAW_W - 76, 1680), radius=38, fill="#FFFFFF", outline="#E9E5F5", width=3)
    d2.text((120, 1296), "가장 꾸준한 시간대", font=fnt(38, True), fill="#1E1B2E")
    d2.text((120, 1368), "오전 7시 30분", font=fnt(68, True), fill="#FF5A36")
    draw_tab_bar(d2, ["오늘", "스트릭", "통계", "프로필"], 1, dark=False, accent="#FF5A36")
    p2 = base / "02-streak-raw.png"; im2.save(p2, "PNG"); paths.append(p2)

    # 03 Timer
    im3 = Image.new("RGB", (RAW_W, RAW_H), "#FDFCFF")
    d3 = ImageDraw.Draw(im3)
    draw_status_bar(d3)
    d3.text((76, 176), "집중 타이머", font=fnt(74, True), fill="#1E1B2E")
    cx, cy, r = RAW_W // 2, 920, 360
    d3.ellipse((cx - r, cy - r, cx + r, cy + r), outline="#EDE9FE", width=44)
    d3.arc((cx - r, cy - r, cx + r, cy + r), start=-90, end=195, fill="#7C3AED", width=44)
    d3.text((cx - 190, cy - 82), "18:40", font=fnt(128, True), fill="#1E1B2E")
    d3.text((cx - 120, cy + 72), "원서 20분 읽기", font=fnt(38), fill="#6D28D9")
    d3.rounded_rectangle((220, 1420, RAW_W - 220, 1550), radius=65, fill="#7C3AED")
    d3.text((488, 1456), "잠시 멈추기", font=fnt(44, True), fill="#FFFFFF")
    draw_tab_bar(d3, ["오늘", "스트릭", "통계", "프로필"], 2, dark=False, accent="#7C3AED")
    p3 = base / "03-timer-raw.png"; im3.save(p3, "PNG"); paths.append(p3)

    # 04 Weekly Mood & Insights
    im4 = Image.new("RGB", (RAW_W, RAW_H), "#FDFCFF")
    d4 = ImageDraw.Draw(im4)
    draw_status_bar(d4)
    d4.text((76, 176), "주간 리포트", font=fnt(74, True), fill="#1E1B2E")
    d4.rounded_rectangle((76, 310, RAW_W - 76, 860), radius=42, fill="#EEF2FF", outline="#C7D2FE", width=3)
    d4.text((120, 364), "이번 주 몰입 시간", font=fnt(38, True), fill="#4338CA")
    d4.text((120, 434), "9시간 40분", font=fnt(86, True), fill="#1E1B2E")
    d4.text((120, 560), "지난주보다 +1시간 25분 더 집중했어요", font=fnt(34, True), fill="#6D28D9")
    for idx, (lbl, val) in enumerate([("아침 루틴 성공률", "96%"), ("평균 집중 세션", "22분"), ("휴식 균형 점수", "88점")]):
        ry = 930 + idx * 210
        d4.rounded_rectangle((76, ry, RAW_W - 76, ry + 178), radius=34, fill="#FFFFFF", outline="#E5E7EB", width=2)
        d4.text((120, ry + 56), lbl, font=fnt(40, True), fill="#1E1B2E")
        d4.text((RAW_W - 260, ry + 52), val, font=fnt(46, True), fill="#6D28D9")
    draw_tab_bar(d4, ["오늘", "스트릭", "통계", "프로필"], 3, dark=False, accent="#7C3AED")
    p4 = base / "04-insights-raw.png"; im4.save(p4, "PNG"); paths.append(p4)
    return paths


# --- 5. FlowPay (4 screens: Balance, Analytics, Subscriptions, Goals) ---
def make_flowpay_screens(base: Path) -> list[Path]:
    paths: list[Path] = []
    # 01 Balance
    im = Image.new("RGB", (RAW_W, RAW_H), "#F8FAFC")
    d = ImageDraw.Draw(im)
    draw_status_bar(d)
    d.text((76, 174), "이번 달 총 자산", font=fnt(36), fill="#64748B")
    d.text((76, 232), "14,820,000원", font=fnt(78, True), fill="#0F172A")
    d.rounded_rectangle((76, 342, 420, 404), radius=31, fill="#DCFCE7")
    d.text((112, 356), "지난달 대비 +4.8%", font=fnt(30, True), fill="#15803D")
    d.rounded_rectangle((76, 454, RAW_W - 76, 940), radius=42, fill="#1E1B4B")
    d.text((128, 514), "FLOWPAY BLACK", font=fnt(32, True), fill="#A5B4FC")
    d.text((128, 636), "이번 달 지출  1,245,000원", font=fnt(48, True), fill="#FFFFFF")
    d.rounded_rectangle((128, 742, RAW_W - 128, 774), radius=16, fill="#312E81")
    d.rounded_rectangle((128, 742, 820, 774), radius=16, fill="#818CF8")
    d.text((128, 816), "예산 2,000,000원 중 62% 사용", font=fnt(32), fill="#C7D2FE")
    for idx, (cat, amt, pct, col) in enumerate([("식비 · 카페", "412,000원", 0.72, "#4F46E5"), ("정기 구독", "189,000원", 0.38, "#0EA5E9"), ("교통 · 이동", "146,000원", 0.28, "#10B981")]):
        ry = 1040 + idx * 200
        d.rounded_rectangle((76, ry, RAW_W - 76, ry + 168), radius=30, fill="#FFFFFF", outline="#E2E8F0", width=2)
        d.text((120, ry + 32), cat, font=fnt(38, True), fill="#0F172A")
        d.text((RAW_W - 360, ry + 34), amt, font=fnt(36, True), fill="#0F172A")
        d.rounded_rectangle((120, ry + 108, RAW_W - 120, ry + 132), radius=12, fill="#F1F5F9")
        d.rounded_rectangle((120, ry + 108, 120 + round((RAW_W - 240) * pct), ry + 132), radius=12, fill=col)
    draw_tab_bar(d, ["홈", "분석", "구독", "더보기"], 0, dark=False, accent="#4F46E5")
    p1 = base / "01-balance-raw.png"; im.save(p1, "PNG"); paths.append(p1)

    # 02 Monthly Cashflow
    im2 = Image.new("RGB", (RAW_W, RAW_H), "#F8FAFC")
    d2 = ImageDraw.Draw(im2)
    draw_status_bar(d2)
    d2.text((76, 178), "월간 현금 흐름", font=fnt(72, True), fill="#0F172A")
    d2.rounded_rectangle((76, 310, RAW_W - 76, 1020), radius=38, fill="#FFFFFF", outline="#E2E8F0", width=2)
    d2.text((120, 360), "순저축 +1,840,000원", font=fnt(48, True), fill="#4F46E5")
    for idx, (m, v) in enumerate([("7월", 0.52), ("8월", 0.64), ("9월", 0.58), ("10월", 0.78), ("11월", 0.85), ("12월", 0.94)]):
        bx = 136 + idx * 182
        bh = round(420 * v)
        d2.rounded_rectangle((bx, 890 - bh, bx + 98, 890), radius=24, fill="#4F46E5" if idx == 5 else "#C7D2FE")
        d2.text((bx + 20, 922), m, font=fnt(32, True), fill="#475569")
    for idx, (k, v) in enumerate([("수입 합계", "+4,320,000원"), ("지출 합계", "-2,480,000원")]):
        ry = 1090 + idx * 210
        d2.rounded_rectangle((76, ry, RAW_W - 76, ry + 178), radius=32, fill="#FFFFFF", outline="#E2E8F0", width=2)
        d2.text((120, ry + 56), k, font=fnt(40, True), fill="#0F172A")
        d2.text((RAW_W - 440, ry + 52), v, font=fnt(44, True), fill="#15803D" if idx == 0 else "#0F172A")
    draw_tab_bar(d2, ["홈", "분석", "구독", "더보기"], 1, dark=False, accent="#4F46E5")
    p2 = base / "02-cashflow-raw.png"; im2.save(p2, "PNG"); paths.append(p2)

    # 03 Subscriptions
    im3 = Image.new("RGB", (RAW_W, RAW_H), "#0F172A")
    d3 = ImageDraw.Draw(im3)
    draw_status_bar(d3, dark=True)
    d3.text((76, 178), "정기 구독 관리", font=fnt(72, True), fill="#FFFFFF")
    d3.text((76, 272), "이번 달 예정 결제 4건 · 68,900원", font=fnt(36), fill="#34D399")
    for idx, (svc, date, price, on) in enumerate([("Cloud Storage 2TB", "매월 18일 결제", "14,000원", True), ("Music Family", "매월 21일 결제", "16,900원", True), ("Design Suite Pro", "매월 25일 결제", "24,000원", True), ("News Daily", "다음 달 해지 예정", "14,000원", False)]):
        ry = 386 + idx * 252
        d3.rounded_rectangle((76, ry, RAW_W - 76, ry + 216), radius=34, fill="#1E293B", outline="#334155", width=2)
        d3.text((120, ry + 42), svc, font=fnt(42, True), fill="#FFFFFF")
        d3.text((120, ry + 114), f"{date}  ·  {price}", font=fnt(32), fill="#94A3B8")
        tcol = "#10B981" if on else "#475569"
        d3.rounded_rectangle((RAW_W - 240, ry + 78, RAW_W - 118, ry + 144), radius=33, fill=tcol)
        kx = RAW_W - 178 if on else RAW_W - 234
        d3.ellipse((kx, ry + 84, kx + 54, ry + 138), fill="#FFFFFF")
    draw_tab_bar(d3, ["홈", "분석", "구독", "더보기"], 2, dark=True, accent="#34D399")
    p3 = base / "03-subs-raw.png"; im3.save(p3, "PNG"); paths.append(p3)

    # 04 Savings Goals
    im4 = Image.new("RGB", (RAW_W, RAW_H), "#0F172A")
    d4 = ImageDraw.Draw(im4)
    draw_status_bar(d4, dark=True)
    d4.text((76, 178), "자동 저축 목표", font=fnt(72, True), fill="#FFFFFF")
    d4.rounded_rectangle((76, 316, RAW_W - 76, 860), radius=40, fill="#064E3B", outline="#10B981", width=3)
    d4.text((124, 376), "도쿄 여행 비상금", font=fnt(48, True), fill="#FFFFFF")
    d4.text((124, 464), "2,150,000원 / 2,500,000원", font=fnt(44, True), fill="#6EE7B7")
    d4.rounded_rectangle((124, 574, RAW_W - 124, 622), radius=24, fill="#022C22")
    d4.rounded_rectangle((124, 574, 1020, 622), radius=24, fill="#34D399")
    d4.text((124, 680), "86% 달성 · 매주 월요일 10만원 자동 이체", font=fnt(34), fill="#A7F3D0")
    for idx, (gname, gpct) in enumerate([("맥북 업그레이드", 64), ("비상금 6개월치", 92), ("연말 세금 적립", 48)]):
        ry = 930 + idx * 236
        d4.rounded_rectangle((76, ry, RAW_W - 76, ry + 200), radius=32, fill="#1E293B", outline="#334155", width=2)
        d4.text((120, ry + 38), gname, font=fnt(40, True), fill="#FFFFFF")
        d4.text((RAW_W - 220, ry + 40), f"{gpct}%", font=fnt(40, True), fill="#34D399")
        d4.rounded_rectangle((120, ry + 124, RAW_W - 120, ry + 154), radius=15, fill="#0F172A")
        d4.rounded_rectangle((120, ry + 124, 120 + round((RAW_W - 240) * gpct / 100), ry + 154), radius=15, fill="#10B981")
    draw_tab_bar(d4, ["홈", "분석", "구독", "더보기"], 1, dark=True, accent="#34D399")
    p4 = base / "04-goals-raw.png"; im4.save(p4, "PNG"); paths.append(p4)
    return paths


CONCEPTS = [
    {
        "file": "concept-01-3d-diptych.png",
        "preset": "3d-diptych",
        "app_name": "FolioNote",
        "subtitle": "2+2 Cross-Seam Blender 3D Silver Titanium Spread  ·  Askew P2 & Structured 영감",
        "maker": make_folionote_screens,
        "finish": "silver-titanium",
        "rim_color": [1.0, 0.94, 0.88],
        "angles": [[0, -12, -8], [0, -12, -8], [0, 12, 8], [0, 12, 8]],
        "pages": [
            {"slug": "01-reader", "route": "reader"},
            {"slug": "02-archive", "route": "archive"},
            {"slug": "03-graph", "route": "graph", "dark": True},
            {"slug": "04-export", "route": "export", "dark": True},
        ],
        "copy": {
            "01-reader": ["밑줄 그은 문장,\n내 생각이 되는 순간.", "책 속 문장에 한 줄 감상을 붙여 두면 맥락이 살아납니다."],
            "02-archive": ["폴더 없이도,\n태그로 한눈에.", "흩어진 독서 기록을 주제별로 자동 정리합니다."],
            "03-graph": ["비슷한 문장끼리,\n스스로 연결.", "예전에 저장한 밑줄과 지금 읽는 글을 이어 줍니다."],
            "04-export": ["어디서나 열리는,\n나만의 서재.", "오프라인 검색과 Markdown 내보내기를 바로 지원합니다."],
        },
        "preset_callouts": {
            "01-reader": [76, 448, 1244, 860],
        },
    },
    {
        "file": "concept-02-kinetic-scurve.png",
        "preset": "kinetic-scurve",
        "app_name": "VeloTrack",
        "subtitle": "4-Card Continuous Speed Track + Top/Bottom S-Curve Flip  ·  Blender Black Titanium",
        "maker": make_velotrack_screens,
        "finish": "black-titanium",
        "rim_color": [0.72, 0.96, 0.35],
        "angles": [[-4, -11, -6], [4, 11, 6], [-4, -11, -6], [4, 11, 6]],
        "pages": [
            {"slug": "01-route", "route": "route"},
            {"slug": "02-splits", "route": "splits"},
            {"slug": "03-zones", "route": "zones"},
            {"slug": "04-weekly", "route": "weekly"},
        ],
        "copy": {
            "01-route": ["달리는 순간,\n코스가 살아난다.", "실시간 GPS 궤적과 페이스, 고도를 한눈에 확인하세요."],
            "02-splits": ["1km 구간마다,\n또렷한 페이스.", "어느 구간에서 속도가 붙었는지 바로 비교합니다."],
            "03-zones": ["심박 구간까지,\n정밀하게 추적.", "역치 구간 유지 시간을 실시간으로 알려줍니다."],
            "04-weekly": ["이번 주 목표,\n한 걸음 더 가까이.", "주간 볼륨과 월간 달성률을 군더더기 없이 보여줍니다."],
        },
        "preset_badges": {
            "01-route": "LIVE GPS TRACK",
            "02-splits": "3'58\" /km · NEW PB",
            "03-zones": "ZONE 4 · 164 BPM",
            "04-weekly": "WEEKLY GOAL · 74%",
        },
    },
    {
        "file": "concept-03-cinema-flightdeck.png",
        "preset": "cinema-flightdeck",
        "app_name": "PulseMetrics",
        "subtitle": "Dark Cinema Flight-Deck Spread + Dual Top/Bottom Split  ·  Flighty & Opal 영감",
        "maker": make_pulsemetrics_screens,
        "finish": "black-titanium",
        "rim_color": [0.35, 0.84, 1.0],
        "angles": [[0, 0, 0], [-5, 14, 7], [-4, -10, -5], [0, 0, 0]],
        "pages": [
            {"slug": "01-telemetry", "route": "telemetry"},
            {"slug": "02-traces", "route": "traces"},
            {"slug": "03-alerts", "route": "alerts"},
            {"slug": "04-live", "route": "live"},
        ],
        "copy": {
            "01-telemetry": ["서버 응답 속도,\n손안에서 실시간.", "99.98% 가동률과 P95 지연을 한 화면에서 확인하세요."],
            "02-traces": ["요청 하나까지,\n끊김 없이 추적.", "로그 스트림과 재시도 이력을 즉시 필터링합니다."],
            "03-alerts": ["장애가 커지기 전,\n자동 감지·복구.", "임계치 도달 시 원인과 조치 결과를 바로 알려줍니다."],
            "04-live": ["잠금 화면에서도,\n배포 상태를 바로.", "Live Activity로 전 리전 헬스체크를 확인하세요."],
        },
        "preset_badges": {
            "01-telemetry": "LIVE TELEMETRY · 99.98%",
        },
    },
    {
        "file": "concept-04-bento-popout.png",
        "preset": "bento-popout",
        "app_name": "Dayloop",
        "subtitle": "Color-Blocked 2+2 Spread + Tilted Sticker Pills + Seam-Bridging Bento Pop-Outs",
        "maker": make_dayloop_screens,
        "finish": "silver-titanium",
        "rim_color": [1.0, 0.88, 0.85],
        "angles": [[-3, -10, -6], [-3, -10, -6], [-3, 10, 6], [-3, 10, 6]],
        "pages": [
            {"slug": "01-routine", "route": "routine"},
            {"slug": "02-streak", "route": "streak"},
            {"slug": "03-timer", "route": "timer"},
            {"slug": "04-insights", "route": "insights"},
        ],
        "copy": {
            "01-routine": ["부담 없는 하루,\n가볍게 체크.", "아침부터 저녁까지 작은 루틴을 기분 좋게 이어가세요."],
            "02-streak": ["쌓이는 기록이,\n꾸준함이 돼요.", "월간 히트맵으로 내 리듬과 최고 시간대를 찾습니다."],
            "03-timer": ["딱 20분만,\n온전히 집중.", "루틴과 연결된 타이머를 탭 한 번으로 바로 켭니다."],
            "04-insights": ["지난주보다,\n조금 더 단단하게.", "주간 몰입 시간과 균형 점수를 깔끔하게 정리합니다."],
        },
        "preset_badges": {
            "01-routine": "24일 연속 달성 중",
            "02-streak": "달성률 91%",
            "03-timer": "FOCUS · 18:40",
            "04-insights": "+1시간 25분 몰입",
        },
        "preset_callouts": {
            "01-routine": [76, 376, 1244, 596],
            "04-insights": [76, 310, 1244, 600],
        },
    },
    {
        "file": "concept-05-fintech-duet.png",
        "preset": "fintech-duet",
        "app_name": "FlowPay",
        "subtitle": "Compact Full-Body Counter-Balanced 3D Duet + Sleek Dark Pair  ·  Pinterest #07 영감",
        "maker": make_flowpay_screens,
        "finish": "silver-titanium",
        "rim_color": [0.80, 0.85, 1.0],
        "angles": [[-4, -12, -7], [-4, -12, -7], [-3, -9, -5], [-3, -9, -5]],
        "pages": [
            {"slug": "01-balance", "route": "balance"},
            {"slug": "02-cashflow", "route": "cashflow"},
            {"slug": "03-subs", "route": "subs"},
            {"slug": "04-goals", "route": "goals"},
        ],
        "copy": {
            "01-balance": ["이번 달 흐름,\n한눈에 정리.", "자산 변동과 카테고리별 지출을 자동으로 묶어 보여줍니다."],
            "02-cashflow": ["남는 돈이 보이는,\n월간 현금 흐름.", "수입과 지출, 순저축 추이를 깔끔하게 비교하세요."],
            "03-subs": ["잊고 있던 구독,\n미리 챙기세요.", "예정 결제일과 금액을 한곳에서 켜고 끌 수 있습니다."],
            "04-goals": ["목표 저축도,\n규칙대로 자동화.", "여행부터 비상금까지 매주 원하는 만큼 차곡차곡 모읍니다."],
        },
        "preset_callouts": {
            "03-subs": [76, 386, 1244, 602],
        },
    },
]


def build_4card_storefront_strip(card_paths: list[Path], title: str, subtitle: str, out_path: Path) -> Image.Image:
    """Render 4 cards side-by-side with realistic narrow App Store shelf gaps (14px)."""
    card_w = 430
    card_h = round(2868 * card_w / 1320)
    pad = 40
    gap = 16
    header_h = 132
    w = pad * 2 + card_w * len(card_paths) + gap * (len(card_paths) - 1)
    h = header_h + card_h + pad

    strip = Image.new("RGB", (w, h), "#141518")
    d = ImageDraw.Draw(strip)
    d.text((pad, 28), title, font=fnt(34, True), fill="#F8FAFC")
    d.text((pad, 78), subtitle, font=fnt(22), fill="#94A3B8")

    for idx, cp in enumerate(card_paths):
        with Image.open(cp) as im:
            thumb = im.convert("RGB").resize((card_w, card_h), Image.Resampling.LANCZOS)
        x = pad + idx * (card_w + gap)
        strip.paste(thumb, (x, header_h))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    strip.save(out_path, "PNG", optimize=True)
    return strip


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Remove old v1 static showcase files if present
    for old in OUT_DIR.glob("concept-*.png"):
        old.unlink(missing_ok=True)

    with tempfile.TemporaryDirectory() as td:
        tmp_root = Path(td)
        blender_jobs: list[dict] = []
        proj_meta: list[tuple[dict, Path, Path, dict[int, Path]]] = []

        # 1) Synthesize all 20 native 1320x2868 screens first
        for c_idx, spec in enumerate(CONCEPTS, start=1):
            proj = tmp_root / f"concept-{c_idx}"
            raw_dir = proj / "fastlane/screenshots/ko/raw/iphone"
            raw_dir.mkdir(parents=True, exist_ok=True)
            raw_paths = spec["maker"](raw_dir)

            cfg_doc = {
                "schema_version": 2,
                "app_name": spec["app_name"],
                "bundle_id": f"com.example.{spec['app_name'].lower()}",
                "release_locales": ["ko"],
                "targets": {"iphone": [1320, 2868]},
                "theme": {"brand_label": spec["app_name"], "show_counter": False},
                "pages": spec["pages"],
                "copy": {"ko": spec["copy"]},
                "preset_callouts": spec.get("preset_callouts", {}),
                "preset_badges": spec.get("preset_badges", {}),
            }
            cfg_path = proj / "fastlane/screenshot-copy.json"
            cfg_path.write_text(json.dumps(cfg_doc, ensure_ascii=False, indent=2), encoding="utf-8")

            render_map: dict[int, Path] = {}
            for p_idx, rp in enumerate(raw_paths):
                out_r = tmp_root / "blender_renders" / f"c{c_idx}_{p_idx}.png"
                render_map[p_idx] = out_r
                blender_jobs.append(
                    {
                        "id": f"c{c_idx}_{p_idx}",
                        "finish": spec["finish"],
                        "rim_color": spec["rim_color"],
                        "rim_energy": 2100 if spec["finish"] == "black-titanium" else 1600,
                        "xyz": spec["angles"][p_idx],
                        "raw_path": str(rp.resolve()),
                        "out_path": str(out_r.resolve()),
                    }
                )
            proj_meta.append((spec, proj, cfg_path, render_map))

        # 2) Render ALL 20 real Cycles 3D Titanium iPhone hardware poses in ONE Blender invocation!
        print(f"Rendering {len(blender_jobs)} real Blender Cycles 3D hardware poses...", flush=True)
        render_3d_device_batch(
            blender_jobs,
            tmp_root / "blender_renders/manifest.json",
            resolution=(900, 1350),
            samples=16,
        )

        # 3) Compose all 5 dynamic 4-card storefront strips
        hero_pairs: list[tuple[str, Image.Image, Image.Image]] = []
        for idx, (spec, proj, cfg_path, render_map) in enumerate(proj_meta, start=1):
            config = load_project_config(cfg_path)
            m = compose_family(
                proj,
                config,
                "iphone",
                preset=spec["preset"],
                device_renders_by_locale={"ko": render_map},
            )
            card_paths = [proj / c["path"] for c in m["cards"]]
            strip_path = OUT_DIR / spec["file"]
            build_4card_storefront_strip(
                card_paths,
                f"Concept 0{idx} · {spec['app_name']}  (--preset {spec['preset']})",
                spec["subtitle"],
                strip_path,
            )
            with Image.open(card_paths[0]) as c0, Image.open(card_paths[1]) as c1:
                hero_pairs.append((f"0{idx} · {spec['preset']} ({spec['app_name']})", c0.convert("RGB"), c1.convert("RGB")))
            print(f"GENERATED {strip_path.relative_to(ROOT)}", flush=True)

    # 4) Build Hero Overview showing the 2-card cross-seam hero pair from all 5 concepts!
    # 5 pairs laid out in a sleek 5-column-by-2-card or 2+3 grid (2 columns of 2-card spreads x 3 rows? Better: 5 mini 2-card diptychs side-by-side in 1920px wide banner? Even cleaner: 2 rows (3 diptychs top, 2 diptychs bottom centered)!)
    cw = 280
    ch = round(2868 * cw / 1320)
    sgap = 10
    pair_w = cw * 2 + sgap
    pad = 44
    col_gap = 36
    row_gap = 66
    hw = pad * 2 + pair_w * 3 + col_gap * 2
    hh = 160 + ch * 2 + row_gap + 96
    hero = Image.new("RGB", (hw, hh), "#0F1115")
    hd = ImageDraw.Draw(hero)
    hd.text((pad, 34), "appstore-screenshot-kit  ·  Real Blender 3D + 5 Dynamic Spread Presets", font=fnt(42, True), fill="#F8FAFC")
    hd.text((pad, 92), "Pinterest · Apple Design Award 레퍼런스 기반 2장 경계 횡단 스프레드 · 상하 S커브 · 돌출 위젯 · Cycles 3D 티타늄 목업", font=fnt(24), fill="#94A3B8")

    # Top row: 3 pairs; Bottom row: 2 pairs centered
    for i, (label, im0, im1) in enumerate(hero_pairs):
        if i < 3:
            rx = pad + i * (pair_w + col_gap)
            ry = 160
        else:
            b_idx = i - 3
            row2_w = pair_w * 2 + col_gap
            rx = (hw - row2_w) // 2 + b_idx * (pair_w + col_gap)
            ry = 160 + ch + row_gap
        hero.paste(im0.resize((cw, ch), Image.Resampling.LANCZOS), (rx, ry))
        hero.paste(im1.resize((cw, ch), Image.Resampling.LANCZOS), (rx + cw + sgap, ry))
        hd.text((rx + 4, ry + ch + 14), label, font=fnt(22, True), fill="#E2E8F0")

    hero_path = OUT_DIR / "hero-5-concepts.png"
    hero.save(hero_path, "PNG", optimize=True)
    print(f"GENERATED {hero_path.relative_to(ROOT)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
