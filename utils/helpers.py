import re

from bs4 import BeautifulSoup

from config import README_LIMIT


def repo_name(value: str) -> str:
    """只接受完整匹配，拒绝路径穿越、凭据、端口及额外路径。"""
    m = re.fullmatch(
        r"(?:https://github\.com/)?([a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?)/([a-z0-9_.-]{1,100})/?",
        value.strip(),
        re.IGNORECASE | re.ASCII,
    )
    if not m or m[2] in (".", ".."):
        raise ValueError("无效仓库")
    return f"{m[1]}/{m[2]}".lower()


def clean(raw: str) -> str:
    raw = re.sub(r"!\\?\[[^\]\n]*\]\([^)\n]*\)", "", raw[:60000])
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup.select("script,style,img,svg,picture"):
        tag.decompose()
    lines = {}
    for line in soup.get_text(" ").splitlines():
        line = " ".join(line.split())
        if line and not line.startswith("[](") and "shields.io/" not in line:
            lines[line] = None
    return "\n".join(lines)[:README_LIMIT]
