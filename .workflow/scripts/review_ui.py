"""Offline display controls. No requests, credentials, or executable publishing data."""
from base64 import b64encode
from hashlib import sha256
from html import escape
from pathlib import Path


def assets():
    js = Path(__file__).with_name('review.js').read_text(encoding='utf-8').strip()
    digest = b64encode(sha256(js.encode()).digest()).decode()
    css = Path(__file__).with_name('review.css').read_text(encoding='utf-8')
    css += Path(__file__).with_name('gallery.css').read_text(encoding='utf-8')
    policy = ("default-src 'none'; media-src 'self' file:; img-src 'self' file:; "
              f"script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")
    return (f'<meta http-equiv="Content-Security-Policy" content="{policy}"><style>{css}</style>',
            f'<script type="text/javascript">{js}</script>')


def metrics(pairs):
    return '<div class="metrics">' + ''.join(
        f'<div>{escape(label)}<b>{count}</b></div>' for label, count in pairs) + '</div>'


def controls(preview=True):
    views = '''<div class="switch"><button data-mode="cards" aria-pressed="true">视频卡片</button>
<button data-mode="calendar">排期日历</button><button data-mode="list">列表</button></div>''' if preview else ''
    return f'''<section class="tools" hidden>{views}
<input type="search" aria-label="搜索" placeholder="搜索文件或文案">
<select id="account" aria-label="账号"><option value="">全部账号</option></select>
<select id="day" aria-label="日期"><option value="">全部日期</option></select>
<select id="flag" aria-label="筛选"><option value="">全部状态</option></select>
<button id="clear">重置</button><span id="count" aria-live="polite"></span></section>
<div id="calendar" hidden></div>'''
