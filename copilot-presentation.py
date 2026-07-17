#!/usr/bin/env python3
"""Terminal slideshow for a GitHub Copilot CLI walkthrough.

Run with:  python3 copilot-presentation.py
"""

import sys
import os
import shutil
import termios
import tty
import re


# ── ANSI helpers ────────────────────────────────────────────────────────────
E = '\033'
RESET = f'{E}[0m'
BOLD = f'{E}[1m'
DIM = f'{E}[2m'
ITAL = f'{E}[3m'


def fg(n: int) -> str:
    return f'{E}[38;5;{n}m'


def bg(n: int) -> str:
    return f'{E}[48;5;{n}m'


# GitHub-ish dark palette
ORANGE      = fg(208)
ORANGE_HI   = fg(214)
CYAN        = fg(81)
PURPLE      = fg(141)
GREY        = fg(245)
GREY_DIM    = fg(240)
GREY_DARK   = fg(236)
YELLOW      = fg(221)
WHITE       = fg(255)
GREEN       = fg(114)
RED         = fg(203)
PINK        = fg(204)

# Box drawing
TL, TR, BL, BR = '╭', '╮', '╰', '╯'
HZ, VT          = '─', '│'

ANSI_RE = re.compile(r'\033\[[0-9;]*m')


def strip_ansi(s: str) -> str:
    return ANSI_RE.sub('', s)


def vlen(s: str) -> int:
    """Visible width: ignore ANSI, count CJK / emoji as 2."""
    s = strip_ansi(s)
    w = 0
    for ch in s:
        cp = ord(ch)
        if cp >= 0x1100 and (
            0x1100 <= cp <= 0x115F or
            0x2E80 <= cp <= 0x303E or
            0x3041 <= cp <= 0x33FF or
            0x3400 <= cp <= 0x4DB5 or
            0x4E00 <= cp <= 0x9FFF or
            0xA000 <= cp <= 0xA4CF or
            0xAC00 <= cp <= 0xD7A3 or
            0xF900 <= cp <= 0xFAFF or
            0xFE30 <= cp <= 0xFE4F or
            0xFF00 <= cp <= 0xFF60 or
            0xFFE0 <= cp <= 0xFFE6 or
            0x1F000 <= cp <= 0x1FFFF or
            0x2600 <= cp <= 0x27BF
        ):
            w += 2
        else:
            w += 1
    return w


def pad(s: str, width: int, align: str = 'left') -> str:
    diff = width - vlen(s)
    if diff <= 0:
        return s
    if align == 'left':
        return s + ' ' * diff
    if align == 'right':
        return ' ' * diff + s
    left = diff // 2
    return ' ' * left + s + ' ' * (diff - left)


def center(s: str, width: int) -> str:
    return pad(s, width, 'center')


def wrap_text(text: str, width: int) -> list:
    if not text:
        return ['']
    words = text.split(' ')
    lines, cur = [], ''
    for w in words:
        if not cur:
            cur = w
        elif vlen(cur) + 1 + vlen(w) <= width:
            cur += ' ' + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# ── Terminal control ────────────────────────────────────────────────────────
def out(*parts):
    sys.stdout.write(''.join(parts))


def cls():
    out(f'{E}[2J', f'{E}[H')


def move(row: int, col: int):
    out(f'{E}[{row};{col}H')


def clear_line():
    out(f'{E}[K')


def hide_cursor():
    out(f'{E}[?25l')


def show_cursor():
    out(f'{E}[?25h')


def enter_alt():
    out(f'{E}[?1049h')


def leave_alt():
    out(f'{E}[?1049l')


# ── Raw input ───────────────────────────────────────────────────────────────
def setup_raw(fd):
    old = termios.tcgetattr(fd)
    new = termios.tcgetattr(fd)
    new[3] = new[3] & ~(termios.ECHO | termios.ICANON | termios.ISIG)
    new[6][termios.VMIN] = 1
    new[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSANOW, new)
    return old


def restore_term(fd, old):
    termios.tcsetattr(fd, termios.TCSANOW, old)


def _read_timeout(fd, deciseconds=1):
    attrs = termios.tcgetattr(fd)
    saved_min, saved_time = attrs[6][termios.VMIN], attrs[6][termios.VTIME]
    attrs[6][termios.VMIN] = 0
    attrs[6][termios.VTIME] = deciseconds
    termios.tcsetattr(fd, termios.TCSANOW, attrs)
    try:
        b = os.read(fd, 1)
    except OSError:
        b = b''
    attrs[6][termios.VMIN] = saved_min
    attrs[6][termios.VTIME] = saved_time
    termios.tcsetattr(fd, termios.TCSANOW, attrs)
    return b


def get_key(fd):
    """Return a key token: 'LEFT','RIGHT','UP','DOWN','ESC','ENTER','BACKSPACE','CTRL_C' or single char."""
    try:
        b = os.read(fd, 1)
    except OSError:
        return None
    if not b:
        return None
    if b == b'\x1b':
        b2 = _read_timeout(fd, 1)
        if not b2:
            return 'ESC'
        if b2 == b'[':
            b3 = _read_timeout(fd, 1)
            if b3 == b'A': return 'UP'
            if b3 == b'B': return 'DOWN'
            if b3 == b'C': return 'RIGHT'
            if b3 == b'D': return 'LEFT'
            # consume any trailing
            _read_timeout(fd, 0)
            return 'ESC'
        return 'ESC'
    if b in (b'\r', b'\n'):
        return 'ENTER'
    if b == b'\x03':
        return 'CTRL_C'
    if b == b'\x7f':
        return 'BACKSPACE'
    try:
        return b.decode('utf-8')
    except UnicodeDecodeError:
        return None


# ── Slide data ──────────────────────────────────────────────────────────────
TITLE_ART_TOP = [
    ' ██████╗ ██████╗ ██████╗ ██╗██╗      ██████╗ ████████╗',
    '██╔════╝██╔═══██╗██╔══██╗██║██║     ██╔═══██╗╚══██╔══╝',
    '██║     ██║   ██║██████╔╝██║██║     ██║   ██║   ██║   ',
    '██║     ██║   ██║██╔═══╝ ██║██║     ██║   ██║   ██║   ',
    '╚██████╗╚██████╔╝██║     ██║███████╗╚██████╔╝   ██║   ',
    ' ╚═════╝ ╚═════╝ ╚═╝     ╚═╝╚══════╝ ╚═════╝    ╚═╝   ',
]

TITLE_ART_BOTTOM = [
    ' ██████╗██╗     ██╗',
    '██╔════╝██║     ██║',
    '██║     ██║     ██║',
    '██║     ██║     ██║',
    '╚██████╗███████╗██║',
    ' ╚═════╝╚══════╝╚═╝',
]


SLIDES = [
    # 1 — Title
    {'type': 'title'},

    # 2 — /login
    {
        'type': 'feature',
        'title': '/login',
        'tagline': 'Authenticate with your GitHub account',
        'commands': [
            ('/login', 'OAuth sign-in flow — opens a browser'),
        ],
        'notes': [
            'First thing you run on a new machine.',
            'Re-run after switching accounts or hitting auth errors.',
        ],
    },

    # 3 — /init
    {
        'type': 'feature',
        'title': '/init',
        'tagline': 'Bootstrap Copilot for this repository',
        'commands': [
            ('/init', 'Scan the codebase, generate copilot-instructions.md'),
        ],
        'notes': [
            'Creates the project memory the agent loads on every turn.',
            'It is plain markdown — edit it freely after generation.',
        ],
        'tip': 'Treat /init output as a draft. Trim it before you commit.',
    },

    # 4 — /ask
    {
        'type': 'feature',
        'title': '/ask',
        'tagline': 'One-shot question — no tools, no edits',
        'commands': [
            ('/ask <q>', 'Answer-only mode — fastest, cheapest path'),
        ],
        'demo': 'Run /ask "what does this repo do?" while /init is still scanning — they happen in parallel.',
        'notes': [
            'Use when you want information, not action.',
        ],
    },

    # 5 — /rubber-duck (gem)
    {
        'type': 'feature',
        'title': '/rubber-duck',
        'gem': True,
        'tagline': 'Talk a problem out loud — the agent listens and probes',
        'commands': [
            ('/rubber-duck', 'Conversational thinking partner — no tools fire'),
        ],
        'notes': [
            'No edits, no plans, no commits. Pure exploration.',
            'Pairs well with /plan once the shape of the idea is clear.',
        ],
    },

    # 6 — /instructions
    {
        'type': 'feature',
        'title': '/instructions',
        'tagline': 'As small as possible — they ride every request',
        'commands': [
            ('copilot-instructions.md', 'Loaded on every turn'),
            ('AGENTS.md / CLAUDE.md',   'Auto-discovered alternates'),
        ],
        'notes': [
            'Every byte costs tokens on every prompt.',
            'Push detail into skills — keep instructions about taste & guardrails.',
        ],
        'tip': 'If a section is longer than five bullets, it probably wants to be a skill.',
    },

    # 7 — /skills
    {
        'type': 'feature',
        'title': '/skills',
        'tagline': 'On-demand expertise — loaded only when relevant',
        'commands': [
            ('/skills',        'List installed skills'),
            ('/skills <name>', 'Inspect one'),
        ],
        'notes': [
            'Live in .github/skills or .agents/skills or ship via plugins.',
            'Heavy detail with zero per-turn tax — opposite of instructions.',
        ],
    },

    # 8 — --context (instructions vs skills)
    {
        'type': 'feature',
        'title': 'Context  ·  instructions vs skills',
        'tagline': '~200K tokens on most models — spend them deliberately',
        'commands': [
            ('Instructions', 'Loaded EVERY turn — keep minimal'),
            ('Skills',       'Loaded ON DEMAND — keep detailed'),
            ('/context',    'Show context window token usage and visualization'),
            ('/usage',    'Display session usage metrics and statistics'),
        ],
        'tip': 'When copilot-instructions.md keeps growing, you probably need a new skill.',
    },

    # 9 — /compact + /clear
    {
        'type': 'feature',
        'title': '/compact  ·  /clear',
        'tagline': 'Keep the context window honest',
        'commands': [
            ('/compact', 'Summarise conversation so far, free tokens'),
            ('/clear',   'Wipe the window entirely'),
            ('auto',     'Auto-compaction triggers around 95% full'),
        ],
        'tip': 'Clear between unrelated tasks — old context turns into noise.',
    },

    # 10 — /agents
    {
        'type': 'feature',
        'title': '/agents',
        'tagline': 'Custom sub-agents — own prompt, own scope',
        'commands': [
            ('/agents',        'List & manage your agents'),
            ('/agents create', 'New agent: name, description, system prompt'),
        ],
        'demo': 'Yours, today:\n  • jira-ticket-composer\n  • adr-generator\n  • product-owner-translator',
        'notes': [
            'Each agent has its own model and tool surface.',
            'Invoke from the main agent like any other tool.',
        ],
    },

    # 12 — Modes
    {
        'type': 'feature',
        'title': 'Modes  ·  /plan  ·  /autopilot',
        'tagline': 'Dial in how aggressive the agent should be',
        'commands': [
            ('/plan',      'Read-only — interview you, draft a plan, no edits'),
            ('/autopilot', 'Approve-everything — runs ahead without prompts'),
            ('default',    'Asks before destructive or shared-state actions'),
        ],
        'tip': 'Use /plan to align, then drop into /autopilot for execution.',
    },

    # 13 — /model
    {
        'type': 'feature',
        'title': '/model',
        'tagline': 'Pick the brain for the job',
        'commands': [
            ('/model',     'Switch model mid-session'),
            ('Opus 4.7',   'Heaviest reasoning — slower, deeper'),
            ('Sonnet 4.6', 'Daily driver — fast and smart'),
            ('Haiku 4.5',  'Cheapest — quick edits & checks'),
        ],
        'tip': 'Most work fits Sonnet. Reach for Opus on hard design, Haiku for grunt work.',
    },

    # 14 — Break / Questions
    {
        'type': 'section',
        'title': 'Break',
        'subtitle': 'Questions so far?',
    },

    # 15 — /research
    {
        'type': 'feature',
        'title': '/research',
        'tagline': 'Deep, multi-source investigation',
        'commands': [
            ('/research <q>', 'Spawns research sub-agents, returns a synthesised report'),
        ],
        'demo': '/research "what are the breaking changes between the current Angular version and the latest?"',
        'notes': [
            'Heavier and slower than /ask — pays off for migration plans, dep audits, RFCs.',
        ],
    },

    # 16 — /review
    {
        'type': 'feature',
        'title': '/review',
        'tagline': 'Self-review before you tap a human',
        'commands': [
            ('/review', 'Read the diff on the current branch, flag issues'),
        ],
        'notes': [
            'Catches the cheap stuff — typos, dead code, missed nulls.',
            'Saves reviewer time for the things only humans can judge.',
        ],
    },

    # 17 — /add-dir
    {
        'type': 'feature',
        'title': '/add-dir',
        'tagline': 'Multi-repo projects',
        'commands': [
            ('/add-dir <path>', 'Expose another directory to the agent'),
        ],
        'notes': [
            'Use for backend + frontend in separate repos, or shared libs.',
            'The agent refuses paths outside the workspace — this is the opt-in.',
        ],
    },

    # 18 — /keep-alive
    {
        'type': 'feature',
        'title': '/keep-alive',
        'tagline': 'Stop the session from idling out',
        'commands': [
            ('/keep-alive on',  'Prevent sleep during long-running tasks'),
            ('/keep-alive off', 'Back to normal'),
        ],
        'tip': 'Turn on before /fleet or long builds. Remember to turn it off.',
    },

    # 19 — /fleet
    {
        'type': 'feature',
        'title': '/fleet',
        'tagline': 'Parallel cloud agents on separate problems',
        'commands': [
            ('/fleet <task>', 'Spawn a cloud agent in its own worktree'),
        ],
        'demo': 'Fan out: solve a timeout issue · upgrade dependencies · fix coding style — all in parallel.',
        'notes': [
            'Each task gets a clean branch. Review and merge whichever you like.',
        ],
    },

    # 20 — /tasks
    {
        'type': 'feature',
        'title': '/tasks',
        'tagline': 'See what your fleet is doing',
        'commands': [
            ('/tasks',      'List running & completed cloud tasks'),
            ('/tasks <id>', 'Inspect output of a specific task'),
        ],
        'tip': 'Run /tasks while /fleet is grinding — no babysitting required.',
    },

    # 21 — /diff
    {
        'type': 'feature',
        'title': '/diff',
        'tagline': 'Inline diff with a comment loop',
        'commands': [
            ('/diff',   'Show the diff for the current branch'),
            ('press c', 'Drop a comment on a line — fed back to the agent'),
        ],
        'tip': 'A comment-driven review loop without leaving the terminal.',
    },

    # 22 — /mcp
    {
        'type': 'feature',
        'title': '/mcp',
        'tagline': 'Bring external tools into the agent',
        'commands': [
            ('/mcp',   'List configured MCP servers'),
            ('codacy', 'Code quality & security scan results'),
            ('sentry', 'Surface real stack traces from production'),
        ],
        'notes': [
            'MCP = Model Context Protocol. Open standard, growing ecosystem.',
            'Add servers via .mcp.json or the global config.',
        ],
    },

    # 23 — JetBrains multi-window
    {
        'type': 'feature',
        'title': 'JetBrains  ·  Multiple windows',
        'tagline': 'Run several Copilot panes side-by-side',
        'notes': [
            'IntelliJ / WebStorm / PyCharm: open more than one Copilot tool window.',
            'One for the feature, one for /research, one watching /fleet — all visible.',
        ],
        'tip': 'Treat each window like a separate session — own model, own scope.',
    },

    # 24 — /chronicle (gem)
    {
        'type': 'feature',
        'title': '/chronicle',
        'gem': True,
        'tagline': 'The CLI remembers — and can teach you about you',
        'commands': [
            ('/chronicle standup', 'Daily standup auto-generated from session history'),
            ('/chronicle tips',    'Personalised coaching from how you actually use the CLI'),
            ('/chronicle improve', 'Suggests edits to copilot-instructions.md from real friction'),
        ],
        'demo': 'Ask it: "today we worked on instruction files — what skills did I ask you to remove?"',
        'notes': [
            'Built on session transcripts — privacy stays local.',
        ],
    },

    # 25 — theme
    {
        'type': 'feature',
        'title': 'theme',
        'tagline': 'Make it yours',
        'commands': [
            ('/theme',        'Pick a colour scheme'),
            ('settings.json', 'Persist your choice'),
        ],
        'notes': [
            'Small thing, but you stare at it all day.',
        ],
    },

    # 26 — Demo: Hera
    {
        'type': 'demo',
        'title': 'Hera - The Coding Agent',
        'lines': [
            'The intelligent AI coding agent',
            '',
            'Hera is designed to assist developers by ',
            'automating coding tasks, generating solutions,',
            'and providing programming guidance.',
        ],
    },

    # 27 — Demo: OKRs 2026
    {
        'type': 'section',
        'title': 'OKRs 2026',
        'subtitle': 'Most of the work done for you!',
    },

    # 28 — Demo: Meeting Email Composer
    {
        'type': 'demo',
        'title': 'Demo  ·  Meeting Email Composer',
        'lines': [
            'A meeting about reviewing and refining the Roadmap',
        ],
    },

    # 29 — Demo: AI Slop
    {
        'type': 'demo',
        'title': 'AI Slop',
        'lines': [
            'How to recognise — and avoid — generated output that',
            'looks fine but adds noise.',
            '',
            '• Over-eager comments',
            '• Defensive code for impossible states',
            '• "Helpful" abstractions you did not ask for',
            '',
            'Tight instructions + skills are the cure.',
        ],
    },

    # 30 — Extras: Ctrl+Q, Esc Esc, shell, /delegate
    {
        'type': 'feature',
        'title': 'Extras  ·  if we still have time',
        'tagline': 'Small moves with big quality-of-life payoff',
        'commands': [
            ('Ctrl+Q',       'Enqueue — line up your next message while the agent is still talking'),
            ('Esc Esc',      'Edit your previous message and re-run with the fix'),
            ('! git status', 'Prefix any line with ! to run a shell command directly'),
            ('/delegate',    'Hand a task to a sub-agent without leaving your seat'),
        ],
        'tip': 'Ctrl+Q + Esc Esc together turn a chat into a conversation you can actually steer.',
    },

    # 31 — Hidden gems pair
    {
        'type': 'feature',
        'title': 'Hidden gems',
        'gem': True,
        'tagline': 'Two more to keep in your back pocket',
        'commands': [
            ('--resume', 'Pick up a previous session where you left off'),
            ('hooks',    'Run shell commands on tool events (settings.json)'),
        ],
        'notes': [
            'Hooks are the secret weapon — auto-format on save, log every tool call, the works.',
        ],
    },

    # 32 — Questions?
    {
        'type': 'closing',
        'title': 'Questions?',
        'contact': [
            'Ahmed Dabak',
            'contact@ahmeddabak.me',
        ],
    },

    # 33 — Thank you (funny)
    {
        'type': 'thanks',
        'title': 'Thanks for listening!',
        'lines': [
            'May your tokens be plentiful',
            'and your hallucinations few.',
            '',
            'Now go /clear, /init somewhere fresh,',
            'and let an agent take the boring stuff.',
            '',
            '— see you in the terminal —',
        ],
    },
]


# ── Rendering ───────────────────────────────────────────────────────────────
def render_footer(idx: int, total: int, cols: int, rows: int):
    move(rows, 1)
    clear_line()
    parts = (
        f'{GREY_DIM}slide {RESET}{ORANGE}{idx + 1}{RESET}'
        f'{GREY_DIM} / {total}{RESET}'
        f'{GREY_DARK}   {RESET}'
        f'{GREY_DIM}← →  navigate{RESET}'
        f'{GREY_DARK}   {RESET}'
        f'{GREY_DIM}q  quit{RESET}'
    )
    out(center(parts, cols))


def render_goto_prompt(buffer: str, cols: int, rows: int):
    move(rows - 1, 1)
    clear_line()
    prompt = f'{YELLOW}go to slide:{RESET} {WHITE}{buffer}{RESET}{GREY_DIM}_  (Enter to jump, Esc to cancel){RESET}'
    out(center(prompt, cols))


def render_title(cols: int, rows: int):
    art_h = len(TITLE_ART_TOP)
    cli_h = len(TITLE_ART_BOTTOM)
    block_h = art_h + cli_h + 5
    start = max(2, (rows - block_h) // 2)

    for i, line in enumerate(TITLE_ART_TOP):
        move(start + i, 1)
        out(center(f'{ORANGE}{line}{RESET}', cols))

    for i, line in enumerate(TITLE_ART_BOTTOM):
        move(start + art_h + 1 + i, 1)
        out(center(f'{CYAN}{line}{RESET}', cols))

    move(start + art_h + cli_h + 2, 1)
    out(center(f'{GREY}A practical tour of GitHub Copilot in the terminal{RESET}', cols))

    move(start + art_h + cli_h + 3, 1)
    out(center(f'{GREY_DIM}by {RESET}{CYAN}Ahmed Dabak{RESET}', cols))

    move(start + art_h + cli_h + 5, 1)
    hint = (
        f'{GREY_DIM}press {RESET}{YELLOW}→{RESET}{GREY_DIM} or {RESET}'
        f'{YELLOW}SPACE{RESET}{GREY_DIM} to begin{RESET}'
    )
    out(center(hint, cols))


def render_callout(text: str, label: str, color: str,
                   start_row: int, left: int, content_w: int) -> int:
    inner_w = min(content_w - 2, 78)
    text_w = inner_w - 2

    lines = []
    for paragraph in text.split('\n'):
        wrapped = wrap_text(paragraph, text_w)
        lines.extend(wrapped if wrapped else [''])

    row = start_row
    move(row, left)
    label_segment = f' {color}{label}{RESET}{GREY_DIM} '
    label_w = vlen(label_segment)
    fill = max(0, inner_w - label_w - 1)
    out(f'{GREY_DIM}{TL}{HZ}{label_segment}{HZ * fill}{TR}{RESET}')
    row += 1

    for line in lines:
        move(row, left)
        out(f'{GREY_DIM}{VT}{RESET} {WHITE}{pad(line, text_w)}{RESET} {GREY_DIM}{VT}{RESET}')
        row += 1

    move(row, left)
    out(f'{GREY_DIM}{BL}{HZ * inner_w}{BR}{RESET}')
    row += 1
    return row


def render_feature(slide: dict, cols: int, rows: int):
    left = max(4, cols // 12)
    content_w = cols - 2 * left
    row = 3

    title = slide['title']
    gem = slide.get('gem', False)
    gem_tag = f'   {YELLOW}💡  hidden gem{RESET}' if gem else ''
    move(row, left)
    out(f'{ORANGE}▍{RESET} {BOLD}{WHITE}{title}{RESET}{gem_tag}')
    row += 1

    if slide.get('tagline'):
        move(row, left + 2)
        out(f'{GREY}{slide["tagline"]}{RESET}')
        row += 1

    row += 1
    move(row, left)
    rule_w = min(content_w, 76)
    out(f'{GREY_DARK}{HZ * rule_w}{RESET}')
    row += 2

    if slide.get('commands'):
        cmds = slide['commands']
        col_w = max(vlen(c[0]) for c in cmds) + 2
        for cmd, desc in cmds:
            if row >= rows - 3:
                break
            move(row, left)
            out(f'{ORANGE_HI}{cmd}{RESET}')
            move(row, left + col_w + 2)
            out(f'{GREY}{desc}{RESET}')
            row += 1
        row += 1

    if slide.get('notes'):
        for note in slide['notes']:
            if row >= rows - 3:
                break
            move(row, left)
            out(f'{PURPLE}•{RESET} {WHITE}{note}{RESET}')
            row += 1
        row += 1

    if slide.get('demo') and row < rows - 5:
        row = render_callout(slide['demo'], '🎯 Demo', CYAN, row, left, content_w)
        row += 1

    if slide.get('tip') and row < rows - 4:
        row = render_callout(slide['tip'], '💡 Tip', YELLOW, row, left, content_w)


def render_section(slide: dict, cols: int, rows: int):
    title = slide['title']
    subtitle = slide.get('subtitle', '')

    big = [
        f'{ORANGE}━━━━━  {title.upper()}  ━━━━━{RESET}',
    ]
    block_h = 3
    start = max(3, (rows - block_h) // 2)

    move(start, 1)
    out(center(big[0], cols))

    if subtitle:
        move(start + 2, 1)
        out(center(f'{GREY}{subtitle}{RESET}', cols))


def render_demo(slide: dict, cols: int, rows: int):
    title = slide['title']
    lines = slide.get('lines', [])

    block_h = len(lines) + 4
    start = max(3, (rows - block_h) // 2)

    move(start, 1)
    out(center(f'{ORANGE}▍{RESET} {BOLD}{WHITE}{title}{RESET}', cols))

    move(start + 1, 1)
    rule = f'{GREY_DARK}{HZ * min(60, cols - 8)}{RESET}'
    out(center(rule, cols))

    for i, line in enumerate(lines):
        move(start + 3 + i, 1)
        if line.startswith('•'):
            out(center(f'{CYAN}{line}{RESET}', cols))
        elif not line.strip():
            pass
        else:
            out(center(f'{WHITE}{line}{RESET}', cols))


def render_closing(slide: dict, cols: int, rows: int):
    art = [
        ' ██████╗ ██╗   ██╗███████╗███████╗████████╗██╗ ██████╗ ███╗   ██╗███████╗ ██████╗',
        '██╔═══██╗██║   ██║██╔════╝██╔════╝╚══██╔══╝██║██╔═══██╗████╗  ██║██╔════╝ ╚════██╗',
        '██║   ██║██║   ██║█████╗  ███████╗   ██║   ██║██║   ██║██╔██╗ ██║███████╗    ▄███╔╝',
        '██║▄▄ ██║██║   ██║██╔══╝  ╚════██║   ██║   ██║██║   ██║██║╚██╗██║╚════██║    ▀▀══╝ ',
        '╚██████╔╝╚██████╔╝███████╗███████║   ██║   ██║╚██████╔╝██║ ╚████║███████║    ██╗   ',
        ' ╚══▀▀═╝  ╚═════╝ ╚══════╝╚══════╝   ╚═╝   ╚═╝ ╚═════╝ ╚═╝  ╚═══╝╚══════╝    ╚═╝   ',
    ]
    art_w = max(vlen(l) for l in art)

    # If terminal too narrow, fall back to plain text
    use_art = cols >= art_w + 4

    contact = slide.get('contact', [])
    block_h = (len(art) if use_art else 3) + 4 + len(contact)
    start = max(3, (rows - block_h) // 2)

    if use_art:
        for i, line in enumerate(art):
            move(start + i, 1)
            out(center(f'{ORANGE}{line}{RESET}', cols))
        row = start + len(art) + 2
    else:
        move(start, 1)
        out(center(f'{ORANGE}{BOLD}QUESTIONS?{RESET}', cols))
        row = start + 2

    move(row, 1)
    out(center(f'{GREY}Thanks for sticking around.{RESET}', cols))
    row += 2

    for line in contact:
        move(row, 1)
        out(center(f'{CYAN}{line}{RESET}', cols))
        row += 1


def render_thanks(slide: dict, cols: int, rows: int):
    art = [
        '████████╗██╗  ██╗ █████╗ ███╗   ██╗██╗  ██╗███████╗',
        '╚══██╔══╝██║  ██║██╔══██╗████╗  ██║██║ ██╔╝██╔════╝',
        '   ██║   ███████║███████║██╔██╗ ██║█████╔╝ ███████╗',
        '   ██║   ██╔══██║██╔══██║██║╚██╗██║██╔═██╗ ╚════██║',
        '   ██║   ██║  ██║██║  ██║██║ ╚████║██║  ██╗███████║',
        '   ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═══╝╚═╝  ╚═╝╚══════╝',
    ]
    art_w = max(vlen(l) for l in art)
    use_art = cols >= art_w + 4

    lines = slide.get('lines', [])
    block_h = (len(art) if use_art else 3) + 2 + len(lines)
    start = max(3, (rows - block_h) // 2)

    if use_art:
        for i, line in enumerate(art):
            move(start + i, 1)
            out(center(f'{ORANGE}{line}{RESET}', cols))
        row = start + len(art) + 2
    else:
        move(start, 1)
        out(center(f'{ORANGE}{BOLD}THANKS!{RESET}', cols))
        row = start + 2

    palette = [WHITE, WHITE, GREY_DIM, CYAN, CYAN, GREY_DIM, PURPLE]
    for i, line in enumerate(lines):
        move(row, 1)
        if not line.strip():
            row += 1
            continue
        color = palette[i] if i < len(palette) else WHITE
        if line.startswith('—'):
            out(center(f'{ITAL}{GREY}{line}{RESET}', cols))
        else:
            out(center(f'{color}{line}{RESET}', cols))
        row += 1


def render_slide(slide: dict, idx: int, total: int):
    cols, rows = shutil.get_terminal_size((80, 24))
    cls()

    t = slide['type']
    if t == 'title':
        render_title(cols, rows)
    elif t == 'feature':
        render_feature(slide, cols, rows)
    elif t == 'section':
        render_section(slide, cols, rows)
    elif t == 'demo':
        render_demo(slide, cols, rows)
    elif t == 'closing':
        render_closing(slide, cols, rows)
    elif t == 'thanks':
        render_thanks(slide, cols, rows)

    render_footer(idx, total, cols, rows)


# ── Main loop ───────────────────────────────────────────────────────────────
def main():
    fd = sys.stdin.fileno()
    if not os.isatty(fd):
        print('This presentation needs an interactive terminal.', file=sys.stderr)
        sys.exit(1)

    total = len(SLIDES)
    idx = 0
    in_goto = False
    g_buffer = ''

    old_attrs = setup_raw(fd)
    enter_alt()
    hide_cursor()

    try:
        while True:
            render_slide(SLIDES[idx], idx, total)
            if in_goto:
                cols, rows = shutil.get_terminal_size((80, 24))
                render_goto_prompt(g_buffer, cols, rows)
            sys.stdout.flush()

            key = get_key(fd)
            if key is None:
                continue

            if in_goto:
                if key == 'ENTER':
                    if g_buffer:
                        try:
                            target = int(g_buffer) - 1
                            if 0 <= target < total:
                                idx = target
                        except ValueError:
                            pass
                    in_goto = False
                    g_buffer = ''
                elif key in ('ESC', 'CTRL_C'):
                    in_goto = False
                    g_buffer = ''
                elif key == 'BACKSPACE':
                    g_buffer = g_buffer[:-1]
                elif isinstance(key, str) and len(key) == 1 and key.isdigit():
                    g_buffer += key
                continue

            if key in ('q', 'Q', 'ESC', 'CTRL_C'):
                break
            if key in ('RIGHT', 'l', 'n', ' '):
                idx = min(total - 1, idx + 1)
            elif key in ('LEFT', 'h', 'p'):
                idx = max(0, idx - 1)
            elif key == 'g':
                in_goto = True
                g_buffer = ''
            elif key == 'G':
                idx = total - 1
            elif key == '0':
                idx = 0
    finally:
        show_cursor()
        leave_alt()
        restore_term(fd, old_attrs)
        sys.stdout.flush()


if __name__ == '__main__':
    main()
