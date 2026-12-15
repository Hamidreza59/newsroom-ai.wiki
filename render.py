"""Hand-laid architecture diagrams for newsroom-ai (SVG, then PNG via rsvg-convert).

Run from the wiki checkout:
    uv run --native-tls --with diagrams python render.py --repo ~/llm/newsroom-ai

`diagrams` is used only for its bundled AWS/GitHub/Cloudflare icon PNGs.
Needs `rsvg-convert` (brew install librsvg) for the 2x PNG export.
"""

from __future__ import annotations

import argparse
import base64
import os
import re
import subprocess
from html import escape
from pathlib import Path

import diagrams

HERE = Path(__file__).resolve().parent
RES = Path(diagrams.__file__).resolve().parent.parent / "resources"
REPO = Path(os.environ.get("NEWSROOM_REPO", "~/llm/newsroom-ai")).expanduser()
SUBTITLE = "Bits & Bulls  ·  Aeqora LLC  ·  updated 2026-12-14"
FONT = "'Helvetica Neue', Helvetica, Arial, sans-serif"
INK = "#232F3E"
MUTED = "#5F6B7A"

COLORS = {
    "user": ("#1565C0", None),
    "pipe": ("#E65100", None),
    "cicd": ("#6A1B9A", None),
    "data": ("#2E7D32", "6 4"),
    "ext": ("#6B7280", "2 4"),
    "retry": ("#E65100", "5 4"),
    "flow": ("#4a5565", None),
}

ICONS = {
    "aws": "aws/aws.png",
    "vpc": "aws/network/vpc.png",
    "subnet": "aws/network/public-subnet.png",
    "ec2": "aws/compute/ec2.png",
    "fargate": "aws/compute/fargate.png",
    "ecr": "aws/compute/ec2-container-registry.png",
    "s3": "aws/storage/simple-storage-service-s3.png",
    "sfn": "aws/integration/step-functions.png",
    "scheduler": "aws/integration/eventbridge-scheduler.png",
    "sns": "aws/integration/simple-notification-service-sns.png",
    "bedrock": "aws/ml/bedrock.png",
    "polly": "aws/ml/polly.png",
    "role": "aws/security/identity-and-access-management-iam-role.png",
    "ssm": "aws/management/systems-manager-parameter-store.png",
    "runcmd": "aws/management/systems-manager-run-command.png",
    "cw": "aws/management/cloudwatch.png",
    "budgets": "aws/cost/budgets.png",
    "cfn": "aws/management/cloudformation.png",
    "cloudshell": "aws/devtools/cloudshell.png",
    "github": "onprem/vcs/github.png",
    "actions": "onprem/ci/github-actions.png",
    "cloudflare": "saas/cdn/cloudflare.png",
    "users": "onprem/client/users.png",
    "user": "onprem/client/user.png",
    "docker": "onprem/container/docker.png",
    "nextjs": "programming/framework/nextjs.png",
    "fastapi": "programming/framework/fastapi.png",
}


def data_uri(key: str) -> str:
    raw = (RES / ICONS[key]).read_bytes()
    return "data:image/png;base64," + base64.b64encode(raw).decode()


class Svg:
    def __init__(self, w: int, h: int, title: str):
        self.w, self.h, self.title = w, h, title
        self.body: list[str] = []
        self.kinds: set[str] = set()

    def add(self, s: str) -> None:
        self.body.append(s)

    # ---- primitives -------------------------------------------------
    def text(self, x, y, s, size=13, fill=INK, anchor="middle", weight="400") -> None:
        self.add(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{escape(s)}</text>'
        )

    def label(self, cx, y, lines, size=13) -> None:
        for i, ln in enumerate(lines):
            self.text(cx, y + 18 + i * 16, ln, size=size, fill=INK if i == 0 else MUTED)

    def icon(self, cx, y, key, lines=(), size=64) -> None:
        self.add(
            f'<image x="{cx - size // 2}" y="{y}" width="{size}" height="{size}" '
            f'preserveAspectRatio="xMidYMid meet" href="{data_uri(key)}"/>'
        )
        self.label(cx, y + size, lines)

    def tile(self, cx, y, kind, lines=()) -> None:
        x = cx - 32
        if kind == "youtube":
            self.add(f'<rect x="{x}" y="{y + 10}" width="64" height="44" rx="12" fill="#FF0000"/>'
                     f'<path d="M{x + 26} {y + 21} L{x + 26} {y + 43} L{x + 45} {y + 32} Z" fill="#fff"/>')
        elif kind == "rss":
            self.add(f'<rect x="{x}" y="{y}" width="64" height="64" rx="14" fill="#F26522"/>'
                     f'<circle cx="{x + 18}" cy="{y + 46}" r="5" fill="#fff"/>'
                     f'<path d="M{x + 14} {y + 28} A22 22 0 0 1 {x + 36} {y + 50}" stroke="#fff" stroke-width="6" fill="none"/>'
                     f'<path d="M{x + 14} {y + 12} A38 38 0 0 1 {x + 52} {y + 50}" stroke="#fff" stroke-width="6" fill="none"/>')
        elif kind in ("yahoo", "zoho", "mcp"):
            fill, txt, fs = {"yahoo": ("#6001D2", "Y!", 30), "zoho": ("#C8202F", "Zoho", 19), "mcp": ("#00796B", "MCP", 20)}[kind]
            self.add(f'<rect x="{x}" y="{y}" width="64" height="64" rx="14" fill="{fill}"/>'
                     f'<text x="{cx}" y="{y + 40}" font-size="{fs}" font-weight="700" fill="#fff" text-anchor="middle">{txt}</text>')
        self.label(cx, y + 64, lines)

    def node(self, cx, cy, w, h, lines, color="#00796B", fill="#FFFFFF", dashed=False) -> None:
        da = ' stroke-dasharray="5 3"' if dashed else ""
        self.add(f'<rect x="{cx - w // 2}" y="{cy - h // 2}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{color}" stroke-width="1.5"{da}/>')
        n = len(lines)
        for i, ln in enumerate(lines):
            self.text(cx, cy + 4 - (n - 1) * 8 + i * 16, ln, size=13, fill=INK if i == 0 else MUTED)

    def group(self, x, y, w, h, title, kind="panel", tab=None, bottom=False) -> None:
        style = {
            "aws": ('fill="none" stroke="#232F3E" stroke-width="2"', 4),
            "region": ('fill="none" stroke="#00A4A6" stroke-width="1.5" stroke-dasharray="8 5"', 4),
            "vpc": ('fill="#FFFFFF" stroke="#8C4FFF" stroke-width="1.5"', 4),
            "subnet": ('fill="#F3F9EE" stroke="#7AA116" stroke-width="1.5"', 4),
            "ec2": ('fill="#FFFFFF" stroke="#ED7100" stroke-width="1.5" stroke-dasharray="6 4"', 6),
            "panel": ('fill="#F7F9FC" stroke="#C5CEDA" stroke-width="1.5"', 12),
            "soft": ('fill="#FFFFFF" stroke="#C5CEDA" stroke-width="1.5" stroke-dasharray="6 4"', 10),
        }[kind]
        attrs, rx = style
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" {attrs}/>')
        tx = x + 12
        ty = y + h - 34 if bottom else y + 6
        if tab:
            ts = 28 if tab != "aws" else 40
            self.add(f'<image x="{x + 10}" y="{ty}" width="{ts}" height="{28}" preserveAspectRatio="xMinYMid meet" href="{data_uri(tab)}"/>')
            tx = x + 10 + ts + 8
        self.text(tx, ty + 19, title, size=14, anchor="start", weight="600")

    # ---- connectors -------------------------------------------------
    def conn(self, pts, kind, badge=None, arrow="end", r=8) -> None:
        color, dash = COLORS[kind]
        self.kinds.add(kind)
        d = rounded(pts, r)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        ms = f' marker-start="url(#a-{kind}-s)"' if arrow in ("start", "both") else ""
        me = f' marker-end="url(#a-{kind})"' if arrow in ("end", "both") else ""
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2"{da}{ms}{me} stroke-linejoin="round"/>')
        if badge:
            n, seg, t, *off = badge
            dx, dy = off if off else (0, 0)
            (x1, y1), (x2, y2) = pts[seg], pts[seg + 1]
            bx, by = x1 + (x2 - x1) * t + dx, y1 + (y2 - y1) * t + dy
            self.badge(bx, by, n, color)

    def badge(self, x, y, n, color) -> None:
        self.add(f'<circle cx="{x}" cy="{y}" r="11" fill="{color}" stroke="#fff" stroke-width="2"/>'
                 f'<text x="{x}" y="{y + 4}" font-size="11" font-weight="700" fill="#fff" text-anchor="middle">{n}</text>')

    # ---- chrome -----------------------------------------------------
    def header(self) -> None:
        cell = 3
        rows, colors = bull_rows()
        x0, y0 = 40, 28
        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                if ch in colors:
                    self.add(f'<rect x="{x0 + c * cell}" y="{y0 + r * cell}" width="{cell}" height="{cell}" fill="{colors[ch]}"/>')
        self.text(100, 52, self.title, size=26, anchor="start", weight="700")
        self.text(100, 76, SUBTITLE, size=14, fill=MUTED, anchor="start")

    def key(self, x, y, w, items, cols=2, title="Flow") -> int:
        rows = (len(items) + cols - 1) // cols
        h = 48 + rows * 28
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#F7F9FC" stroke="#C5CEDA" stroke-width="1.5"/>')
        self.text(x + 16, y + 28, title, size=14, anchor="start", weight="600")
        cw = (w - 32) // cols
        for i, (n, kind, txt) in enumerate(items):
            cx = x + 16 + (i // rows) * cw
            cy = y + 56 + (i % rows) * 28
            self.badge(cx + 11, cy - 4, n, COLORS[kind][0])
            self.text(cx + 30, cy, txt, size=13, anchor="start")
        return y + h

    def legend(self, y, kinds=("user", "pipe", "cicd", "data", "ext")) -> None:
        names = {"user": "User traffic", "pipe": "Daily pipeline", "cicd": "CI/CD and admin",
                 "data": "Data and secrets", "ext": "External calls", "flow": "Graph flow"}
        self.add(f'<rect x="32" y="{y}" width="{self.w - 64}" height="44" rx="10" fill="#fff" stroke="#C5CEDA" stroke-width="1.5"/>')
        self.text(52, y + 27, "Legend", size=13, anchor="start", weight="600")
        x = 140
        for kind in kinds:
            color, dash = COLORS[kind]
            da = f' stroke-dasharray="{dash}"' if dash else ""
            self.add(f'<path d="M{x} {y + 22} H{x + 56}" stroke="{color}" stroke-width="2"{da} marker-end="url(#l-{kind})"/>')
            self.kinds.add(kind)
            self.text(x + 68, y + 27, names[kind], size=13, anchor="start")
            x += 220
        self.badge(x + 10, y + 22, "n", "#475569")
        self.text(x + 28, y + 27, "numbered step, see Flow", size=13, anchor="start")

    def render(self) -> str:
        defs = []
        for kind, (color, _) in COLORS.items():
            for mid, orient in ((f"a-{kind}", "auto"), (f"a-{kind}-s", "auto-start-reverse"), (f"l-{kind}", "auto")):
                defs.append(
                    f'<marker id="{mid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
                    f'markerUnits="userSpaceOnUse" orient="{orient}"><path d="M0 1 L9 5 L0 9 Z" fill="{color}"/></marker>'
                )
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" '
            f'font-family="{FONT}"><defs>{"".join(defs)}</defs>'
            f'<rect width="{self.w}" height="{self.h}" fill="#FFFFFF"/>' + "".join(self.body) + "</svg>"
        )

    def save(self, name: str) -> None:
        svg = HERE / f"{name}.svg"
        png = HERE / f"{name}.png"
        svg.write_text(self.render())
        subprocess.run(["rsvg-convert", "-z", "2", "-o", str(png), str(svg)], check=True)


def rounded(pts, r=8) -> str:
    out = [f"M{pts[0][0]} {pts[0][1]}"]
    for i in range(1, len(pts) - 1):
        (ax, ay), (bx, by), (cx, cy) = pts[i - 1], pts[i], pts[i + 1]
        d1 = max(abs(bx - ax), abs(by - ay))
        d2 = max(abs(cx - bx), abs(cy - by))
        rr = min(r, d1 / 2, d2 / 2)
        s = lambda p, q: (p > q) - (p < q)
        px, py = bx - s(bx, ax) * rr * (ax != bx), by - s(by, ay) * rr * (ay != by)
        qx, qy = bx + s(cx, bx) * rr * (cx != bx), by + s(cy, by) * rr * (cy != by)
        out.append(f"L{px} {py} Q{bx} {by} {qx} {qy}")
    out.append(f"L{pts[-1][0]} {pts[-1][1]}")
    return " ".join(out)


def bull_rows():
    src = (REPO / "packages/brand/src/pixelBull.ts").read_text()
    rows = re.findall(r'"([.GME]{16})"', src)
    return rows, {"G": "#FFC53D", "M": "#FFE08A", "E": "#2BD97C"}


# =====================================================================
def system_overview() -> None:
    s = Svg(1920, 1296, "newsroom-ai: system overview")
    s.header()

    # groups
    s.group(32, 136, 144, 668, "Users", tab="users")
    s.group(208, 280, 176, 184, "Cloudflare", tab="cloudflare")
    s.group(208, 640, 176, 164, "GitHub", tab="github")
    s.group(416, 136, 1336, 832, "AWS Cloud", "aws", tab="aws")
    s.group(440, 176, 1288, 768, "Region us-east-1", "region")
    s.group(464, 208, 920, 296, "VPC  (1 AZ, no NAT, no inbound rules)", "vpc", tab="vpc")
    s.group(480, 248, 888, 224, "Public subnet", "subnet", tab="subnet")
    s.group(496, 296, 448, 160, "EC2 t4g.micro · Docker Compose", "ec2", tab="ec2")
    s.group(1064, 296, 288, 160, "ECS Fargate · 5 tasks", "ec2", tab="fargate")
    s.group(592, 536, 336, 296, "Data and secrets", "panel", tab="s3", bottom=True)
    s.group(1032, 544, 368, 176, "Orchestration", "panel", tab="sfn")
    s.group(1440, 544, 160, 296, "AI services", "panel", tab="bedrock")
    s.group(1032, 752, 240, 164, "Operations", "panel", tab="cw")
    s.group(1776, 136, 112, 540, "External", "panel")

    # users
    s.icon(104, 184, "users", ["YouTube", "viewers"])
    s.icon(104, 336, "users", ["Website", "visitors"])
    s.icon(104, 688, "user", ["Maintainer"])
    # cloudflare, github
    s.icon(296, 336, "cloudflare", ["DNS, TLS, CDN", "aeqora.ai"])
    s.icon(296, 688, "github", ["newsroom-ai", "repo + Actions"])
    # site host
    s.icon(560, 336, "cloudflare", ["cloudflared", "(Tunnel)"])
    s.icon(672, 336, "nextjs", ["web", "Next.js :3000"])
    s.icon(784, 336, "fastapi", ["api", "FastAPI :8000"])
    s.tile(896, 336, "mcp", ["mcp", "FastMCP :8765"])
    s.icon(1208, 336, "fargate", ["agents, voice,", "studio, publisher,", "youtube"][:2] if False else ["Fargate tasks", "Spot, ARM64"])
    # data
    s.icon(656, 568, "ecr", ["ECR", "8 repositories"])
    s.icon(656, 688, "runcmd", ["SSM Run", "Command"])
    s.icon(848, 568, "ssm", ["SSM Parameter", "Store"])
    s.icon(848, 688, "s3", ["S3 content", "bucket"])
    s.icon(512, 688, "role", ["OIDC deploy", "role"])
    # orchestration, AI, ops
    s.icon(1088, 592, "scheduler", ["Scheduler", "Mon-Fri 17:30 ET"])
    s.icon(1208, 592, "sfn", ["Step Functions", "newsroom-daily"])
    s.icon(1328, 592, "sns", ["SNS email", "hello@aeqora.ai"])
    s.icon(1520, 592, "bedrock", ["Bedrock", "Haiku 4.5, Qwen3"])
    s.icon(1520, 712, "polly", ["Polly", "generative"])
    s.icon(1088, 800, "cw", ["CloudWatch", "Logs, 14 days"])
    s.icon(1208, 800, "budgets", ["Budget $25", "alert at $20"])
    # external
    s.tile(1824, 184, "youtube", ["YouTube", "Data API"])
    s.tile(1824, 320, "rss", ["RSS feeds +", "Hacker News"])
    s.tile(1824, 440, "yahoo", ["Yahoo", "chart API"])
    s.tile(1824, 560, "zoho", ["Zoho Mail", "(MX)"])

    # --- user traffic
    s.conn([(140, 368), (260, 368)], "user", badge=(1, 0, 0.5))
    s.conn([(332, 368), (524, 368)], "user", badge=(2, 0, 0.45))
    s.conn([(596, 368), (636, 368)], "user", badge=(3, 0, 0.5, 0, -22))
    s.conn([(708, 368), (748, 368)], "user")
    s.conn([(820, 368), (860, 368)], "user")
    s.conn([(140, 216), (160, 216), (160, 112), (1876, 112), (1876, 216), (1858, 216)], "user", badge=(15, 2, 0.5))
    # --- data
    s.conn([(884, 720), (1004, 720), (1004, 376), (948, 376)], "data", badge=(4, 1, 0.55))
    s.conn([(1004, 376), (1060, 376)], "data")
    s.conn([(656, 564), (656, 460)], "data", badge=(14, 0, 0.5, 14, 0))
    s.conn([(848, 564), (848, 460)], "data")
    # --- CI/CD
    s.conn([(140, 720), (260, 720)], "cicd", badge=(10, 0, 0.5))
    s.conn([(332, 720), (476, 720)], "cicd", badge=(11, 0, 0.5))
    s.conn([(548, 720), (568, 720), (568, 600), (620, 600)], "cicd")
    s.conn([(568, 720), (620, 720)], "cicd", badge=(12, 0, 0.5, 0, -22))
    s.conn([(692, 720), (744, 720), (744, 460)], "cicd", badge=(13, 1, 0.5))
    # --- daily pipeline
    s.conn([(1124, 624), (1172, 624)], "pipe", badge=(5, 0, 0.5, 0, -22))
    s.conn([(1208, 588), (1208, 460)], "pipe", badge=(6, 0, 0.5))
    s.conn([(1244, 384), (1416, 384), (1416, 624), (1484, 624)], "pipe", badge=(7, 1, 0.5, 0, 0))
    s.conn([(1416, 624), (1416, 744), (1484, 744)], "pipe")
    s.conn([(1244, 624), (1292, 624)], "pipe", badge=(9, 0, 0.5, 0, -22))
    s.conn([(1244, 352), (1764, 352)], "ext", badge=(8, 0, 0.5))
    s.conn([(1764, 216), (1764, 472)], "ext", arrow="none")
    s.conn([(1764, 216), (1788, 216)], "ext")
    s.conn([(1764, 472), (1788, 472)], "ext")
    s.conn([(1764, 352), (1788, 352)], "ext")

    flows = [
        (1, "user", "Visitor requests aeqora.ai; Cloudflare terminates TLS and serves the CDN cache."),
        (2, "user", "Cloudflare forwards through the Tunnel; cloudflared dials out, so no inbound port is open."),
        (3, "user", "cloudflared routes to web (Next.js SSR) and api; api calls mcp for live data."),
        (4, "data", "S3 out/ syncs to the host every 10 min; pipeline tasks read and write episodes/, state/, out/."),
        (5, "pipe", "EventBridge Scheduler fires Mon-Fri 17:30 America/New_York."),
        (6, "pipe", "Step Functions runs the five Fargate tasks in order (Spot, retry on on-demand)."),
        (7, "pipe", "agents call Bedrock for LLM work; voice calls Polly for speech."),
        (8, "ext", "agents pull news (RSS, Hacker News) and quotes (Yahoo); youtube uploads privately."),
        (9, "pipe", "SNS emails hello@aeqora.ai on success or failure."),
        (10, "cicd", "The maintainer works through GitHub: branch, PR, merge."),
        (11, "cicd", "GitHub Actions assumes the deploy role via OIDC (main branch only, immutable subject)."),
        (12, "cicd", "The role pushes images to ECR and sends the restart command through SSM Run Command."),
        (13, "cicd", "Run Command restarts the Compose stack on the host."),
        (14, "data", "The host pulls images from ECR and the tunnel token from SSM Parameter Store."),
        (15, "user", "Viewers watch the show on YouTube (uploads are private until reviewed)."),
    ]
    end = s.key(32, 1016, 1856, flows, cols=2)
    s.legend(end + 24)
    s.h = end + 24 + 44 + 24
    s.save("system-overview")


def daily_pipeline() -> None:
    s = Svg(1920, 1400, "newsroom-ai: daily pipeline")
    s.header()

    # --- orchestration row
    s.icon(96, 144, "scheduler", ["EventBridge", "Mon-Fri 17:30 ET"])
    s.group(192, 104, 440, 160, "Step Functions · newsroom-daily", "panel", tab="sfn")
    s.icon(264, 144, "sfn", ["State machine", "2 h timeout"])
    s.icon(408, 144, "fargate", ["Fargate Spot", "every step"])
    s.icon(552, 144, "fargate", ["On-demand", "retry once"])
    s.icon(1300, 144, "bedrock", ["Bedrock", "Haiku 4.5, Qwen3 VL"])

    s.conn([(132, 176), (228, 176)], "pipe", badge=(1, 0, 0.5, 0, -22))
    s.conn([(300, 176), (372, 176)], "pipe", badge=(2, 0, 0.5, 0, -22))
    s.conn([(444, 176), (516, 176)], "retry")

    # --- agents task
    s.group(32, 408, 144, 300, "Sources", "panel")
    s.tile(104, 464, "rss", ["RSS feeds +", "Hacker News"])
    s.tile(104, 584, "yahoo", ["Yahoo", "chart API"])
    s.group(208, 312, 1664, 440, "agents task · Fargate 1 vCPU / 2 GB", "panel", tab="fargate")
    s.node(320, 584, 176, 64, ["MCP server (stdio)", "RAG over SQLite"], color="#00796B")
    s.group(448, 344, 1408, 384, "LangGraph state graph", "soft")
    s.group(656, 448, 168, 240, "", "soft")
    s.text(740, 466, "in parallel", size=11, fill=MUTED)

    cols = [540, 740, 940, 1140, 1340, 1540, 1740]
    W, H = 136, 48
    nodes = {
        "mkt": (cols[0], 584, ["Market snapshot"]),
        "ana": (cols[1], 416, ["Market analyst"]),
        "fin": (cols[1], 512, ["Finance desk"]),
        "ai": (cols[1], 584, ["AI desk"]),
        "bio": (cols[1], 656, ["Bio desk"]),
        "asg": (cols[2], 584, ["Assignment", "editor"]),
        "wri": (cols[3], 584, ["Scriptwriter"]),
        "dd": (cols[3], 688, ["Theo", "Deep Dive"]),
        "heq": (cols[4], 584, ["Hook, Explainer,", "Quiz"]),
        "edt": (cols[5], 584, ["Editor", "guardrails"]),
        "pkg": (cols[6], 584, ["Package", "review gate"]),
    }
    for key, (cx, cy, lines) in nodes.items():
        dark = key in ("edt", "pkg")
        s.node(cx, cy, W, H if len(lines) == 1 else 52, lines, color="#004D40" if dark else "#00796B",
               fill="#E6F4F1" if dark else "#FFFFFF")

    g = lambda a, b, pts, kind="data": s.conn(pts, kind)
    s.conn([(408, 584), (468, 584)], "data")
    s.conn([(608, 584), (632, 584), (632, 416), (668, 416)], "flow")
    s.conn([(632, 512), (668, 512)], "flow")
    s.conn([(608, 584), (668, 584)], "flow")
    s.conn([(632, 584), (632, 656), (668, 656)], "flow")
    s.conn([(808, 512), (840, 512), (840, 584), (868, 584)], "flow")
    s.conn([(808, 584), (868, 584)], "flow")
    s.conn([(808, 656), (840, 656), (840, 584)], "flow", arrow="none")
    s.conn([(1008, 584), (1068, 584)], "flow")
    s.conn([(940, 612), (940, 688), (1068, 688)], "flow")
    s.conn([(808, 416), (1110, 416), (1110, 556)], "flow")
    s.conn([(1208, 584), (1268, 584)], "flow")
    s.conn([(1408, 584), (1468, 584)], "flow")
    s.conn([(1208, 688), (1540, 688), (1540, 610)], "flow")
    s.conn([(1608, 584), (1668, 584)], "flow")
    s.conn([(1540, 558), (1540, 500), (1170, 500), (1170, 556)], "retry")
    s.text(1355, 492, "revise, max 2 rounds", size=12, fill="#E65100")

    # sources, bedrock
    s.conn([(136, 496), (192, 496), (192, 584), (228, 584)], "ext")
    s.conn([(136, 616), (192, 616), (192, 584)], "ext", arrow="none")
    s.conn([(1300, 252), (1300, 340)], "ext")
    s.text(1340, 300, "LLM calls", size=12, fill=MUTED, anchor="start")

    # --- task row
    ty, th = 816, 176
    s.group(208, ty, 368, th, "voice task · 1 vCPU / 2 GB", "panel", tab="fargate")
    s.group(616, ty, 320, th, "studio task · 4 vCPU / 8 GB", "panel", tab="fargate")
    s.group(976, ty, 320, th, "publisher task · 0.5 vCPU / 1 GB", "panel", tab="fargate")
    s.group(1336, ty, 536, th, "youtube task · 0.5 vCPU / 1 GB", "panel", tab="fargate")
    iy = ty + 48
    s.icon(296, iy, "fargate", ["Captions, lip-sync,", "intro sting, 5 min cap"])
    s.icon(488, iy, "polly", ["Polly generative", "Ruth, Matthew, Stephen"])
    s.icon(776, iy, "fargate", ["Remotion render:", "show, Short, thumbnail"])
    s.icon(1136, iy, "fargate", ["Site post + feed", "to S3 out/"])
    s.icon(1432, iy, "ssm", ["SSM SecureStrings", "/newsroom/youtube/*"])
    s.icon(1604, iy, "fargate", ["Private upload,", "captions, playlists"])
    s.tile(1776, iy, "youtube", ["YouTube", "Data API"])
    s.conn([(340, iy + 32), (452, iy + 32)], "ext")
    s.conn([(1476, iy + 32), (1560, iy + 32)], "data")
    s.conn([(1648, iy + 32), (1732, iy + 32)], "ext")

    # sequence
    s.conn([(400, 756), (400, ty - 4)], "pipe", badge=(4, 0, 0.5))
    s.conn([(580, iy + 32), (612, iy + 32)], "pipe", badge=(5, 0, 0.5, 0, -22))
    s.conn([(940, iy + 32), (972, iy + 32)], "pipe", badge=(6, 0, 0.5, 0, -22))
    s.conn([(1300, iy + 32), (1332, iy + 32)], "pipe", badge=(7, 0, 0.5, 0, -22))
    s.conn([(408, 268), (408, 308)], "pipe", badge=(3, 0, 0.5, 18, 0))

    # --- S3 band + SNS
    s.group(208, 1048, 1352, 176, "S3 content bucket", "panel", tab="s3")
    s.icon(520, 1096, "s3", ["episodes/<date>/", "handoff, 14-day lifecycle"])
    s.icon(960, 1096, "s3", ["state/newsroom.db", "agents memory"])
    s.icon(1368, 1096, "s3", ["out/", "live site content"])
    for x in (392, 776, 1136, 1432):
        s.conn([(x, ty + th + 4), (x, 1044)], "data", arrow="both")
    s.conn([(208, 712), (192, 712), (192, 1136), (204, 1136)], "data")
    s.icon(1776, 1056, "sns", ["SNS email", "success or failure"])
    s.conn([(1776, ty + th + 4), (1776, 1052)], "pipe", badge=(8, 0, 0.5, 18, 0))

    flows = [
        (1, "pipe", "EventBridge Scheduler fires Mon-Fri 17:30 America/New_York and starts newsroom-daily."),
        (2, "pipe", "Each step runs on Fargate Spot; on error it retries once on on-demand Fargate, then SNS and fail."),
        (3, "pipe", "Step 1, agents: news and quotes via MCP, LangGraph desks to editor to package; Bedrock for LLM calls."),
        (4, "pipe", "voice pulls episodes/<date>/ and builds Polly speech, captions, lip-sync and the intro sting."),
        (5, "pipe", "studio renders the show, the vertical Short and the thumbnail with Remotion."),
        (6, "pipe", "publisher builds the site post and feed and writes S3 out/ (the site syncs it every 10 min)."),
        (7, "pipe", "youtube uploads private, then sets thumbnail, captions and playlists; secrets come from SSM."),
        (8, "pipe", "SNS emails hello@aeqora.ai on success, or on failure with the failed step and error."),
    ]
    end = s.key(32, 1256, 1856, flows, cols=2)
    s.legend(end + 24, kinds=("user", "pipe", "cicd", "data", "ext", "flow"))
    s.h = end + 24 + 44 + 24
    s.save("daily-pipeline")


def ci_cd() -> None:
    s = Svg(1920, 1200, "newsroom-ai: CI/CD and infrastructure deploy")
    s.header()

    s.icon(96, 184, "user", ["Maintainer"])
    s.group(176, 136, 856, 592, "GitHub", tab="github")
    s.icon(296, 184, "github", ["Pull request", "feature branch"])
    s.icon(424, 184, "actions", ["PR checks", "path-filtered"])
    s.icon(552, 184, "github", ["main", "after merge"])
    s.group(480, 344, 528, 344, "deploy workflow · push to main · arm64", "soft", tab="actions", bottom=True)
    s.icon(552, 400, "actions", ["changes", "path diff"])
    s.icon(680, 400, "actions", ["build site", "web, api, mcp"])
    s.icon(808, 400, "actions", ["upload", "compose.prod.yml"])
    s.icon(936, 400, "actions", ["SSM restart", "send-command"])
    s.icon(680, 536, "actions", ["build pipeline", "5 task images"])

    s.group(1064, 136, 824, 756, "AWS Cloud", "aws", tab="aws")
    s.group(1088, 176, 776, 692, "Region us-east-1", "region")
    s.icon(1160, 400, "role", ["Deploy role", "OIDC, main only"])
    s.icon(1328, 216, "ecr", ["ECR", "newsroom/*"])
    s.icon(1328, 400, "s3", ["S3 deploy/", "compose.prod.yml"])
    s.icon(1328, 568, "runcmd", ["SSM Run", "Command"])
    s.group(1440, 336, 416, 176, "EC2 host", "ec2", tab="ec2")
    s.icon(1536, 384, "ec2", ["newsroom-compose", "systemd service"])
    s.icon(1760, 384, "docker", ["web, api, mcp,", "cloudflared"])
    s.icon(1760, 216, "fargate", ["Fargate tasks", "pull :latest at run"])
    s.icon(1160, 744, "cfn", ["CloudFormation", "Launch + Pipeline"])
    s.icon(96, 744, "cloudshell", ["AWS CloudShell", "cdk deploy"])

    # PR path
    s.conn([(140, 216), (260, 216)], "cicd", badge=(1, 0, 0.5))
    s.conn([(332, 216), (388, 216)], "cicd", badge=(2, 0, 0.5, 0, -22))
    s.conn([(460, 216), (516, 216)], "cicd", badge=(3, 0, 0.5, 0, -22))
    # deploy workflow
    s.conn([(552, 296), (552, 396)], "cicd", badge=(4, 0, 0.5, 18, 0))
    s.conn([(588, 432), (644, 432)], "cicd")
    s.conn([(716, 432), (772, 432)], "cicd")
    s.conn([(844, 432), (900, 432)], "cicd")
    s.conn([(552, 508), (552, 568), (644, 568)], "cicd")
    s.conn([(1008, 432), (1124, 432)], "cicd", badge=(5, 0, 0.5, 0, -22))
    # role fan-out
    s.conn([(1196, 432), (1240, 432), (1240, 248), (1292, 248)], "cicd", badge=(6, 1, 0.5))
    s.conn([(1240, 432), (1292, 432)], "cicd")
    s.conn([(1240, 432), (1240, 600), (1292, 600)], "cicd")
    # host
    s.conn([(1364, 248), (1724, 248)], "data", badge=(9, 0, 0.82, 0, -22))
    s.conn([(1536, 248), (1536, 332)], "data", badge=(7, 0, 0.5, 20, 0))
    s.conn([(1364, 432), (1436, 432)], "data")
    s.conn([(1364, 600), (1640, 600), (1640, 516)], "cicd", badge=(8, 0, 0.5, 0, -22))
    # manual infra
    s.conn([(96, 268), (96, 740)], "cicd", badge=(10, 0, 0.5, 18, 0))
    s.conn([(132, 776), (1124, 776)], "cicd")

    flows = [
        (1, "cicd", "The maintainer pushes a feature branch and opens a pull request."),
        (2, "cicd", "PR checks run, path-filtered: python, web (incl. image and favicon check), studio, infra (cdk synth), pipeline-images."),
        (3, "cicd", "Merge to main once the checks are green."),
        (4, "cicd", "The deploy workflow diffs the push, then builds site and/or pipeline images (arm64) tagged :sha and :latest."),
        (5, "cicd", "The workflow assumes the deploy role through GitHub OIDC (main branch only, immutable subject)."),
        (6, "cicd", "The role pushes to ECR, puts deploy/* in S3, and can run one SSM document on one instance."),
        (7, "data", "The host pulls images from ECR and fetches compose.prod.yml from S3."),
        (8, "cicd", "SSM Run Command writes the new image tag and restarts the newsroom-compose service."),
        (9, "data", "Pipeline tasks use :latest, so the next daily run picks up new pipeline images; no restart needed."),
        (10, "cicd", "Infrastructure changes are manual: the maintainer runs cdk deploy from AWS CloudShell (CI only runs cdk synth)."),
    ]
    end = s.key(32, 920, 1856, flows, cols=2)
    s.legend(end + 24)
    s.h = end + 24 + 44 + 24
    s.save("ci-cd")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=str(REPO), help="path to the newsroom-ai checkout")
    REPO = Path(ap.parse_args().repo).expanduser()
    system_overview()
    daily_pipeline()
    ci_cd()
    print("ok")
