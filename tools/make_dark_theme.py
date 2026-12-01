import colorsys, io, os, re

# Run from anywhere: paths resolve from this file, not the current folder.
CSS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'web', 'css')

BG = {'background', 'background-color', 'background-image'}
FG = {'color', 'fill', 'stroke', 'caret-color', 'accent-color', 'text-decoration-color'}
SHADOW = {'box-shadow', 'text-shadow'}
LINE = {'border', 'border-top', 'border-right', 'border-bottom', 'border-left', 'border-color',
        'border-top-color', 'border-right-color', 'border-bottom-color', 'border-left-color',
        'outline', 'outline-color', 'column-rule', 'column-rule-color', 'scrollbar-color'}
COLOR_PROPS = BG | FG | SHADOW | LINE
HEX = re.compile(r'#[0-9a-fA-F]{3,8}\b')

def unpack(raw):
    body = raw[1:]
    if len(body) in (3, 4):
        body = ''.join(ch * 2 for ch in body)
    if len(body) not in (6, 8):
        return None
    alpha = body[6:8]
    r, g, b = (int(body[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return colorsys.rgb_to_hls(r, g, b) + (alpha,)

def pack(hue, light, sat, alpha):
    r, g, b = colorsys.hls_to_rgb(hue, max(0.0, min(1.0, light)), max(0.0, min(1.0, sat)))
    return '#' + ''.join(format(max(0, min(255, round(v * 255))), '02x') for v in (r, g, b)) + alpha

# One navy family for every neutral surface, so nothing reads olive or grey.
HUE = 220 / 360.0
NAMED = {'white': '#ffffff', 'black': '#000000'}
RGB = re.compile(r'rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+)\s*)?\)')
WORD = re.compile(r'(?<![-\w#])(white|black)(?![-\w])')

def rgb_to_hex(m):
    r, g, b = (int(m.group(i)) for i in (1, 2, 3))
    alpha = m.group(4)
    tail = '' if alpha is None or float(alpha) >= 1 else format(round(float(alpha) * 255), '02x')
    return '#%02x%02x%02x%s' % (r, g, b, tail)

def normalise(value):
    value = RGB.sub(rgb_to_hex, value)
    return WORD.sub(lambda m: NAMED[m.group(1)], value)

def chroma(raw):
    body = raw[1:]
    if len(body) in (3, 4):
        body = ''.join(ch * 2 for ch in body)
    rgb = [int(body[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return max(rgb) - min(rgb)

def recolour(raw, kind):
    parts = unpack(raw)
    if parts is None:
        return raw
    hue, light, sat, alpha = parts
    neutral = chroma(raw) < 0.08
    see_through = alpha != '' and int(alpha, 16) < 0x99
    if kind == 'shadow':
        # Shadows stay shadows and get deeper, never a glow.
        a = int(alpha, 16) if alpha else 0x40
        return '#000000' + format(min(0xb0, max(0x28, a * 3)), '02x')
    if kind == 'bg':
        if light > 0.9 and see_through:
            return raw          # a frosted overlay on a coloured surface: keep it
        if light >= 0.995:
            light, sat, hue = 0.12, 0.30, HUE                     # card
        elif light > 0.55 and neutral:
            light, sat, hue = min(0.22, 0.14 + (0.995 - light) * 0.35), 0.28, HUE
        elif light > 0.55:
            light, sat = 0.15 + (1.0 - light) * 0.22, min(sat, 0.42)  # tinted chip
        elif light > 0.3:
            light, sat = light * 0.95, min(sat, 0.75)              # accent fill
    elif kind == 'fg':
        if light < 0.35:
            light, sat = 0.93 - light * 0.3, min(sat, 0.35)        # body text
            if neutral:
                hue, sat = HUE, 0.2
        elif light < 0.55:
            if neutral or sat < 0.35:
                light, sat, hue = 0.70, 0.18, HUE                  # muted text
            else:
                light, sat = 0.72, min(sat, 0.8)                   # coloured text
    elif kind == 'accent':
        light, sat = max(light, 0.6), min(sat, 0.8)
    else:
        if light > 0.9 and see_through:
            return '#ffffff' + format(max(0x0c, int(alpha, 16) // 5), '02x')
        if light > 0.7:
            if neutral or sat < 0.45:
                light, sat, hue = 0.19 + (1.0 - light) * 0.3, 0.25, HUE
            else:
                light, sat = 0.30, min(sat, 0.42)
        else:
            light = max(light, 0.58)
    return pack(hue, light, sat, alpha)

VARS = {'--ink': 'fg', '--muted': 'fg', '--line': 'line'}

def split_top(text, sep):
    out, depth, buf = [], 0, []
    for ch in text:
        if ch in '([':
            depth += 1
        elif ch in ')]':
            depth -= 1
        if ch == sep and depth == 0:
            out.append(''.join(buf))
            buf = []
        else:
            buf.append(ch)
    out.append(''.join(buf))
    return out

def blocks(css):
    i, n, out = 0, len(css), []
    while i < n:
        j = css.find('{', i)
        if j < 0:
            break
        prelude = css[i:j].strip()
        depth, k = 1, j + 1
        while k < n and depth:
            if css[k] == '{':
                depth += 1
            elif css[k] == '}':
                depth -= 1
            k += 1
        out.append((prelude, css[j + 1:k - 1]))
        i = k
    return out

def scope(selector):
    stripped = selector.strip()
    if stripped in (':root', 'html', 'html:root'):
        return ':root[data-theme="dark"]'
    return ':root[data-theme="dark"] ' + stripped

def convert_rule(selector, body):
    kept = []
    for decl in split_top(body, ';'):
        if ':' not in decl:
            continue
        prop, _, value = decl.partition(':')
        name = prop.strip().lower()
        value = normalise(value)
        if name.startswith('--'):
            if not HEX.search(value):
                continue
            kind = VARS.get(name, 'var')
            if kind == 'var':
                # Surfaces (--paper, --soft) behave as backgrounds; accents
                # (--green, --pink) are used for text and fills alike, so lift them.
                first = unpack(HEX.search(value).group(0))
                kind = 'bg' if first and first[1] > 0.7 else 'accent'
        elif name not in COLOR_PROPS or not HEX.search(value):
            continue
        else:
            kind = 'bg' if name in BG else 'fg' if name in FG else 'shadow' if name in SHADOW else 'line'
        new_value = HEX.sub(lambda m: recolour(m.group(0), kind), value)
        kept.append('%s:%s' % (name, new_value.strip()))
    if not kept:
        return ''
    scoped = ', '.join(scope(p) for p in split_top(selector, ',') if p.strip())
    return '%s { %s; }\n' % (scoped, '; '.join(kept))

def convert(css):
    out = []
    for prelude, body in blocks(css):
        low = prelude.lower()
        if low.startswith(('@media', '@supports', '@container')):
            inner = convert(body)
            if inner.strip():
                out.append('%s {\n%s}\n' % (prelude, inner))
        elif low.startswith('@'):
            continue
        else:
            out.append(convert_rule(prelude, body))
    return ''.join(out)

head = """/* Generated dark theme. Each rule mirrors one in the light stylesheets with
   its colours remapped by property type, scoped to data-theme="dark".
   Do not hand-edit: change tools/make_dark_theme.py (the hand-tuned rules
   live in its TAIL) and run it again. */
:root[data-theme="dark"] { color-scheme: dark; }
:root[data-theme="dark"] body { background:#0a0f17; }
:root[data-theme="dark"] input, :root[data-theme="dark"] select, :root[data-theme="dark"] textarea { background:#111824; color:#e6ecf5; border-color:#263247; }
:root[data-theme="dark"] input::placeholder, :root[data-theme="dark"] textarea::placeholder { color:#6f7d92; }
:root[data-theme="dark"] ::-webkit-calendar-picker-indicator { filter:invert(.85); }
"""

# Hand-tuned rules, applied last: the page shell, the rail, and the few places
# where a mechanical remap cannot know what the surface is for.
TAIL = """
/* ---- hand-tuned ---- */
:root[data-theme="dark"] {
  --ink:#e6ecf5; --muted:#94a3b8; --line:#222c3d; --paper:#141b27; --surface:#141b27;
  --soft:#1a2333; --canvas:#0e141e; --green:#5b8ff0; --navy:#0f1a2e;
  --violet:#6d55c9; --cyan:#0b7484; --pink:#a63d70;
  color:var(--ink);
}
:root[data-theme="dark"], :root[data-theme="dark"] body, :root[data-theme="dark"] .workspace-page, :root[data-theme="dark"] .groups-page,
:root[data-theme="dark"] html:has(.groups-page), :root[data-theme="dark"] .auth-page {
  background:radial-gradient(1200px 600px at 10% -10%, #14233f 0%, transparent 60%), radial-gradient(900px 500px at 110% 110%, #1b1538 0%, transparent 55%), #070b12;
  background-attachment:fixed;
}
:root[data-theme="dark"] .planner-app {
  background:linear-gradient(90deg,#0d1626 0 var(--rail-width),#0e141e var(--rail-width) 100%);
  border:1px solid #ffffff10; box-shadow:0 30px 80px #00000080, inset 0 1px 0 #ffffff08;
}
:root[data-theme="dark"] .workspace-sidebar { background:#0d1626; border-right:1px solid #ffffff0a; scrollbar-color:#2b3a55 transparent; }
:root[data-theme="dark"] .workspace-sidebar .workspace-nav { background:transparent; border:0; }
:root[data-theme="dark"] .workspace-sidebar .workspace-nav a { color:#a9b6ca; }
:root[data-theme="dark"] .workspace-sidebar .workspace-nav a:hover { background:#ffffff0a; color:#ffffff; }
:root[data-theme="dark"] .workspace-sidebar .workspace-nav a[aria-current=page] { background:linear-gradient(90deg,#2a4f9a,#223d78); color:#ffffff; box-shadow:0 6px 18px #1d4ed840, inset 0 1px 0 #ffffff14; }
:root[data-theme="dark"] .workspace-page .sidebar-account .avatar, :root[data-theme="dark"] .groups-page .sidebar-account .avatar { background:#1a2a48; color:#c7d7f5; border-color:#ffffff1a; }
:root[data-theme="dark"] .sidebar-note { background:#ffffff06; border-color:#ffffff12; }
:root[data-theme="dark"] .sidebar-note button { background:#ffffff0d; border-color:#ffffff1f; color:#ffffff; }
:root[data-theme="dark"] .sidebar-note button:hover { background:#ffffff1a; }
:root[data-theme="dark"] .topbar, :root[data-theme="dark"] .groups-page .topbar { background:#0e141ecc; border-bottom:1px solid #ffffff0d; backdrop-filter:blur(10px); }
:root[data-theme="dark"] .workspace-page .notification-button, :root[data-theme="dark"] .workspace-page .arrow-button,
:root[data-theme="dark"] .workspace-page .quiet-button, :root[data-theme="dark"] .groups-page .quiet-button, :root[data-theme="dark"] .quiet-button,
:root[data-theme="dark"] .arrow-button, :root[data-theme="dark"] .personal-space-tag { background:#161e2c; border:1px solid #263247; color:#c3cfe0; }
:root[data-theme="dark"] .quiet-button:hover:not(:disabled), :root[data-theme="dark"] .arrow-button:hover:not(:disabled),
:root[data-theme="dark"] .workspace-page .quiet-button:hover:not(:disabled), :root[data-theme="dark"] .groups-page .quiet-button:hover:not(:disabled) { background:#1d2738; border-color:#34435d; color:#ffffff; }
:root[data-theme="dark"] .primary-button, :root[data-theme="dark"] .submit-button { background:linear-gradient(180deg,#3b7bf0,#2563eb); color:#ffffff; box-shadow:0 8px 22px #2563eb40, inset 0 1px 0 #ffffff24; }
:root[data-theme="dark"] .primary-button:hover:not(:disabled), :root[data-theme="dark"] .submit-button:hover:not(:disabled),
:root[data-theme="dark"] .workspace-page .primary-button:hover:not(:disabled), :root[data-theme="dark"] .groups-page .primary-button:hover:not(:disabled) { background:linear-gradient(180deg,#4b88f5,#2f6ff0); }
:root[data-theme="dark"] :is(button,a,input,select,textarea):focus-visible { outline:3px solid #5b8ff066; outline-offset:2px; }
:root[data-theme="dark"] .page-heading h1, :root[data-theme="dark"] .group-page-heading h1 { color:#f1f5fb; }
:root[data-theme="dark"] .page-heading h1 span, :root[data-theme="dark"] .group-page-heading h1 span { color:#7aa7ff; }

/* Cards and panels: one raised surface, hairline borders. */
:root[data-theme="dark"] .calendar-panel, :root[data-theme="dark"] .agenda-panel, :root[data-theme="dark"] .panel-card,
:root[data-theme="dark"] .group-card, :root[data-theme="dark"] .join-panel, :root[data-theme="dark"] .workflow-card,
:root[data-theme="dark"] .invite-card, :root[data-theme="dark"] .empty-groups, :root[data-theme="dark"] .schedule-state { background:#141b27; border:1px solid #222c3d; box-shadow:0 1px 0 #ffffff06 inset, 0 10px 30px #00000040; }
:root[data-theme="dark"] .group-card:hover { border-color:#34507f; box-shadow:0 14px 34px #00000060; }
:root[data-theme="dark"] .task-card, :root[data-theme="dark"] .board-task, :root[data-theme="dark"] .notification-item { background:#18202e; border:1px solid #253045; box-shadow:none; }
:root[data-theme="dark"] .task-card.completed { background:#121925; border-color:#1d2636; }
:root[data-theme="dark"] .task-title, :root[data-theme="dark"] .group-card h2, :root[data-theme="dark"] .agenda-heading h2,
:root[data-theme="dark"] .invite-card h2, :root[data-theme="dark"] .schedule-state h3, :root[data-theme="dark"] .groups-page dialog h2,
:root[data-theme="dark"] .personal-page .dialog-heading h2, :root[data-theme="dark"] .team-stat strong, :root[data-theme="dark"] h1 { color:#eef3fa; }
:root[data-theme="dark"] .task-card.completed .task-title { color:#7f8da3; }
:root[data-theme="dark"] .task-notes, :root[data-theme="dark"] .task-time, :root[data-theme="dark"] .muted, :root[data-theme="dark"] .section-kicker { color:#94a3b8; }

:root[data-theme="dark"] .group-search { background:#111824; border-color:#263247; }
:root[data-theme="dark"] .group-search input { background:transparent; border:0; box-shadow:none; }
:root[data-theme="dark"] .group-page-heading { background:transparent; border-color:transparent; }
:root[data-theme="dark"] .group-detail .group-page-heading, :root[data-theme="dark"] .detail-heading { background:transparent; }

/* Calendar */
:root[data-theme="dark"] .weekdays { background:#111824; color:#8392a8; }
:root[data-theme="dark"] .weekdays span:first-child, :root[data-theme="dark"] .weekdays span:last-child { color:#e0a3a3; }
:root[data-theme="dark"] .day-cell { background:#141b27; color:#c3cfe0; }
:root[data-theme="dark"] .day-cell, :root[data-theme="dark"] .day-blank { border-color:#1f2938; }
:root[data-theme="dark"] .day-blank { background:#10161f; }
:root[data-theme="dark"] .day-cell:hover { background:#192233; }
:root[data-theme="dark"] .day-cell.selected { background:#17233a; box-shadow:inset 0 0 0 2px #5b8ff0; }
:root[data-theme="dark"] .day-cell.today .day-number { background:#2563eb; color:#ffffff; }
:root[data-theme="dark"] .day-cell.selected:not(.today) .day-number { color:#8fb4ff; }
:root[data-theme="dark"] .day-preview { background:#1c2a4a; color:#b7ccf5; border-left:2px solid #5b8ff0; }
:root[data-theme="dark"] .day-preview.high { background:#3a2a12; color:#f5cf8e; border-left-color:#e0a03c; }
:root[data-theme="dark"] .day-preview.done { background:#123128; color:#8fd9bd; border-left-color:#2fa57d; }
:root[data-theme="dark"] .legend-today { background:#2563eb; }
:root[data-theme="dark"] .legend-selected { background:#17233a; border-color:#5b8ff0; }
:root[data-theme="dark"] .date-jump input { background:#111824; border-color:#263247; color:#c3cfe0; }

/* Filters, tabs and chips */
:root[data-theme="dark"] .task-filters, :root[data-theme="dark"] .group-filters, :root[data-theme="dark"] .detail-tabs { background:#0f151f; border:1px solid #1f2938; }
:root[data-theme="dark"] .task-filters button, :root[data-theme="dark"] .group-filters button, :root[data-theme="dark"] .detail-tabs button { color:#8d9bb1; }
:root[data-theme="dark"] .task-filters button[aria-pressed=true], :root[data-theme="dark"] .group-filters button[aria-pressed=true],
:root[data-theme="dark"] .detail-tabs button[aria-current=page] { background:#1d2a42; color:#cfe0ff; box-shadow:inset 0 0 0 1px #2f4570; }
:root[data-theme="dark"] .detail-tabs button:hover { background:#161f2e; color:#e6ecf5; }
:root[data-theme="dark"] .priority-badge { background:#1c2638; color:#a9b8cf; }
:root[data-theme="dark"] .priority-badge.high { background:#3a2a12; color:#f5cf8e; }
:root[data-theme="dark"] .priority-badge.low { background:#162236; color:#8fb0e0; }
:root[data-theme="dark"] .task-actions { border-top-color:#222c3d; }
:root[data-theme="dark"] .task-actions button { color:#a9b8cf; }
:root[data-theme="dark"] .task-actions button:hover { background:#1d2738; color:#ffffff; }
:root[data-theme="dark"] .task-actions .delete-task { color:#f09a9a; }
:root[data-theme="dark"] .task-actions .delete-task:hover { background:#3a1717; }
:root[data-theme="dark"] .empty-state, :root[data-theme="dark"] .add-day-button { background:#111824; border-color:#2a3650; color:#a9b8cf; }
:root[data-theme="dark"] progress, :root[data-theme="dark"] .personal-page progress, :root[data-theme="dark"] .group-card progress { background:#1c2535; accent-color:#5b8ff0; }
:root[data-theme="dark"] progress::-webkit-progress-bar, :root[data-theme="dark"] .personal-page progress::-webkit-progress-bar { background:#1c2535; }
:root[data-theme="dark"] progress::-webkit-progress-value, :root[data-theme="dark"] .personal-page progress::-webkit-progress-value, :root[data-theme="dark"] .group-card progress::-webkit-progress-value { background:linear-gradient(90deg,#3b7bf0,#22c3a6); }
:root[data-theme="dark"] progress::-moz-progress-bar, :root[data-theme="dark"] .personal-page progress::-moz-progress-bar { background:linear-gradient(90deg,#3b7bf0,#22c3a6); }

/* Colourful summary tiles: deep jewel tones with a soft glow. */
:root[data-theme="dark"] .summary-item:nth-child(1), :root[data-theme="dark"] .overview-card.violet, :root[data-theme="dark"] .team-stat { background:linear-gradient(135deg,#5b45c2,#3d2d8f); }
:root[data-theme="dark"] .summary-item:nth-child(2), :root[data-theme="dark"] .overview-card.pink, :root[data-theme="dark"] .team-stat:nth-child(3) { background:linear-gradient(135deg,#a63d70,#6e2550); }
:root[data-theme="dark"] .summary-item:nth-child(3), :root[data-theme="dark"] .overview-card.cyan, :root[data-theme="dark"] .team-stat:nth-child(2) { background:linear-gradient(135deg,#0d8494,#0a5663); }
:root[data-theme="dark"] .overview-card.blue { background:linear-gradient(135deg,#2f5fbf,#1f3f86); }
:root[data-theme="dark"] .summary-item, :root[data-theme="dark"] .overview-strip>.overview-card, :root[data-theme="dark"] .team-stat { border:1px solid #ffffff14; box-shadow:0 12px 30px #00000055, inset 0 1px 0 #ffffff1a; }

/* Group details */
:root[data-theme="dark"] .invite-box { background:#0f1522; border:1px dashed #33476e; }
:root[data-theme="dark"] .invite-box strong { color:#a9c4ff; }
:root[data-theme="dark"] .copy-button { background:#2563eb; border-color:#2563eb; color:#ffffff; }
:root[data-theme="dark"] .copy-button:hover { background:#3b7bf0; }
:root[data-theme="dark"] .member-row { border-bottom-color:#1f2938; }
:root[data-theme="dark"] .member-row strong, :root[data-theme="dark"] .member-row h3 { color:#e6ecf5; }
:root[data-theme="dark"] .member-avatar { background:#1c2a48; color:#b7ccf5; border-color:#2f4570; }
:root[data-theme="dark"] .member-avatar.tone-1 { background:#3a2a12; color:#f5cf8e; border-color:#5c4420; }
:root[data-theme="dark"] .member-avatar.tone-2 { background:#123128; color:#8fd9bd; border-color:#1f5242; }
:root[data-theme="dark"] .member-avatar.tone-3 { background:#3a1730; color:#f2a6cf; border-color:#5e2550; }
:root[data-theme="dark"] .status-chip { background:#3a2a12; color:#f5cf8e; }
:root[data-theme="dark"] .status-chip.ready { background:#123128; color:#8fd9bd; }
:root[data-theme="dark"] .planning-phase, :root[data-theme="dark"] .availability-notice, :root[data-theme="dark"] .schedule-deadline,
:root[data-theme="dark"] .meeting-warning { background:linear-gradient(90deg,#2b2110,#1f1a12); border:1px solid #5c4420; color:#f5d9a6; }
:root[data-theme="dark"] .planning-phase.closed { background:#122624; border-color:#1f5242; color:#a6e3cc; }
:root[data-theme="dark"] .board-column { background:#111824; border:1px solid #1f2938; }
:root[data-theme="dark"] .board-column.doing { background:#1d1910; border-color:#3d3118; }
:root[data-theme="dark"] .board-column.done { background:#0f1f1b; border-color:#1b3a30; }
:root[data-theme="dark"] .group-day { background:#141b27; border-color:#222c3d; color:#c3cfe0; }
:root[data-theme="dark"] .group-day.all-free { background:#10302a; border-color:#1f6b55; color:#9fe6c9; }
:root[data-theme="dark"] .group-day.maybe-free:not(.selected) { background:#2e2410; border-color:#6b5222; color:#f5d9a6; }
:root[data-theme="dark"] .group-day.none-free:not(.selected) { background:#2a1414; border-color:#5e2a2a; color:#f0a8a8; }
:root[data-theme="dark"] .group-day.selected { background:#2563eb; border-color:#5b8ff0; color:#ffffff; box-shadow:0 8px 20px #2563eb55; }
:root[data-theme="dark"] .time-cell { background:#1c2638; }
:root[data-theme="dark"] .time-cell.blocked { background:#7a2e2e; }
:root[data-theme="dark"] .time-cell.unknown { background:#5c4420; }

/* Dialogs and toasts */
:root[data-theme="dark"] dialog, :root[data-theme="dark"] .groups-page dialog, :root[data-theme="dark"] .personal-page dialog { background:#141b27; color:#e6ecf5; border:1px solid #2a3650; box-shadow:0 40px 100px #000000a0; }
:root[data-theme="dark"] dialog::backdrop, :root[data-theme="dark"] .groups-page dialog::backdrop, :root[data-theme="dark"] .personal-page dialog::backdrop { background:#03060bb8; backdrop-filter:blur(3px); }
:root[data-theme="dark"] .status-message { background:#1d2a42; color:#ffffff; border:1px solid #2f4570; box-shadow:0 16px 40px #00000080; }
:root[data-theme="dark"] .status-message.error { background:#4a1d1d; border-color:#7a2e2e; }

/* Login */
:root[data-theme="dark"] .auth-layout { background:#0e141e; border:1px solid #ffffff12; box-shadow:0 40px 100px #00000090; }
:root[data-theme="dark"] .auth-form, :root[data-theme="dark"] .auth-panel { background:#0e141e; }
:root[data-theme="dark"] label { color:#a9b8cf; }
:root[data-theme="dark"] .google-button { background:#161e2c; border-color:#263247; color:#e6ecf5; }
:root[data-theme="dark"] .google-button:hover { background:#1d2738; }
:root[data-theme="dark"] .divider::before, :root[data-theme="dark"] .divider::after { background:#222c3d; }
:root[data-theme="dark"] ::-webkit-scrollbar { width:10px; height:10px; }
:root[data-theme="dark"] ::-webkit-scrollbar-thumb { background:#243046; border-radius:10px; border:2px solid transparent; background-clip:padding-box; }
:root[data-theme="dark"] ::-webkit-scrollbar-track { background:transparent; }
"""
parts = [head]
for name in ['workspace.css', 'planner.css', 'login.css', 'dashboard.css', 'groups.css']:
    css = re.sub(r'/\*.*?\*/', '', io.open(os.path.join(CSS_DIR, name), encoding='utf-8').read(), flags=re.S)
    parts.append('\n/* ---- from %s ---- */\n%s' % (name, convert(css)))
parts.append(TAIL)
target = os.path.join(CSS_DIR, 'theme-dark.css')
io.open(target, 'w', encoding='utf-8').write(''.join(parts))
print(target, os.path.getsize(target), 'bytes')
