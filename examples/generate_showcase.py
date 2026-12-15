#!/usr/bin/env python3
"""Generate 5 deterministic App Store screenshot showcase strips using synthetic mock iOS UIs.

Zero private app data: every in-app UI is synthesized in pure Pillow at native 1320x2868
and composed through `screenshot_kit.compositor.compose_family(..., preset=...)`.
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
    # Signal bars + battery outline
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


# --- 1. FolioNote (Warm Editorial Reading & Notes App) ---
def make_folionote_screens(base: Path) -> list[Path]:
    paths: list[Path] = []
    # Screen 1: Highlighted quote reader
    im = Image.new("RGB", (RAW_W, RAW_H), "#FCFBF7")
    d = ImageDraw.Draw(im)
    draw_status_bar(d, dark=False)
    d.text((76, 178), "서재  ·  읽는 중", font=fnt(34, True), fill="#C4552D")
    d.text((76, 234), "사유의 기술", font=fnt(74, True), fill="#1F1D1A")
    d.text((76, 330), "3장 · 집중의 리듬  |  68% 읽음", font=fnt(34), fill="#7A7267")
    d.line((76, 402, RAW_W - 76, 402), fill="#E9E3D8", width=3)

    d.rounded_rectangle((76, 448, RAW_W - 76, 860), radius=34, fill="#F5EDE1")
    d.rounded_rectangle((76, 448, 96, 860), radius=10, fill="#C4552D")
    d.text((130, 492), "“좋은 도구는 사용법을 설명하지 않는다.", font=fnt(44, True), fill="#26211D")
    d.text((130, 560), "열자마자 다음 행동이 보일 뿐이다.”", font=fnt(44, True), fill="#26211D")
    d.text((130, 650), "메모: 온보딩 3단계를 1화면으로 줄인 뒤", font=fnt(34), fill="#6B5E52")
    d.text((130, 704), "첫 문장 저장까지 걸리는 시간이 절반으로 줄었다.", font=fnt(34), fill="#6B5E52")
    d.rounded_rectangle((130, 774, 330, 824), radius=25, fill="#FFFFFF")
    d.text((160, 784), "#제품설계", font=fnt(28, True), fill="#C4552D")

    body_lines = [
        "매일 쏟아지는 글 중에서 정작 일주일 뒤에도",
        "기억나는 문장은 손에 꼽습니다. 밑줄을 그은 뒤",
        "한 줄 감상을 바로 붙여 두면 검색할 때 맥락이",
        "그대로 되살아납니다.",
        "",
        "• 폴더 대신 태그 2개로 자동 묶기",
        "• 오프라인에서도 전문 검색 0.1초 이내",
        "• Markdown과 PDF로 한 번에 내보내기",
    ]
    y = 928
    for ln in body_lines:
        d.text((84, y), ln, font=fnt(40), fill="#2C2925")
        y += 72

    # Card stack preview
    d.rounded_rectangle((76, 1580, RAW_W - 76, 2060), radius=34, fill="#FFFFFF", outline="#E8E1D5", width=3)
    d.text((120, 1628), "연결된 노트 3건", font=fnt(38, True), fill="#1F1D1A")
    for idx, (nt, tag) in enumerate([("디자인 시스템 타이포 원칙", "읽기 메모"), ("주간 회고 템플릿 v4", "루틴"), ("인디 앱 출시 체크리스트", "프로젝트")]):
        ry = 1710 + idx * 108
        d.rounded_rectangle((120, ry, RAW_W - 120, ry + 86), radius=20, fill="#F8F5EE")
        d.text((152, ry + 22), nt, font=fnt(34, True), fill="#2A2622")
        d.text((RAW_W - 310, ry + 24), tag, font=fnt(28), fill="#8A7E70")
    draw_tab_bar(d, ["서재", "노트", "태그", "설정"], 0, dark=False, accent="#C4552D")
    p1 = base / "01-reader-raw.png"
    im.save(p1, "PNG")
    paths.append(p1)

    # Screen 2: Tag & Collections Grid
    im2 = Image.new("RGB", (RAW_W, RAW_H), "#FCFBF7")
    d2 = ImageDraw.Draw(im2)
    draw_status_bar(d2, dark=False)
    d2.text((76, 178), "문장 아카이브", font=fnt(72, True), fill="#1F1D1A")
    d2.rounded_rectangle((76, 290, RAW_W - 76, 384), radius=26, fill="#F1ECE2")
    d2.text((118, 316), "검색어 또는 #태그 입력...", font=fnt(34), fill="#8D8377")
    cards = [
        ("제품 설계", "42 문장", "#FCECE4", "#C4552D"),
        ("개발 회고", "28 문장", "#EBF3EE", "#2F6F4E"),
        ("마케팅 카피", "19 문장", "#EDF1F8", "#2B5B9E"),
        ("경제 · 투자", "35 문장", "#F4EEF8", "#6D3E91"),
    ]
    for idx, (ct, cnt, bgc, acc) in enumerate(cards):
        col = idx % 2
        row = idx // 2
        x0 = 76 + col * 598
        y0 = 438 + row * 340
        d2.rounded_rectangle((x0, y0, x0 + 570, y0 + 306), radius=34, fill=bgc)
        d2.rounded_rectangle((x0 + 34, y0 + 34, x0 + 186, y0 + 84), radius=24, fill="#FFFFFF")
        d2.text((x0 + 58, y0 + 44), cnt, font=fnt(26, True), fill=acc)
        d2.text((x0 + 34, y0 + 140), ct, font=fnt(48, True), fill="#1F1D1A")
        d2.text((x0 + 34, y0 + 216), "최근 수정 · 오늘", font=fnt(28), fill="#6B6258")

    d2.text((76, 1166), "오늘 다시 볼 문장", font=fnt(44, True), fill="#1F1D1A")
    for idx, (q, src) in enumerate([
        ("측정할 수 없는 자동화는 개선할 수 없다.", "시스템 사고 노트"),
        ("작은 실험을 매일 기록하면 방향이 선명해진다.", "1인 개발 일지"),
        ("덜어낼수록 핵심 가치가 또렷하게 보인다.", "미니멀 디자인"),
    ]):
        ry = 1254 + idx * 246
        d2.rounded_rectangle((76, ry, RAW_W - 76, ry + 216), radius=30, fill="#FFFFFF", outline="#E7E0D4", width=3)
        d2.text((118, ry + 42), q, font=fnt(38, True), fill="#221F1B")
        d2.text((118, ry + 128), src, font=fnt(30), fill="#857A6D")
    draw_tab_bar(d2, ["서재", "노트", "태그", "설정"], 2, dark=False, accent="#C4552D")
    p2 = base / "02-archive-raw.png"
    im2.save(p2, "PNG")
    paths.append(p2)

    # Screen 3: Export & Sync Dark Card
    im3 = Image.new("RGB", (RAW_W, RAW_H), "#1B1D1A")
    d3 = ImageDraw.Draw(im3)
    draw_status_bar(d3, dark=True)
    d3.text((76, 178), "내보내기 · 동기화", font=fnt(70, True), fill="#FAF8F2")
    d3.text((76, 272), "모든 기기에서 오프라인으로 안전하게 보관", font=fnt(34), fill="#A3A69E")
    for idx, (title, sub, badge) in enumerate([
        ("Markdown 일괄 내보내기", "Obsidian · Notion 바로 호환", "즉시 생성"),
        ("iCloud 종단간 동기화", "iPhone · iPad · Mac 실시간 반영", "연결됨"),
        ("주간 요약 PDF 리포트", "밑줄 24개 · 메모 11개 자동 편집", "준비됨"),
    ]):
        ry = 380 + idx * 270
        d3.rounded_rectangle((76, ry, RAW_W - 76, ry + 232), radius=34, fill="#262924", outline="#383C35", width=3)
        d3.text((120, ry + 46), title, font=fnt(44, True), fill="#FAF8F2")
        d3.text((120, ry + 116), sub, font=fnt(32), fill="#A6AAA2")
        d3.rounded_rectangle((RAW_W - 310, ry + 48, RAW_W - 116, ry + 106), radius=29, fill="#C4552D")
        d3.text((RAW_W - 274, ry + 60), badge, font=fnt(28, True), fill="#FFFFFF")
    d3.rounded_rectangle((76, 1240, RAW_W - 76, 1740), radius=36, fill="#232621", outline="#383C35", width=3)
    d3.text((120, 1292), "로컬 보관 용량", font=fnt(38, True), fill="#FAF8F2")
    d3.text((120, 1364), "18.4 MB", font=fnt(82, True), fill="#E9B872")
    d3.text((120, 1480), "노트 412건 · 이미지 64장 · 오프라인 색인 완료", font=fnt(32), fill="#A6AAA2")
    d3.rounded_rectangle((120, 1574, RAW_W - 120, 1664), radius=45, fill="#FAF8F2")
    d3.text((430, 1598), "지금 백업 파일 저장", font=fnt(38, True), fill="#1B1D1A")
    draw_tab_bar(d3, ["서재", "노트", "태그", "설정"], 3, dark=True, accent="#E9B872")
    p3 = base / "03-export-raw.png"
    im3.save(p3, "PNG")
    paths.append(p3)
    return paths


# --- 2. PulseMetrics (Obsidian Pro Telemetry App) ---
def make_pulsemetrics_screens(base: Path) -> list[Path]:
    paths: list[Path] = []
    # Screen 1: Latency Dashboard
    im = Image.new("RGB", (RAW_W, RAW_H), "#0B0F17")
    d = ImageDraw.Draw(im)
    draw_status_bar(d, dark=True)
    d.text((76, 178), "PRODUCTION · US-EAST", font=fnt(30, True), fill="#34D399")
    d.text((76, 228), "API 클러스터 상태", font=fnt(68, True), fill="#F8FAFC")

    # Hero KPI row
    for idx, (lbl, val, col) in enumerate([("가동률", "99.98%", "#34D399"), ("P95 응답", "14.2ms", "#38BDF8")]):
        x0 = 76 + idx * 598
        d.rounded_rectangle((x0, 344, x0 + 570, 566), radius=34, fill="#131B29", outline="#22304A", width=3)
        d.text((x0 + 38, 384), lbl, font=fnt(32), fill="#94A3B8")
        d.text((x0 + 38, 446), val, font=fnt(72, True), fill=col)

    # Sparkline card
    d.rounded_rectangle((76, 608, RAW_W - 76, 1260), radius=36, fill="#131B29", outline="#22304A", width=3)
    d.text((120, 654), "실시간 응답 시간 (최근 1시간)", font=fnt(38, True), fill="#F8FAFC")
    for gy in range(780, 1180, 95):
        d.line((120, gy, RAW_W - 120, gy), fill="#1E293B", width=2)
    pts = []
    for i in range(18):
        px = 126 + i * 62
        py = 1020 - int(math.sin(i * 0.65) * 95 + (i % 4) * 28)
        pts.append((px, py))
    d.line(pts, fill="#38BDF8", width=9)
    for px, py in pts[::3]:
        d.ellipse((px - 10, py - 10, px + 10, py + 10), fill="#34D399")

    # Live endpoints
    d.text((76, 1320), "주요 엔드포인트", font=fnt(42, True), fill="#F8FAFC")
    for idx, (ep, ms, ok) in enumerate([
        ("POST /v2/translate", "12 ms", "200 OK"),
        ("GET  /v2/catalog", "8 ms", "200 OK"),
        ("POST /v2/webhooks", "19 ms", "200 OK"),
        ("GET  /healthz", "3 ms", "200 OK"),
    ]):
        ry = 1404 + idx * 176
        d.rounded_rectangle((76, ry, RAW_W - 76, ry + 148), radius=28, fill="#131B29", outline="#1F2C44", width=2)
        d.text((118, ry + 34), ep, font=fnt(34, True), fill="#E2E8F0")
        d.text((118, ry + 88), f"응답 {ms}  ·  오류율 0.00%", font=fnt(28), fill="#64748B")
        d.rounded_rectangle((RAW_W - 290, ry + 44, RAW_W - 114, ry + 104), radius=28, fill="#0D3B2E")
        d.text((RAW_W - 260, ry + 56), ok, font=fnt(28, True), fill="#34D399")
    draw_tab_bar(d, ["개요", "트레이스", "알림", "노드"], 0, dark=True, accent="#34D399")
    p1 = base / "01-telemetry-raw.png"
    im.save(p1, "PNG")
    paths.append(p1)

    # Screen 2: Incident Alert & Diff
    im2 = Image.new("RGB", (RAW_W, RAW_H), "#0B0F17")
    d2 = ImageDraw.Draw(im2)
    draw_status_bar(d2, dark=True)
    d2.text((76, 178), "INCIDENT GUARD", font=fnt(30, True), fill="#F59E0B")
    d2.text((76, 228), "이상 징후 즉시 감지", font=fnt(68, True), fill="#F8FAFC")
    d2.rounded_rectangle((76, 350, RAW_W - 76, 760), radius=36, fill="#221912", outline="#78350F", width=3)
    d2.text((120, 398), "WARN · 메모리 사용량 84% 도달", font=fnt(40, True), fill="#FBBF24")
    d2.text((120, 472), "worker-eu-west-02 · 2분 전 감지", font=fnt(32), fill="#D6D3D1")
    d2.text((120, 546), "자동 조치: 대기 큐 분산 및 캐시 정리 완료", font=fnt(34, True), fill="#34D399")
    d2.rounded_rectangle((120, 634, 520, 712), radius=36, fill="#34D399")
    d2.text((178, 654), "정상 복구 확인됨", font=fnt(34, True), fill="#0B0F17")

    for idx, (node, cpu, mem) in enumerate([("api-core-01", 28, 44), ("api-core-02", 34, 48), ("worker-01", 62, 71), ("db-replica", 21, 53)]):
        ry = 824 + idx * 240
        d2.rounded_rectangle((76, ry, RAW_W - 76, ry + 206), radius=30, fill="#131B29", outline="#22304A", width=2)
        d2.text((118, ry + 34), node, font=fnt(38, True), fill="#F8FAFC")
        d2.text((RAW_W - 340, ry + 38), f"CPU {cpu}%  MEM {mem}%", font=fnt(28), fill="#94A3B8")
        d2.rounded_rectangle((118, ry + 118, RAW_W - 118, ry + 152), radius=17, fill="#1E293B")
        bar_w = round((RAW_W - 236) * (mem / 100.0))
        d2.rounded_rectangle((118, ry + 118, 118 + bar_w, ry + 152), radius=17, fill="#38BDF8" if mem < 70 else "#F59E0B")
    draw_tab_bar(d2, ["개요", "트레이스", "알림", "노드"], 2, dark=True, accent="#34D399")
    p2 = base / "02-alerts-raw.png"
    im2.save(p2, "PNG")
    paths.append(p2)

    # Screen 3: Structured Log Stream
    im3 = Image.new("RGB", (RAW_W, RAW_H), "#0B0F17")
    d3 = ImageDraw.Draw(im3)
    draw_status_bar(d3, dark=True)
    d3.text((76, 178), "LIVE LOG STREAM", font=fnt(30, True), fill="#38BDF8")
    d3.text((76, 228), "요청별 트레이스 추적", font=fnt(68, True), fill="#F8FAFC")
    logs = [
        ("00:14:02", "INFO", "req_98a2  POST /v2/jobs   201  11ms", "#34D399"),
        ("00:14:03", "INFO", "req_98a3  GET  /v2/plan   200   6ms", "#34D399"),
        ("00:14:04", "INFO", "req_98a4  POST /v2/push   200  18ms", "#38BDF8"),
        ("00:14:05", "WARN", "req_98a5  retry=1 backoff 120ms", "#FBBF24"),
        ("00:14:05", "INFO", "req_98a5  recovered       200  14ms", "#34D399"),
        ("00:14:07", "INFO", "req_98a6  GET  /healthz   200   2ms", "#34D399"),
    ]
    d3.rounded_rectangle((76, 350, RAW_W - 76, 1520), radius=36, fill="#0F1724", outline="#22304A", width=3)
    for idx, (ts, lvl, msg, col) in enumerate(logs):
        ry = 408 + idx * 174
        d3.text((118, ry), ts, font=fnt(28), fill="#64748B")
        d3.rounded_rectangle((280, ry - 4, 390, ry + 42), radius=12, fill="#1E293B")
        d3.text((302, ry + 2), lvl, font=fnt(26, True), fill=col)
        d3.text((118, ry + 58), msg, font=fnt(32, True), fill="#E2E8F0")
        if idx < len(logs) - 1:
            d3.line((118, ry + 132, RAW_W - 118, ry + 132), fill="#1E293B", width=2)
    draw_tab_bar(d3, ["개요", "트레이스", "알림", "노드"], 1, dark=True, accent="#34D399")
    p3 = base / "03-traces-raw.png"
    im3.save(p3, "PNG")
    paths.append(p3)
    return paths


# --- 3. FlowPay (Panoramic 3D Fintech App) ---
def make_flowpay_screens(base: Path) -> list[Path]:
    paths: list[Path] = []
    # Screen 1: Balance + Spending Breakdown
    im = Image.new("RGB", (RAW_W, RAW_H), "#F8FAFC")
    d = ImageDraw.Draw(im)
    draw_status_bar(d, dark=False)
    d.text((76, 174), "이번 달 총 자산", font=fnt(36), fill="#64748B")
    d.text((76, 232), "14,820,000원", font=fnt(78, True), fill="#0F172A")
    d.rounded_rectangle((76, 342, 420, 404), radius=31, fill="#DCFCE7")
    d.text((112, 356), "지난달 대비 +4.8%", font=fnt(30, True), fill="#15803D")

    # Virtual card
    d.rounded_rectangle((76, 454, RAW_W - 76, 940), radius=42, fill="#1E1B4B")
    d.text((128, 514), "FLOWPAY BLACK", font=fnt(32, True), fill="#A5B4FC")
    d.text((128, 636), "이번 달 지출  1,245,000원", font=fnt(48, True), fill="#FFFFFF")
    d.rounded_rectangle((128, 742, RAW_W - 128, 774), radius=16, fill="#312E81")
    d.rounded_rectangle((128, 742, 820, 774), radius=16, fill="#818CF8")
    d.text((128, 816), "예산 2,000,000원 중 62% 사용", font=fnt(32), fill="#C7D2FE")

    # Category spending
    d.text((76, 1018), "카테고리별 지출", font=fnt(44, True), fill="#0F172A")
    for idx, (cat, amt, pct, col) in enumerate([
        ("식비 · 카페", "412,000원", 0.72, "#4F46E5"),
        ("정기 구독", "189,000원", 0.38, "#0EA5E9"),
        ("교통 · 이동", "146,000원", 0.28, "#10B981"),
        ("쇼핑 · 생활", "498,000원", 0.85, "#F59E0B"),
    ]):
        ry = 1106 + idx * 188
        d.rounded_rectangle((76, ry, RAW_W - 76, ry + 158), radius=30, fill="#FFFFFF", outline="#E2E8F0", width=2)
        d.text((120, ry + 32), cat, font=fnt(38, True), fill="#0F172A")
        d.text((RAW_W - 360, ry + 34), amt, font=fnt(36, True), fill="#0F172A")
        d.rounded_rectangle((120, ry + 104, RAW_W - 120, ry + 128), radius=12, fill="#F1F5F9")
        d.rounded_rectangle((120, ry + 104, 120 + round((RAW_W - 240) * pct), ry + 128), radius=12, fill=col)
    draw_tab_bar(d, ["홈", "분석", "구독", "더보기"], 0, dark=False, accent="#4F46E5")
    p1 = base / "01-balance-raw.png"
    im.save(p1, "PNG")
    paths.append(p1)

    # Screen 2: Subscriptions Manager
    im2 = Image.new("RGB", (RAW_W, RAW_H), "#F8FAFC")
    d2 = ImageDraw.Draw(im2)
    draw_status_bar(d2, dark=False)
    d2.text((76, 178), "정기 구독 관리", font=fnt(72, True), fill="#0F172A")
    d2.text((76, 272), "이번 달 예정 결제 4건 · 68,900원", font=fnt(36), fill="#4F46E5")
    for idx, (svc, date, price, on) in enumerate([
        ("Cloud Storage 2TB", "매월 18일 결제", "14,000원", True),
        ("Music Family", "매월 21일 결제", "16,900원", True),
        ("Design Suite Pro", "매월 25일 결제", "24,000원", True),
        ("News Daily", "다음 달 해지 예정", "14,000원", False),
    ]):
        ry = 386 + idx * 252
        d2.rounded_rectangle((76, ry, RAW_W - 76, ry + 216), radius=34, fill="#FFFFFF", outline="#E2E8F0", width=2)
        d2.text((120, ry + 42), svc, font=fnt(42, True), fill="#0F172A")
        d2.text((120, ry + 114), f"{date}  ·  {price}", font=fnt(32), fill="#64748B")
        tcol = "#4F46E5" if on else "#CBD5E1"
        d2.rounded_rectangle((RAW_W - 240, ry + 78, RAW_W - 118, ry + 144), radius=33, fill=tcol)
        kx = RAW_W - 178 if on else RAW_W - 234
        d2.ellipse((kx, ry + 84, kx + 54, ry + 138), fill="#FFFFFF")
    draw_tab_bar(d2, ["홈", "분석", "구독", "더보기"], 2, dark=False, accent="#4F46E5")
    p2 = base / "02-subs-raw.png"
    im2.save(p2, "PNG")
    paths.append(p2)

    # Screen 3: Smart Budget Goals
    im3 = Image.new("RGB", (RAW_W, RAW_H), "#F8FAFC")
    d3 = ImageDraw.Draw(im3)
    draw_status_bar(d3, dark=False)
    d3.text((76, 178), "자동 저축 목표", font=fnt(72, True), fill="#0F172A")
    d3.rounded_rectangle((76, 316, RAW_W - 76, 860), radius=40, fill="#EEF2FF", outline="#C7D2FE", width=3)
    d3.text((124, 376), "도쿄 여행 비상금", font=fnt(48, True), fill="#1E1B4B")
    d3.text((124, 464), "2,150,000원 / 2,500,000원", font=fnt(44, True), fill="#4F46E5")
    d3.rounded_rectangle((124, 574, RAW_W - 124, 622), radius=24, fill="#FFFFFF")
    d3.rounded_rectangle((124, 574, 1020, 622), radius=24, fill="#4F46E5")
    d3.text((124, 680), "86% 달성 · 매주 월요일 10만원 자동 이체", font=fnt(34), fill="#4338CA")
    for idx, (gname, gpct) in enumerate([("맥북 업그레이드", 64), ("비상금 6개월치", 92), ("연말 세금 적립", 48)]):
        ry = 930 + idx * 236
        d3.rounded_rectangle((76, ry, RAW_W - 76, ry + 200), radius=32, fill="#FFFFFF", outline="#E2E8F0", width=2)
        d3.text((120, ry + 38), gname, font=fnt(40, True), fill="#0F172A")
        d3.text((RAW_W - 220, ry + 40), f"{gpct}%", font=fnt(40, True), fill="#4F46E5")
        d3.rounded_rectangle((120, ry + 124, RAW_W - 120, ry + 154), radius=15, fill="#F1F5F9")
        d3.rounded_rectangle((120, ry + 124, 120 + round((RAW_W - 240) * gpct / 100), ry + 154), radius=15, fill="#10B981")
    draw_tab_bar(d3, ["홈", "분석", "구독", "더보기"], 1, dark=False, accent="#4F46E5")
    p3 = base / "03-goals-raw.png"
    im3.save(p3, "PNG")
    paths.append(p3)
    return paths


# --- 4. Dayloop (Pastel Aurora Habit Tracker) ---
def make_dayloop_screens(base: Path) -> list[Path]:
    paths: list[Path] = []
    # Screen 1: Daily Routine Check-ins
    im = Image.new("RGB", (RAW_W, RAW_H), "#FDFCFF")
    d = ImageDraw.Draw(im)
    draw_status_bar(d, dark=False)
    d.text((76, 176), "오늘의 루틴", font=fnt(74, True), fill="#1E1B2E")
    d.text((76, 272), "5개 중 4개 완료  ·  연속 18일째", font=fnt(36, True), fill="#7C3AED")
    habits = [
        ("물 2L 마시기", "아침 · 완료됨", "#EDE9FE", "#7C3AED", True),
        ("원서 20분 읽기", "오전 · 완료됨", "#DCFCE7", "#15803D", True),
        ("30분 가볍게 달리기", "오후 · 완료됨", "#E0F2FE", "#0369A1", True),
        ("취침 전 스트레칭", "저녁 · 예정", "#FEF3C7", "#B45309", False),
    ]
    for idx, (hname, meta, bgc, acc, done) in enumerate(habits):
        ry = 376 + idx * 256
        d.rounded_rectangle((76, ry, RAW_W - 76, ry + 220), radius=38, fill=bgc)
        d.ellipse((118, ry + 66, 206, ry + 154), fill=acc if done else "#FFFFFF", outline=acc, width=6)
        if done:
            d.text((146, ry + 84), "V", font=fnt(40, True), fill="#FFFFFF")
        d.text((246, ry + 56), hname, font=fnt(44, True), fill="#1E1B2E")
        d.text((246, ry + 124), meta, font=fnt(32), fill="#5B556E")
    draw_tab_bar(d, ["오늘", "스트릭", "통계", "프로필"], 0, dark=False, accent="#7C3AED")
    p1 = base / "01-routine-raw.png"
    im.save(p1, "PNG")
    paths.append(p1)

    # Screen 2: Streak Heatmap
    im2 = Image.new("RGB", (RAW_W, RAW_H), "#FDFCFF")
    d2 = ImageDraw.Draw(im2)
    draw_status_bar(d2, dark=False)
    d2.text((76, 176), "12월 스트릭", font=fnt(74, True), fill="#1E1B2E")
    d2.rounded_rectangle((76, 306, RAW_W - 76, 1180), radius=42, fill="#F5F3FF", outline="#DDD6FE", width=3)
    d2.text((120, 356), "달성률 91%  ·  최장 24일 연속", font=fnt(40, True), fill="#6D28D9")
    shades = ["#EDE9FE", "#C4B5FD", "#A78BFA", "#7C3AED"]
    for row in range(5):
        for col in range(7):
            x0 = 128 + col * 154
            y0 = 468 + row * 130
            lvl = (row * 3 + col * 2 + 1) % 4
            d2.rounded_rectangle((x0, y0, x0 + 124, y0 + 104), radius=24, fill=shades[lvl])
    d2.rounded_rectangle((76, 1246, RAW_W - 76, 1680), radius=38, fill="#FFFFFF", outline="#E9E5F5", width=3)
    d2.text((120, 1296), "가장 꾸준한 시간대", font=fnt(38, True), fill="#1E1B2E")
    d2.text((120, 1368), "오전 7시 30분", font=fnt(68, True), fill="#7C3AED")
    d2.text((120, 1480), "평일 아침 루틴 완료율이 주말보다 24% 높아요.", font=fnt(34), fill="#5B556E")
    draw_tab_bar(d2, ["오늘", "스트릭", "통계", "프로필"], 1, dark=False, accent="#7C3AED")
    p2 = base / "02-streak-raw.png"
    im2.save(p2, "PNG")
    paths.append(p2)

    # Screen 3: Focus Timer Ring
    im3 = Image.new("RGB", (RAW_W, RAW_H), "#FDFCFF")
    d3 = ImageDraw.Draw(im3)
    draw_status_bar(d3, dark=False)
    d3.text((76, 176), "집중 타이머", font=fnt(74, True), fill="#1E1B2E")
    cx, cy, r = RAW_W // 2, 920, 360
    d3.ellipse((cx - r, cy - r, cx + r, cy + r), outline="#EDE9FE", width=44)
    d3.arc((cx - r, cy - r, cx + r, cy + r), start=-90, end=195, fill="#7C3AED", width=44)
    d3.text((cx - 190, cy - 82), "18:40", font=fnt(128, True), fill="#1E1B2E")
    d3.text((cx - 120, cy + 72), "원서 20분 읽기", font=fnt(38), fill="#6D28D9")
    d3.rounded_rectangle((220, 1420, RAW_W - 220, 1550), radius=65, fill="#7C3AED")
    d3.text((488, 1456), "잠시 멈추기", font=fnt(44, True), fill="#FFFFFF")
    draw_tab_bar(d3, ["오늘", "스트릭", "통계", "프로필"], 2, dark=False, accent="#7C3AED")
    p3 = base / "03-timer-raw.png"
    im3.save(p3, "PNG")
    paths.append(p3)
    return paths


# --- 5. VeloTrack (Swiss Bold Workout App) ---
def make_velotrack_screens(base: Path) -> list[Path]:
    paths: list[Path] = []
    # Screen 1: GPS Route + Live Pace
    im = Image.new("RGB", (RAW_W, RAW_H), "#0F172A")
    d = ImageDraw.Draw(im)
    draw_status_bar(d, dark=True)
    d.text((76, 174), "HAN RIVER LOOP · 10.2 KM", font=fnt(32, True), fill="#A3E635")
    d.text((76, 224), "42:18", font=fnt(118, True), fill="#FFFFFF")
    # Stylized map canvas
    d.rounded_rectangle((76, 404, RAW_W - 76, 1280), radius=36, fill="#1E293B", outline="#334155", width=3)
    for gx in range(140, RAW_W - 100, 160):
        d.line((gx, 410, gx, 1274), fill="#263449", width=2)
    for gy in range(470, 1270, 160):
        d.line((82, gy, RAW_W - 82, gy), fill="#263449", width=2)
    route = [(210, 1080), (340, 860), (540, 740), (740, 820), (960, 620), (1090, 560)]
    d.line(route, fill="#A3E635", width=18)
    d.ellipse((190, 1060, 230, 1100), fill="#38BDF8")
    d.ellipse((1070, 540, 1110, 580), fill="#FACC15")

    for idx, (k, v) in enumerate([("평균 페이스", "4'08\""), ("심박수", "158 bpm"), ("고도 상승", "+84 m")]):
        x0 = 76 + idx * 398
        d.rounded_rectangle((x0, 1344, x0 + 374, 1590), radius=30, fill="#1E293B")
        d.text((x0 + 32, 1384), k, font=fnt(30), fill="#94A3B8")
        d.text((x0 + 32, 1456), v, font=fnt(52, True), fill="#FFFFFF")
    draw_tab_bar(d, ["기록", "코스", "구간", "설정"], 1, dark=True, accent="#A3E635")
    p1 = base / "01-route-raw.png"
    im.save(p1, "PNG")
    paths.append(p1)

    # Screen 2: Split Pace Table
    im2 = Image.new("RGB", (RAW_W, RAW_H), "#0F172A")
    d2 = ImageDraw.Draw(im2)
    draw_status_bar(d2, dark=True)
    d2.text((76, 174), "KM SPLITS", font=fnt(32, True), fill="#38BDF8")
    d2.text((76, 224), "구간별 페이스", font=fnt(74, True), fill="#FFFFFF")
    splits = [("1 km", "4'16\"", 0.72), ("2 km", "4'11\"", 0.78), ("3 km", "4'06\"", 0.85), ("4 km", "4'02\"", 0.92), ("5 km", "3'58\"", 0.98)]
    for idx, (km, pace, ratio) in enumerate(splits):
        ry = 374 + idx * 214
        d2.rounded_rectangle((76, ry, RAW_W - 76, ry + 180), radius=28, fill="#1E293B")
        d2.text((120, ry + 36), km, font=fnt(40, True), fill="#94A3B8")
        d2.text((310, ry + 34), pace, font=fnt(44, True), fill="#FFFFFF")
        d2.rounded_rectangle((540, ry + 64, RAW_W - 120, ry + 110), radius=23, fill="#0F172A")
        d2.rounded_rectangle((540, ry + 64, 540 + round((RAW_W - 660) * ratio), ry + 110), radius=23, fill="#A3E635" if ratio > 0.9 else "#38BDF8")
    draw_tab_bar(d2, ["기록", "코스", "구간", "설정"], 2, dark=True, accent="#A3E635")
    p2 = base / "02-splits-raw.png"
    im2.save(p2, "PNG")
    paths.append(p2)

    # Screen 3: Weekly Summary
    im3 = Image.new("RGB", (RAW_W, RAW_H), "#FFFFFF")
    d3 = ImageDraw.Draw(im3)
    draw_status_bar(d3, dark=False)
    d3.text((76, 174), "WEEKLY VOLUME", font=fnt(32, True), fill="#1D4ED8")
    d3.text((76, 224), "이번 주 38.4 km", font=fnt(76, True), fill="#0F172A")
    bars = [("월", 0.45), ("화", 0.72), ("수", 0.30), ("목", 0.88), ("금", 0.52), ("토", 1.00), ("일", 0.40)]
    d3.rounded_rectangle((76, 366, RAW_W - 76, 1140), radius=36, fill="#F1F5F9")
    for idx, (day, val) in enumerate(bars):
        bx = 148 + idx * 156
        bh = round(540 * val)
        d3.rounded_rectangle((bx, 980 - bh, bx + 92, 980), radius=22, fill="#1D4ED8" if val >= 0.85 else "#93C5FD")
        d3.text((bx + 26, 1018), day, font=fnt(34, True), fill="#334155")
    d3.rounded_rectangle((76, 1210, RAW_W - 76, 1620), radius=36, fill="#0F172A")
    d3.text((124, 1272), "월간 목표 150 km", font=fnt(40, True), fill="#94A3B8")
    d3.text((124, 1352), "74% 완료 · 39 km 남음", font=fnt(54, True), fill="#A3E635")
    d3.rounded_rectangle((124, 1478, RAW_W - 124, 1524), radius=23, fill="#1E293B")
    d3.rounded_rectangle((124, 1478, 920, 1524), radius=23, fill="#A3E635")
    draw_tab_bar(d3, ["기록", "코스", "구간", "설정"], 0, dark=False, accent="#1D4ED8")
    p3 = base / "03-weekly-raw.png"
    im3.save(p3, "PNG")
    paths.append(p3)
    return paths


CONCEPTS = [
    {
        "file": "concept-01-warm-editorial.png",
        "preset": "warm-editorial",
        "app_name": "FolioNote",
        "subtitle": "Warm Editorial  ·  독서·문장 수집 노트 앱 예시",
        "maker": make_folionote_screens,
        "pages": [
            {"slug": "01-reader", "route": "reader"},
            {"slug": "02-archive", "route": "archive"},
            {"slug": "03-export", "route": "export", "dark": True},
        ],
        "copy": {
            "01-reader": ["밑줄 그은 문장,\n바로 내 생각까지.", "책 속 문장에 메모를 붙여 두면 언제든 맥락이 살아납니다."],
            "02-archive": ["폴더 없이,\n태그로 한눈에.", "흩어진 독서 기록을 주제별로 자동 정리합니다."],
            "03-export": ["어디서나 열리는,\n나만의 서재.", "오프라인 검색과 Markdown 내보내기를 바로 지원합니다."],
        },
    },
    {
        "file": "concept-02-obsidian-pro.png",
        "preset": "obsidian-pro",
        "app_name": "PulseMetrics",
        "subtitle": "Obsidian Pro  ·  개발자 서버 모니터링 앱 예시",
        "maker": make_pulsemetrics_screens,
        "pages": [
            {"slug": "01-telemetry", "route": "telemetry"},
            {"slug": "02-alerts", "route": "alerts"},
            {"slug": "03-traces", "route": "traces"},
        ],
        "copy": {
            "01-telemetry": ["서버 응답 속도,\n손안에서 실시간으로.", "가동률과 P95 지연을 한 화면에서 바로 확인하세요."],
            "02-alerts": ["장애가 커지기 전,\n즉시 자동 알림.", "임계치 도달 시 원인과 복구 상태를 바로 알려줍니다."],
            "03-traces": ["요청 하나까지,\n끊김 없이 추적.", "로그 스트림과 재시도 이력을 필터로 빠르게 찾습니다."],
        },
    },
    {
        "file": "concept-03-panoramic-3d.png",
        "preset": "panoramic-3d",
        "app_name": "FlowPay",
        "subtitle": "Panoramic 3D Tilt + Callout  ·  핀테크 자산 관리 앱 예시",
        "maker": make_flowpay_screens,
        "pages": [
            {"slug": "01-balance", "route": "balance"},
            {"slug": "02-subs", "route": "subs"},
            {"slug": "03-goals", "route": "goals"},
        ],
        "copy": {
            "01-balance": ["이번 달 흐름,\n한눈에 정리.", "자산 변동과 카테고리별 지출을 자동으로 묶어 보여줍니다."],
            "02-subs": ["잊고 있던 구독,\n미리 챙기세요.", "예정 결제일과 금액을 한곳에서 켜고 끌 수 있습니다."],
            "03-goals": ["목표 저축도,\n규칙대로 자동화.", "여행부터 비상금까지 매주 원하는 만큼 차곡차곡 모읍니다."],
        },
        "preset_callouts": {
            "01-balance": [76, 454, 1244, 940],
        },
    },
    {
        "file": "concept-04-pastel-aurora.png",
        "preset": "pastel-aurora",
        "app_name": "Dayloop",
        "subtitle": "Pastel Aurora  ·  루틴·습관 트래커 앱 예시",
        "maker": make_dayloop_screens,
        "pages": [
            {"slug": "01-routine", "route": "routine"},
            {"slug": "02-streak", "route": "streak"},
            {"slug": "03-timer", "route": "timer"},
        ],
        "copy": {
            "01-routine": ["부담 없는 하루,\n가볍게 체크.", "아침부터 저녁까지 작은 루틴을 기분 좋게 이어가세요."],
            "02-streak": ["쌓이는 기록이,\n꾸준함이 돼요.", "월간 히트맵으로 내 리듬과 가장 잘 맞는 시간대를 찾습니다."],
            "03-timer": ["딱 20분만,\n온전히 집중.", "복잡한 설정 없이 루틴과 연결된 타이머를 바로 켭니다."],
        },
    },
    {
        "file": "concept-05-swiss-bold.png",
        "preset": "swiss-bold",
        "app_name": "VeloTrack",
        "subtitle": "Swiss Bold Grid  ·  러닝·워크아웃 앱 예시",
        "maker": make_velotrack_screens,
        "pages": [
            {"slug": "01-route", "route": "route"},
            {"slug": "02-splits", "route": "splits"},
            {"slug": "03-weekly", "route": "weekly"},
        ],
        "copy": {
            "01-route": ["달린 코스 그대로,\n정확한 GPS 기록.", "실시간 페이스와 심박, 고도 변화를 한눈에 확인하세요."],
            "02-splits": ["1km 구간마다,\n또렷한 페이스 비교.", "어느 구간에서 속도가 붙었는지 바로 비교할 수 있습니다."],
            "03-weekly": ["이번 주 거리,\n목표까지 한 걸음.", "주간 볼륨과 월간 달성률을 군더더기 없이 보여줍니다."],
        },
    },
]


def build_strip(card_paths: list[Path], title: str, subtitle: str, out_path: Path) -> Image.Image:
    card_w = 540
    card_h = round(2868 * card_w / 1320)
    pad = 44
    gap = 32
    header_h = 136
    w = pad * 2 + card_w * len(card_paths) + gap * (len(card_paths) - 1)
    h = header_h + card_h + pad

    strip = Image.new("RGB", (w, h), "#F4F3EF")
    d = ImageDraw.Draw(strip)
    d.text((pad, 30), title, font=fnt(36, True), fill="#18181B")
    d.text((pad, 80), subtitle, font=fnt(24), fill="#64748B")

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
    hero_thumbs: list[tuple[str, str, Image.Image]] = []

    with tempfile.TemporaryDirectory() as td:
        tmp_root = Path(td)
        for idx, spec in enumerate(CONCEPTS, start=1):
            proj = tmp_root / f"concept-{idx}"
            raw_dir = proj / "fastlane/screenshots/ko/raw/iphone"
            raw_dir.mkdir(parents=True, exist_ok=True)
            spec["maker"](raw_dir)

            cfg_doc = {
                "schema_version": 2,
                "app_name": spec["app_name"],
                "bundle_id": f"com.example.{spec['app_name'].lower()}",
                "release_locales": ["ko"],
                "targets": {"iphone": [1320, 2868]},
                "theme": {"brand_label": spec["app_name"], "show_counter": True},
                "pages": spec["pages"],
                "copy": {"ko": spec["copy"]},
                "preset_callouts": spec.get("preset_callouts", {}),
            }
            cfg_path = proj / "fastlane/screenshot-copy.json"
            cfg_path.write_text(json.dumps(cfg_doc, ensure_ascii=False, indent=2), encoding="utf-8")
            config = load_project_config(cfg_path)

            m = compose_family(proj, config, "iphone", preset=spec["preset"])
            card_paths = [proj / c["path"] for c in m["cards"]]
            strip_path = OUT_DIR / spec["file"]
            build_strip(
                card_paths,
                f"Concept 0{idx} · {spec['app_name']}  (--preset {spec['preset']})",
                spec["subtitle"],
                strip_path,
            )
            with Image.open(card_paths[0]) as first_card:
                hero_thumbs.append((spec["preset"], spec["app_name"], first_card.convert("RGB")))
            print(f"GENERATED {strip_path.relative_to(ROOT)}")

    # Hero 5-up banner
    cw = 320
    ch = round(2868 * cw / 1320)
    pad = 40
    gap = 24
    hw = pad * 2 + cw * 5 + gap * 4
    hh = 152 + ch + 74
    hero = Image.new("RGB", (hw, hh), "#141619")
    hd = ImageDraw.Draw(hero)
    hd.text((pad, 34), "appstore-screenshot-kit  ·  5 Built-In Style Presets", font=fnt(40, True), fill="#F8FAFC")
    hd.text((pad, 90), "합성 인앱 UI로 바로 재현 가능한 5가지 앱스토어 스크린샷 컨셉 (100% 결정론 코드 생성)", font=fnt(24), fill="#94A3B8")
    for idx, (preset_name, app_name, img) in enumerate(hero_thumbs):
        x = pad + idx * (cw + gap)
        thumb = img.resize((cw, ch), Image.Resampling.LANCZOS)
        hero.paste(thumb, (x, 152))
        hd.text((x + 6, 152 + ch + 18), f"0{idx + 1} · {preset_name}", font=fnt(21, True), fill="#E2E8F0")
    hero_path = OUT_DIR / "hero-5-concepts.png"
    hero.save(hero_path, "PNG", optimize=True)
    print(f"GENERATED {hero_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
