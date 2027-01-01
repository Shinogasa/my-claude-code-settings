#!/usr/bin/env python3
"""secret を含みうるファイル、環境変数とエイリアスの値、gh のトークンが、AIのツール呼び出しで出力されるのを止める PreToolUse フック。

使い方: guard-secret-read.py（入力は stdin の JSON。exit 0 で許可、exit 2 でブロック）
設計: docs/superpowers/specs/2026-10-29-secret-read-guard-design.md、判断の経緯: docs/adr/0043-secret-read-guard.md

permissions.deny（層1）は一覧に載せた場所しか止めない。このフック（層2）は、一覧に無いファイルも
「場所 × 権限」で判定して止める。対象範囲は ~/.config 配下と、ホーム直下のドットファイル・ドットディレクトリ。
その中で、本人だけが読める権限（600 など）の通常ファイルを secret とみなす。
判定できないとき（stat が失敗する、解析で例外が出る）は、対象範囲に見えるなら止める（fail-close）。

守るのは、うっかり読んで出力してしまう事故だけである。Bash はコマンドの文字列から推定しているので、
意図して書き換えたコマンドは見抜けない。Claude Code にだけ登録し、Codex（codex/hooks.json）には登録しない。
"""
import ast
import copy
import functools
import glob
import json
import os
import pwd
import re
import shlex
import stat
import sys
import time
import traceback
from pathlib import Path
from typing import NamedTuple

# permissions.deny の正本。実機で、deny が Read ツールにしか効かず Bash の cat には効かないと分かった（2026-10-30）。
# そのため同じ一覧をフックでも読み、Read・Grep・Bash のどれでも、権限に関係なく止める
SETTINGS_TEMPLATE = Path(__file__).resolve().parent.parent / "settings.json.template"
DENY_READ_RULE = re.compile(r"^Read\((.+)\)$")

# 権限ではなく場所で例外にする置き場所。
# 前半は、Claude Code 自身が作る600のファイルのうち、作業で読むもの。
# 後半は、設定リポジトリが管理する場所（setup.sh のリンク先）。ホストでは symlink で実体がリポジトリにあるので
# もともと対象範囲の外だが、devcontainer ではコピーで置かれる。secret を置かない場所として扱う
EXEMPT_DIRS = (
    ".claude/projects", ".claude/state", ".claude/plugins", ".claude/plans", ".claude/jobs", ".claude/tasks",
    ".claude/rules", ".claude/agents", ".claude/skills", ".claude/hooks", ".claude/commands",
    ".claude/output-styles", ".claude/bin", ".agents/skills",
)
# 解決前の文字列が対象範囲を指しているように見える書き方
HOME_DOT_PREFIXES = ("~/.", "$HOME/.", "${HOME}/.")
ALLOW, BLOCK, UNKNOWN = "allow", "block", "unknown"
BLOCK_EXIT = 2

# 中身を出さないコマンド。対象範囲のパスを引数に取っても通す
METADATA_COMMANDS = frozenset({
    "ls", "stat", "test", "[", "file", "wc", "du", "cd", "realpath", "readlink", "basename", "dirname",
    "echo", "printf", "export", "true", "false", "type", "which", "show-config-structure",
    "mkdir", "touch", "rmdir", "rm", "mktemp",
})
# 中身を出さないコマンドのうち、出力が名前の一覧ではないもの。パイプの後段に渡しても読み取りにならない
NON_LISTING_COMMANDS = frozenset({
    "show-config-structure", "echo", "printf", "export", "true", "false", "type", "which",
    "mkdir", "touch", "rmdir", "rm", "mktemp",
})
# HOME を書き込み先に取りうる組み込みコマンド
HOME_WRITERS = frozenset({"unset", "read", "mapfile", "readarray", "declare", "typeset", "readonly", "local", "export"})
# 権限を絞るだけの chmod のモード（600・0700、go-rwx、u+x など）。権限を広げる変更は、権限で判定するガードをすり抜けさせる
TIGHTENING_NUMERIC_MODE = re.compile(r"^0?[0-7]?[0-7]00$")
TIGHTENING_SYMBOLIC_CLAUSE = re.compile(r"^(?:[ugoa]*-[rwxXst]+|u[+=][rwxXst]*)$")
# find でも、これらがあれば中身を出しうる
FIND_OUTPUT_ACTIONS = frozenset({"-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprintf", "-fls"})
FIND_EXEC_ACTIONS = frozenset({"-exec", "-execdir"})
# find -exec で動かしても、中身を出さないコマンド
FIND_SAFE_EXECS = frozenset({"test", "[", "stat", "ls", "file", "wc", "basename", "dirname", "realpath", "readlink"})
# 語の区切りになる文字。この直後の # はコメントの始まり。( と ) は $((...)) の閉じと区別できないので入れない
WORD_BOUNDARY_CHARS = frozenset(" \t\n;&|<>")
# コメントに見えても、これを含むなら bash ではコメントでない（${...} の中など）おそれがあるので、除かずに判定に回す
COMMENT_DOUBT_MARKERS = ("}", "$(", "`", "<(")
# 単純コマンドの区切りに使う文字。; & | ( ) と改行
SEPARATOR_CHARS = frozenset(";&|()\n")
# 出力側のリダイレクト。直後のトークンは書き込み先なので判定しない
OUTPUT_REDIRECTS = frozenset({">", ">>", ">&", "&>", ">|", "&>>"})
# 先頭にあっても本体のコマンドではないもの
WRAPPERS = frozenset({"env", "sudo", "command", "exec", "time", "nohup", "rtk", "nice", "timeout", "caffeinate"})
ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
GLOB_CHARS = re.compile(r"[*?\[]")
DURATION = re.compile(r"^\d+(\.\d+)?[smhd]?$")
# パスではなくコードや文として書かれた引数（python3 -c "..." など）
CODE_LIKE = re.compile(r"[\s()'\";]")
HOME_VARIABLE = re.compile(r"\$\{HOME\}|\$HOME(?![A-Za-z0-9_])")
VARIABLE_REFERENCE = re.compile(r"\$\{?([A-Za-z_]\w*)")
# エイリアスの値が入った変数（zsh の aliases など、bash の BASH_ALIASES）の参照。名前だけを出す ${(k)aliases} は除く
ALIAS_TABLE_REFERENCE = re.compile(r"\$\{?(?!\(o?ko?\))(?:\([^)]*\))?((?:dis_)?[gs]?aliases|BASH_ALIASES)\b")
ALIAS_VALUES_REASON = ("エイリアスの値を出すコマンドです。名前だけ見るなら、zsh は print -l ${(k)aliases}、"
                       "bash は compgen -a を使って")
# 名前にこれらの部分を含む環境変数は、値が secret でありうる
SECRET_NAME_PARTS = frozenset({
    "TOKEN", "KEY", "SECRET", "PASSWORD", "PASSWD", "PASS", "CREDENTIAL", "CREDENTIALS", "AUTH", "PAT", "APIKEY",
    "DSN", "WEBHOOK",
})
# URL・URI と一緒にあれば、資格情報を含む接続文字列とみなす部分（DATABASE_URL、REDIS_URL など）
CONNECTION_NAME_PARTS = frozenset({
    "DATABASE", "DB", "REDIS", "MONGO", "MONGODB", "POSTGRES", "POSTGRESQL", "MYSQL", "AMQP", "RABBITMQ", "BROKER",
})
# 環境変数の secret は大文字スネークで書く。小文字は、同じコマンドで代入したときだけ判定する（for key in ... は通す）
SECRET_NAME_SHAPE = re.compile(r"^[A-Z_][A-Z0-9_]*$")
# 語の頭にある代入（token=...、export api_key=...）。代入した名前を覚える
ASSIGNED_NAME = re.compile(r"(?:^|[\s;&|(])([A-Za-z_]\w*)\+?=")
# 単一引用符の中を、後で別の場所が展開しうるコマンド（インタプリタのほか）
DEFERRED_EXPANDERS = frozenset({
    "envsubst", "trap", "watch", "ssh", "su", "script", "parallel", "xargs", "dash", "ksh", "mksh", "csh", "tcsh",
})
# HOME の差し替え先として通す、作ったばかりの一時ディレクトリ（$(mktemp -d) など）
MKTEMP_BODY = re.compile(r"^\s*mktemp(?:\s+[\w./%-]+)*\s*$")
TEMP_ROOTS = ("/tmp", "/private/tmp")
# シェルの変数を一覧で出すコマンド。引数なしで動かすと値まで出る
SHELL_DUMPERS = frozenset({"set", "export", "declare", "typeset"})
# 引数や本文をコードとして実行するコマンド。文字列の中に書かれたパスを読みうる
INTERPRETER = re.compile(
    r"^(?:python[0-9.]*|node(?:js)?|deno|bun|tsx|ts-node|ruby|perl|php|lua|sh|bash|zsh|fish|osascript"
    r"|awk|gawk|sed|sqlite3|eval|source|\.)$"
)
# パイプの前段から名前の一覧を受け取っても、名前を文字列として扱うだけのコマンド。これ以外の後段は止める
SAFE_CONSUMERS = frozenset({
    "grep", "egrep", "fgrep", "head", "tail", "sort", "uniq", "wc", "cut", "tr", "column", "nl", "cat", "less", "more",
    "tee", "rev", "fold", "fmt", "comm",
})
AWK_COMMANDS = frozenset({"awk", "gawk", "mawk", "nawk"})
# awk の ENVIRON[...]。添字が文字列だけなら、その名前を group(1) に取る
AWK_ENVIRONMENT_VALUE = re.compile(r'\bENVIRON\s*\[(?:\s*"([^"]*)"\s*\])?')
# gh auth status の、トークンを出すオプション。-at のように、値を取らない -a とまとめた形も含む
GH_SHOW_TOKEN_OPTION = re.compile(r"^(?:-a*t|--show-token)")
# 単独の / を区切り文字や置き換える文字として受け取るコマンド。ディレクトリを渡しても中を走査しない
DELIMITER_COMMANDS = frozenset({"cut", "awk", "gawk", "tr", "sed"})
# 最初の引数（か -e の値）が、パスではなく検索語になるコマンド
SEARCH_COMMANDS = frozenset({"grep", "egrep", "fgrep", "rg"})
# 直後の語から本体のコマンドが始まる、シェルの予約語
SHELL_KEYWORDS = frozenset({"do", "then", "else", "elif", "if", "while", "until", "!", "{"})
# 複合コマンドの終わり。直後のパイプには、中で出した一覧がまとめて流れる
GROUP_ENDS = frozenset({"done", "fi", "}", "esac"})
GROUP_STARTS = frozenset({"for", "while", "until", "if", "{", "case"})
# 次の語を、検索語ではなく読む対象の指定として受け取るオプション
# g の前に置けるのは、値を取らない文字だけ（-tsvg は -t に svg を渡す形）
GLOB_OPTION = re.compile(r"-[abcFHhIiLlNnoPpqSsUuvwxz0]*g|--(?:i?glob|incl?u?d?e?)")
# 次の語が検索語になるオプション。-etype のように検索語をくっつけた形は、次の語が読む対象になるので当てない
PATTERN_NEXT_OPTION = re.compile(r"-[abcEFGHhIiLlNnoPpqRrSsUuvwxyZz0]*e")
SAVED_LIST_REASON = "secret を含みうる場所の一覧を、後で開きうるファイルへ書き出しています"
# for の値を1つずつ代入して判定する組み合わせの上限。超えたら、変数の値は分からないものとして判定する
MAX_LOOP_COMBINATIONS = 64
# s#a#b#g の形だけの sed スクリプト。e・w・r など、実行や読み書きをする指定は含まない
SED_SUBSTITUTION = re.compile(r"\s*s([^\w\s\\])(?:\\.|(?!\1)[^\\])*\1(?:\\.|(?!\1)[^\\])*\1[gIip0-9]*\s*", re.DOTALL)
# awk のスクリプトが、名前を受け取ってファイルを開いたりコマンドを動かしたりする書き方
AWK_READS = re.compile(r"getline|system|\||<|ARGV|@")
# 変数が空かどうかだけを見る書き方。値は出ない
EXISTENCE_CHECK = re.compile(
    r"(?:^|[;&|(\n]|\b(?:if|while|until|then|do|else|elif)\s|!\s|-c\s+['\"])\s*(?:\[\[?|test)\s+(?:!\s+)?-[nz]\s+\"\$(?:[A-Za-z_]\w*|\{[A-Za-z_]\w*(?::?[-+]\w*)?\})\""
    r"|\$\{[A-Za-z_]\w*:?\+\w*\}")
# 実行するコマンドを、値を展開した形で出すシェルの設定
SHELL_TRACE = re.compile(r"\bset\s+-\w*x|xtrace|(?:^|\s)-\w*x\b|\b(?:ba|z|da)?sh\s+(?:-\S+\s+)*-\w*x")
# 文字列をコードとして実行しうる Python の名前。heredoc の中にあれば、文字列の中のパスも読みうる
PYTHON_RUNNERS = re.compile(r"^(?:subprocess|popen\w*|system|exec\w*|eval|compile|spawn\w*|posix_spawn\w*|pty|runpy|importlib"
                            r"|__import__|split|splitlines|rsplit|getattr|globals|locals|vars|__builtins__|builtins|asyncio|pexpect|paramiko|sh)$", re.IGNORECASE)
# heredoc を標準入力から受け取る Python の形
PYTHON_HEAD = re.compile(r"^\s*(?:\S*/)?python[0-9.]*(?:\s+-[IuBE]+)*(?:\s+-(?:\s+[^<>]*)?)?\s*$")
# パスを省くと作業ディレクトリを再帰的に走査するコマンド
ALWAYS_RECURSIVE = frozenset({"rg", "ag", "ack"})
# 再帰検索の範囲を調べるときに入らないディレクトリ。数が多く、ここに置かれた .env は配布物の見本である
UNSCANNED_DIRS = frozenset({".git", "node_modules"})
# 絞り込みのうち、どのファイルに当たるかを読み切らない書き方。rg の / を含む形は、探す場所ではなく作業ディレクトリが基準になる
UNINTERPRETED_FILTER = re.compile(r"[/\[]")
# 再帰検索の範囲を調べる時間の期限。フック全体の制限（10秒）に達すると、止めずに通ってしまう。
# 1つのコマンドに検索がいくつあっても超えないよう、フックの起動から数える（フックは1回の判定ごとに起動し直される）
SCAN_DEADLINE = time.monotonic() + 4


class SearchSyntax(NamedTuple):
    """検索コマンドのオプションのうち、値を取るものと、ファイルの中身を出さないもの。"""
    value_letters: str
    value_names: frozenset
    names_only: frozenset


GREP_SYNTAX = SearchSyntax(
    "ABCDdefm",
    frozenset({"--after-context", "--before-context", "--context", "--max-count", "--regexp", "--file", "--include",
               "--exclude", "--exclude-dir", "--exclude-from", "--directories", "--devices", "--label"}),
    frozenset({"-l", "-L", "-c", "-q", "--files-with-matches", "--files-without-match", "--count", "--quiet", "--silent"}),
)
RG_SYNTAX = SearchSyntax(
    "ABCEMTdefgjmrt",
    frozenset({"--after-context", "--before-context", "--context", "--max-count", "--regexp", "--file", "--glob", "--iglob",
               "--type", "--type-not", "--type-add", "--type-clear", "--replace", "--max-depth", "--max-columns",
               "--max-filesize", "--sort", "--sortr", "--threads", "--encoding", "--engine", "--color", "--colors",
               "--ignore-file", "--pre", "--pre-glob", "--context-separator", "--path-separator"}),
    frozenset({"-l", "-c", "-q", "--files-with-matches", "--files-without-match", "--count", "--count-matches", "--quiet",
               "--files"}),
)
# heredoc の開始。<<EOF、<<-EOF、<<'EOF'、<<"EOF"、<<\EOF の形を受ける（<<< は here-string なので除く）
HEREDOC_OPENER = re.compile(r"<<(?!<)(-?)\s*(\\?)(['\"]?)([^\s'\"<>;&|()]+)\3")
# 文字列の中のパスが終わりうる文字
PATH_BREAK = re.compile(r"[\s;|&<>(),]")
# 親ディレクトリへ戻る書き方（../x、cd ..、dirname、Path の .parent）。文章の「...」は当てない
PARENT_REFERENCE = re.compile(r"(?<![\w.])\.\.(?![\w.])|\bdirname\b|\.parents?\b")
# macOS のパスの長さの上限。これより先は1つのパスではないので見ない
MAX_PATH_LENGTH = 1024
SUBSTITUTION_MARK = re.compile(r"__SUBST(\d+)__")
# コマンド置換を解析できなかったときに、ホームを指しうる書き方
HOME_REFERENCES = re.compile(r"(?:^|[\s=@:])~(?:/|\s|$)|\bHOME\b")


def resolve_home() -> str:
    """HOME が空でも判定できるよう、アカウントのホームへ倒す。"""
    return os.environ.get("HOME") or pwd.getpwuid(os.getuid()).pw_dir


def expand_variables(text: str, home: str, variables=None) -> str:
    """同じコマンドの中で代入した変数、$HOME（判定に使うホーム）、フックの環境の値の順に展開する。"""
    for name, value in (variables or {}).items():
        text = re.sub(r"\$\{" + name + r"\}|\$" + name + r"(?![A-Za-z0-9_])", lambda _: value, text)
    return os.path.expandvars(HOME_VARIABLE.sub(lambda _: home, text))


def expand(path: str, home: str, cwd: str) -> str:
    """~ をホームへ展開し、相対パスは cwd 起点で絶対パスにする。"""
    if path == "~" or path.startswith("~/"):
        path = home + path[1:]
    return os.path.join(cwd, path)


@functools.lru_cache(maxsize=None)
def real_path(path: str) -> str:
    """実体パス。1回の判定で同じパスを何度も調べるので、結果を使い回す（フックは1回の判定ごとに起動し直される）。"""
    return os.path.realpath(path)


def guarded_area(path: str, home: str) -> bool:
    """実体パスが対象範囲にあり、例外の場所に無いか。"""
    real = real_path(path)
    home_real = real_path(home)
    if not real.startswith(home_real + os.sep):
        return False
    rel = os.path.relpath(real, home_real)
    if not rel.startswith("."):
        return False
    return not any(rel == d or rel.startswith(d + os.sep) for d in EXEMPT_DIRS)


def glob_to_regex(pattern: str) -> str:
    """gitignore 形式（**・*・?）のパターンを、パス全体に当てる正規表現にする。"""
    out, index = [], 0
    while index < len(pattern):
        if pattern.startswith("**/", index):
            out.append("(?:.*/)?")
            index += 3
        elif pattern.startswith("**", index):
            out.append(".*")
            index += 2
        elif pattern[index] == "*":
            out.append("[^/]*")
            index += 1
        elif pattern[index] == "?":
            out.append("[^/]")
            index += 1
        else:
            out.append(re.escape(pattern[index]))
            index += 1
    return "^" + "".join(out) + "$"


@functools.lru_cache(maxsize=None)
def deny_read_rules() -> tuple:
    """テンプレートの deny のうち、Read(...) の括弧の中。"""
    rules = json.loads(SETTINGS_TEMPLATE.read_text(encoding="utf-8"))["permissions"]["deny"]
    return tuple(match.group(1) for match in map(DENY_READ_RULE.match, rules) if match)


@functools.lru_cache(maxsize=None)
def deny_patterns(home: str) -> tuple:
    """テンプレートの Read(...) の deny を、ホームを展開した正規表現にする。~/ と // の形だけを扱う。"""
    patterns = []
    for pattern in deny_read_rules():
        if pattern.startswith("~/"):
            pattern = home + pattern[1:]
        elif pattern.startswith("//"):
            pattern = pattern[1:]
        else:
            continue
        patterns.append(re.compile(glob_to_regex(pattern)))
    return tuple(patterns)


def is_denied(path: str, home: str) -> bool:
    """要求されたパスか、その実体が deny の一覧に当たるか。"""
    candidates = {os.path.normpath(path), real_path(path)}
    return any(p.match(c) for p in deny_patterns(home) for c in candidates)


@functools.lru_cache(maxsize=None)
def is_denied_anywhere(name: str, home: str) -> bool:
    """どのディレクトリにあっても deny の一覧に当たるファイル名か（//**/.env など）。"""
    return any(p.match("/" + name) for p in deny_patterns(home))


def denied_examples() -> list:
    """どのディレクトリにあっても deny の一覧に当たるファイル名の例。* には、実際によくある名前になる terraform を入れる。"""
    return [os.path.basename(rule).replace("*", "terraform") for rule in deny_read_rules() if rule.startswith("//**/")]


def is_owner_only_file(path: str) -> bool:
    st = os.stat(path)
    return stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode) & 0o077 == 0


def classify(path: str, home: str, cwd: str) -> str:
    """allow・block・unknown のどれかを返す。ディレクトリは、対象範囲にあれば中を走査されうるので止める。"""
    requested = expand(path, home, cwd)
    if is_denied(requested, home):
        return BLOCK
    target = real_path(requested)
    home_real = real_path(home)
    # ホームそのものや、その上のディレクトリを走査されると対象範囲まで届く
    if os.path.isdir(target) and (home_real + os.sep).startswith(target.rstrip(os.sep) + os.sep):
        return BLOCK
    if not guarded_area(target, home):
        return ALLOW
    try:
        if os.path.isdir(target):
            return BLOCK
        return BLOCK if is_owner_only_file(target) else ALLOW
    except OSError:
        return UNKNOWN


def guarded_prefixes(home: str) -> tuple:
    return HOME_DOT_PREFIXES + (real_path(home) + "/.", home + "/.")


def is_exempt_path(path: str, home: str) -> bool:
    """パスが、例外の場所の中だけを指すか。"""
    path = expand(HOME_VARIABLE.sub(lambda _: home, path), home, "/")
    if ".." in path or is_denied(path, home):
        return False
    rel = next((os.path.relpath(path, h) for h in (home, real_path(home)) if path.startswith(h + os.sep)), "")
    # 例外の場所からほかへ張った symlink は、実体で判定する
    return any(rel == d or rel.startswith(d + os.sep) for d in EXEMPT_DIRS) and not guarded_area(path, home)


def is_exempt_reference(text: str, start: int, end: int, home: str) -> bool:
    """文字列の start から end に書かれたパスが、例外の場所の中だけを指すと言い切れるか。

    空白や日本語を含むパスは end で切れている。引用符か行末までの、どこで終わっても例外の場所の中であることを確かめる。
    """
    text = text[:start + MAX_PATH_LENGTH]
    stop = re.compile(r"[\"'`\n]|$").search(text, end).start()
    # 引用符を閉じた直後に続くパス（"..."/x、"my skill"/x）は、どこまで続くか分からない
    if re.match(r"[\"'][\w./$*~-]", text[stop:stop + 2]):
        return False
    # 例外のディレクトリそのものの後ろの空白は、語の区切りとみなす（cd <例外の場所> && ls）
    if PATH_BREAK.match(text, end) and any(text[start:end].endswith("/" + d) for d in EXEMPT_DIRS):
        return is_exempt_path(text[start:end], home)
    ends = [end] + [m.start() for m in PATH_BREAK.finditer(text, end, stop)] + [stop]
    return all(is_exempt_path(text[start:e].replace("\\ ", " "), home) for e in ends)


def looks_guarded(text: str, home: str, leaves: bool = False) -> bool:
    """解決前の文字列が対象範囲に見えるか。解析できないときの最後の判定に使う。

    leaves は、text を含むコードのどこかに、親ディレクトリへ戻る書き方があるか。
    """
    pattern = "(?:" + "|".join(re.escape(p) for p in guarded_prefixes(home)) + r")(?:[\w./*?\[\]$@%+~-]|\{[^{}\s]*\}|[{}])*"
    # cd で例外の場所へ入ってから、相対パスで外へ出られる
    leaves = leaves or bool(PARENT_REFERENCE.search(text))
    return any(leaves or not is_exempt_reference(text, *m.span(), home) for m in re.finditer(pattern, text, re.ASCII))


def check_path(path: str, home: str, cwd: str):
    """ブロックの理由を返す。許可なら None。"""
    verdict = classify(path, home, cwd)
    if verdict == BLOCK:
        return f"{path} は secret を含みうる場所です（本人だけが読める権限のファイル、または対象範囲のディレクトリ）"
    if verdict == UNKNOWN:
        return f"{path} は対象範囲にあり、権限を確かめられませんでした"
    return None


# ---- Bash ----

def is_secret_name(name: str, assigned=frozenset()) -> bool:
    if not SECRET_NAME_SHAPE.match(name) and name not in assigned:
        return False
    parts = set(name.upper().split("_"))
    if SECRET_NAME_PARTS & parts:
        return True
    return bool(parts & {"URL", "URI"}) and bool(CONNECTION_NAME_PARTS & parts)


def expandable_text(command: str) -> str:
    """bash が変数を展開する部分だけを残す。単一引用符の中と、エスケープした文字を除く。"""
    out, index, in_double = [], 0, False
    while index < len(command):
        char = command[index]
        if char == "\\":
            index += 2
            continue
        if char == "'" and not in_double:
            close = command.find("'", index + 1)
            if close < 0:
                out.append(command[index:])
                break
            index = close + 1
            continue
        if char == '"':
            in_double = not in_double
        out.append(char)
        index += 1
    return "".join(out)


def secret_variable(text: str, assigned=frozenset()):
    """名前が secret らしい変数の参照があれば、その名前を返す。assigned は同じコマンドで代入した名前。"""
    return next((m.group(1) for m in VARIABLE_REFERENCE.finditer(text) if is_secret_name(m.group(1), assigned)), None)


def hide_existence_checks(text: str) -> str:
    """変数が空かどうかだけを見る書き方を除く。シェルが実行を記録する設定なら、値が出るので除かない。"""
    return text if SHELL_TRACE.search(text) else EXISTENCE_CHECK.sub(" ", text)


def literal_variables(command: str) -> set:
    """値がすべて、このコマンドの中に文字のまま書いてある変数の名前。中身は初めから見えているので secret ではない。"""
    if re.search(r"\b(?:read|mapfile|readarray|for|printf|declare|local|typeset)\b", command):
        return set()
    literal = re.compile(r"(?:^|;|\n|&&)\s*([A-Za-z_]\w*)=(?:'[^']*'|\"[^\"$`\\]*\"|[\w./:-]+)[ \t]*(?=;|\n|&&|$)")
    found = [m.group(1) for m in literal.finditer(command)]
    assigned = ASSIGNED_NAME.findall(command)
    return {name for name in found if found.count(name) == assigned.count(name) and name not in os.environ}


def feeds_python(command: str, opener, line_end: int) -> bool:
    """heredoc の受け取り手が Python か。"""
    head = re.split(r"[;&|\n]", command[:opener.start()])[-1]
    return "|" not in command[opener.end():line_end] and bool(PYTHON_HEAD.match(head))


def python_only_mentions(body: str, home: str) -> bool:
    """Python のコードが、対象範囲のパスをコメントか文章の中で触れるだけか。解析できなければ False。"""
    try:
        nodes = list(ast.walk(ast.parse(body)))
    except (SyntaxError, ValueError, RecursionError):
        return False
    leaves = bool(PARENT_REFERENCE.search(body))
    for node in nodes:
        names = [getattr(node, field, None) for field in ("id", "attr", "name", "module")]
        if any(PYTHON_RUNNERS.match(part) for n in names if isinstance(n, str) for part in n.split(".")):
            return False
        value = getattr(node, "value", None) if isinstance(node, ast.Constant) else None
        if isinstance(value, bytes):
            value = value.decode("utf-8", "replace")
        if not isinstance(value, str) or not looks_guarded(value, home, leaves):
            continue
        # パスで始まる文字列と、空白も全角文字も無い文字列は、パスとして開きうる
        if value.strip().startswith(guarded_prefixes(home)) or not re.search(r"[\s`]|[^\x00-\x7f]", value):
            return False
    return True


def strip_heredoc_bodies(command: str):
    """heredoc の本文と終端行を取り除く。開始行の残り（&& の後のコマンドなど）は残す。

    戻り値は (本文を除いたコマンド, (本文, 区切り語を引用したか, Python が受け取るか) の一覧)。終端が見つからない heredoc は、そのまま残す。
    """
    bodies, result, position = [], [], 0
    for opener in HEREDOC_OPENER.finditer(command):
        if opener.start() < position:
            continue
        line_end = command.find("\n", opener.end())
        if line_end < 0:
            continue
        # bash と同じく、終端は区切り語だけの行。<<- のときだけ先頭のタブを許す
        leading = r"\t*" if opener.group(1) else ""
        terminator = re.compile(r"^" + leading + re.escape(opener.group(4)) + r"$", re.MULTILINE)
        end = terminator.search(command, line_end + 1)
        if not end:
            continue
        result.append(command[position:opener.start()])
        result.append(command[opener.end():line_end])
        quoted = bool(opener.group(2) or opener.group(3))
        bodies.append((command[line_end + 1:end.start()], quoted, feeds_python(command, opener, line_end)))
        position = end.end()
    result.append(command[position:])
    return "".join(result), bodies


def _construct_end(command: str, index: int):
    """index から始まる引用・置換の終わりの次の位置を返す。閉じていなければ None。

    扱うもの: '...'、$'...'（ANSI-C。\\' はエスケープ）、"..."、`...`、$(...)・<(...)（入れ子と、中の引用符を追う）。
    """
    if command.startswith("$'", index):
        position = index + 2
        while position < len(command):
            if command[position] == "\\":
                position += 2
            elif command[position] == "'":
                return position + 1
            else:
                position += 1
        return None
    char = command[index]
    if char == "'":
        close = command.find("'", index + 1)
        return None if close < 0 else close + 1
    if char in ('"', "`"):
        position = index + 1
        while position < len(command):
            current = command[position]
            if current == "\\":
                position += 2
            elif current == char:
                return position + 1
            elif char == '"' and (current == "`" or command.startswith("$(", position)):
                position = _construct_end(command, position)
                if position is None:
                    return None
            else:
                position += 1
        return None
    # $( か <(
    depth, position = 1, index + 2
    while position < len(command):
        current = command[position]
        if current == "\\":
            position += 2
        elif current in ("'", '"', "`") or command.startswith(("$'", "$("), position):
            position = _construct_end(command, position)
            if position is None:
                return None
        elif current == "(":
            depth += 1
            position += 1
        elif current == ")":
            depth -= 1
            position += 1
            if depth == 0:
                return position
        else:
            position += 1
    return None


def _starts_substitution(command: str, index: int, heredoc: bool) -> bool:
    if command[index] == "`":
        return True
    if command.startswith("$((", index):
        return False
    return command.startswith("$(", index) or (not heredoc and command.startswith("<(", index))


def extract_substitutions(command: str, known: list, heredoc: bool = False):
    """引用符とエスケープを追いながら、外側の $(...)・`...`・<(...) を __SUBSTn__ へ置き換える。

    単一引用符・ANSI-C クォートの中と、エスケープした文字は置換として扱わない。
    語の頭にある # から行末まではコメントとして除く（bash と同じく、エスケープした空白の後は語の途中とみなす）。
    heredoc=True のときは heredoc の本文として読み、引用符を特別に扱わない。
    入れ子は、本文を判定するときに同じ処理で取り出す。番号は known（外側で取り出し済みの本文）に続けて振る。
    戻り値は (置換後のコマンド, known に足した本文の一覧, 閉じていない引用・置換が残ったか)。
    """
    bodies, out = list(known), []
    index, in_double, at_word_start = 0, False, True
    while index < len(command):
        char = command[index]
        if char == "\\":
            out.append(command[index:index + 2])
            index += 2
            at_word_start = False
            continue
        if not heredoc and not in_double and at_word_start and char == "#":
            newline = command.find("\n", index)
            end_of_comment = len(command) if newline < 0 else newline
            if not any(marker in command[index:end_of_comment] for marker in COMMENT_DOUBT_MARKERS):
                index = end_of_comment
                continue
        if _starts_substitution(command, index, heredoc):
            end = _construct_end(command, index)
            if end is None:
                out.append(command[index:])
                return "".join(out), bodies, True
            opener = 1 if char == "`" else 2
            closer = 1
            bodies.append(command[index + opener:end - closer])
            out.append(f"__SUBST{len(bodies) - 1}__")
            index = end
            at_word_start = False
            continue
        if not heredoc and not in_double and (char == "'" or command.startswith("$'", index)):
            end = _construct_end(command, index)
            if end is None:
                out.append(command[index:])
                return "".join(out), bodies, True
            if char == "$":
                # shlex は ANSI-C クォートを読めないので、中身が同じ二重引用符の文字列に書き換える
                decoded = re.sub(r"\\(.)", lambda m: m.group(1), command[index + 2:end - 1])
                escaped = re.sub(r'(["\\$`\\\\])', r"\\\1", decoded)
                out.append(f'"{escaped}"')
            else:
                out.append(command[index:end])
            index = end
            at_word_start = False
            continue
        if not heredoc and char == '"':
            in_double = not in_double
        out.append(char)
        index += 1
        at_word_start = not in_double and char in WORD_BOUNDARY_CHARS
    return "".join(out), bodies, in_double


def is_separator(token: str) -> bool:
    return bool(token) and set(token) <= SEPARATOR_CHARS


def is_pipe(separator: str) -> bool:
    return separator.strip("\n()") in ("|", "|&")


def split_simple_commands(command: str) -> list:
    """(直前の区切り, トークン) の並びに分ける。改行も区切りとして扱い、# はコメントとして扱わない。

    区切りが続くときは最後の1つを使う。括弧は、サブシェルの出入りを追えるように、前の区切りの分も残す。
    """
    lexer = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    commands, current, separator = [], [], ""
    for token in lexer:
        if is_separator(token):
            if current:
                commands.append((separator, current))
                separator = ""
            current, separator = [], "".join(c for c in separator if c in "()") + token
        else:
            current.append(token)
    if current:
        commands.append((separator, current))
    return commands


def strip_prefixes(tokens: list) -> list:
    """先頭の VAR=value と、env・sudo・timeout などの包み込むコマンドを外す。"""
    index = 0
    while index < len(tokens):
        word = os.path.basename(tokens[index])
        if ASSIGNMENT.match(tokens[index]):
            index += 1
        elif word in WRAPPERS:
            index += 1
            while index < len(tokens) and (tokens[index].startswith("-") or
                                           (word == "timeout" and DURATION.match(tokens[index]))):
                index += 1
        else:
            break
    return tokens[index:]


def split_redirects(tokens: list):
    """(引数, 入力リダイレクトの読み取り元) に分ける。出力リダイレクトの書き込み先と、2> の 2 は捨てる。"""
    args, sources = [], []
    iterator = iter(tokens)
    for token in iterator:
        if (token == "<" or token in OUTPUT_REDIRECTS) and args and args[-1].isdigit():
            args.pop()
        if token == "<":
            sources.append(next(iterator, ""))
        elif token in OUTPUT_REDIRECTS:
            next(iterator, None)
        else:
            args.append(token)
    return args, sources


def saves_to_file(tokens: list) -> bool:
    """標準出力をファイルへ書き出すか。/dev 配下、ほかの出力への複製（>&2）、標準エラーだけの書き出し（2>）は除く。"""
    return any(token in OUTPUT_REDIRECTS and before != "2" and not target.startswith("/dev/") and not target.isdigit()
               for before, token, target in zip([""] + tokens, tokens, tokens[1:] + [""]))


def path_candidates(arg: str) -> list:
    """引数から、パスとして読まれうる部分を取り出す（--opt=x、KEY=x、@x、-fx の x）。"""
    candidates = [] if arg.startswith("-") else [arg]
    if "=" in arg:
        candidates.append(arg.split("=", 1)[1])
    if arg.startswith("-") and not arg.startswith("--") and len(arg) > 2 and "=" not in arg:
        candidates.append(arg[2:])
    return [c[1:] if c.startswith("@") else c for c in candidates if c]


def without_search_patterns(args: list) -> list:
    """grep・rg の引数から、検索語を除く。残りは読む対象になりうる。"""
    # 検索語を -e や -f で渡すと、オプションでない引数はすべて読む対象になる
    explicit = any(re.match(r"^-[A-Za-z]*[ef]", a) or a.startswith(("--reg", "--fil")) for a in args)
    kept, pattern_next, glob_next, pattern_seen = [], False, False, explicit
    for index, arg in enumerate(args):
        if pattern_next:
            pattern_next = False
        elif glob_next:
            glob_next = False
            kept.append(arg)
        elif arg == "--":
            # ここから先はオプションではない。検索語がまだなら、次の1語が検索語になる
            return kept + args[index + (1 if pattern_seen else 2):]
        elif GLOB_OPTION.fullmatch(arg):
            glob_next = True
            kept.append(arg)
        elif arg == "--regexp" or PATTERN_NEXT_OPTION.fullmatch(arg):
            pattern_next = True
        elif arg in ("--exclude", "--exclude-dir"):
            # 検索から外す指定なので、次の語も読む対象にならない
            pattern_next = True
        elif arg.startswith(("--exclude=", "--exclude-dir=")):
            continue
        elif not pattern_seen and not arg.startswith("-"):
            pattern_seen = True
        else:
            kept.append(arg)
    return kept


def filters_names_only(tokens: list) -> bool:
    """パイプで受け取った名前の一覧を、文字列として整形するだけの awk・sed か。"""
    name = os.path.basename(tokens[0]) if tokens else ""
    # 値を別の語で渡す -F , や -v x=1 は形を見分けにくいので、オプションは1語で済むものだけを通す
    options = [a for a in tokens[1:] if a.startswith("-")]
    scripts = [a for a in tokens[1:] if not a.startswith("-")]
    if len(scripts) != 1:
        return False
    if name in ("awk", "gawk"):
        return all(re.match(r"^-F.", o) for o in options) and not AWK_READS.search(scripts[0])
    return name == "sed" and all(o in ("-E", "-r", "-n") for o in options) and bool(SED_SUBSTITUTION.fullmatch(scripts[0]))


def judge_arg(arg: str, home: str, cwd, cwd_guarded: bool, interpreter: bool = False, variables=None) -> str:
    """1つの引数を判定する。cwd が None なのは、解決できない cd の後。"""
    arg = expand_variables(arg, home, variables)
    # ~user の形は展開先を確かめられないので止める
    if re.match(r"~[^/\s]", arg):
        return BLOCK
    base = cwd or "/"
    if CODE_LIKE.search(arg):
        # 空白を含むパスは、実在すればパスとして判定する。実在しなければコードや文として扱う
        if os.path.lexists(expand(arg, home, base)):
            return BLOCK if classify(arg, home, base) != ALLOW else ALLOW
        # コードとして実行されるときだけ、中に書かれたパスを読みうる。それ以外は文（コミットメッセージなど）
        return BLOCK if interpreter and looks_guarded(arg, home) else ALLOW
    if "$" in arg or "`" in arg:
        return BLOCK if looks_guarded(arg, home) else ALLOW
    if cwd is None and not (arg.startswith("/") or arg.startswith("~")):
        return BLOCK if cwd_guarded else ALLOW
    if GLOB_CHARS.search(arg):
        matches = glob.glob(expand(arg, home, base))
        if not matches:
            return BLOCK if looks_guarded(arg, home) or guarded_area(expand(arg, home, base), home) else ALLOW
        return BLOCK if any(classify(m, home, base) != ALLOW for m in matches) else ALLOW
    verdict = classify(arg, home, base)
    return BLOCK if verdict == UNKNOWN else verdict


def reads_listed_names(name: str, args: list) -> bool:
    """file・wc に、ファイルの中身を名前の一覧として読ませるか（file -f、wc --files0-from）。中身が画面に出る。"""
    return name in ("file", "wc") and any(re.match(r"-[A-Za-z0]*f|--f", a) for a in args)


def find_hides_content(args: list) -> bool:
    """find の動作が、名前を出すか、中身を出さないコマンドを動かすだけか。"""
    return all(a not in FIND_OUTPUT_ACTIONS or (a in FIND_EXEC_ACTIONS and following in FIND_SAFE_EXECS
                                                and not reads_listed_names(following, args[index + 2:]))
               for index, (a, following) in enumerate(zip(args, args[1:] + [""])))


def is_metadata_command(name: str, args: list) -> bool:
    if name == "find":
        return find_hides_content(args)
    if name == "git":
        rest = args[2:] if args[:1] == ["-C"] else args
        return rest[:1] == ["check-ignore"]
    if name == "cmp":
        # -- の後ろの -s はファイル名
        options = args[:args.index("--")] if "--" in args else args
        return any(a in ("-s", "--silent", "--quiet") for a in options)
    return name in METADATA_COMMANDS and not reads_listed_names(name, args)


def searches_cwd_recursively(name: str, args: list) -> bool:
    """パスを省いて、作業ディレクトリを再帰的に走査するか。"""
    positional = [a for a in args if not a.startswith("-")]
    if name in ALWAYS_RECURSIVE:
        return len(positional) <= 1
    if name == "git" and positional[:1] == ["grep"]:
        return len(positional) <= 2
    recursive = any(a in ("--recursive", "--dereference-recursive") or
                    (a.startswith("-") and not a.startswith("--") and ("r" in a or "R" in a)) for a in args)
    return name == "grep" and recursive and len(positional) <= 1


def split_options(args: list, syntax: SearchSyntax):
    """([(オプション, 値), ...], オプションでない引数) に分ける。-rn のようにまとめた形は、1文字ずつに分ける。"""
    options, positional = [], []
    rest = iter(args)
    for arg in rest:
        if arg == "--":
            positional.extend(rest)
        elif arg.startswith("--"):
            option, has_value, value = arg.partition("=")
            options.append((option, value if has_value or option not in syntax.value_names else next(rest, "")))
        elif arg.startswith("-") and len(arg) > 1:
            for index, letter in enumerate(arg[1:], start=2):
                if letter in syntax.value_letters:
                    options.append(("-" + letter, arg[index:] or next(rest, "")))
                    break
                options.append(("-" + letter, ""))
        else:
            positional.append(arg)
    return options, positional


def content_search(name: str, args: list):
    """隠しファイルまで再帰的に探して中身を出す検索なら、(探す場所, オプション) を返す。ほかは None。"""
    if name == "git" and args[:1] == ["grep"]:
        args = args[1:]
    elif name not in SEARCH_COMMANDS:
        return None
    syntax = RG_SYNTAX if name == "rg" else GREP_SYNTAX
    options, positional = split_options(args, syntax)
    flags = [option for option, _ in options]
    if name == "rg":
        # 素の rg は隠しファイルを見ない。-u は2つ重ねると見る
        reaches = {"--hidden", "-."} & set(flags) or flags.count("-u") + flags.count("--unrestricted") >= 2
    elif name == "git":
        reaches = "--no-index" in flags
    else:
        reaches = ({"-r", "-R", "--recursive", "--dereference-recursive"} & set(flags)
                   or {("-d", "recurse"), ("--directories", "recurse")} & set(options))
    if not reaches or syntax.names_only & set(flags):
        return None
    if not {"-e", "-f", "--regexp", "--file"} & set(flags):
        positional = positional[1:]
    return positional or ["."], tuple(options)


def expand_braces(pattern: str) -> list:
    """*.{py,rb} を *.py と *.rb に開く。"""
    group = re.search(r"\{([^{}]*,[^{}]*)\}", pattern)
    if not group:
        return [pattern]
    return [expanded for choice in group.group(1).split(",")
            for expanded in expand_braces(pattern[:group.start()] + choice + pattern[group.end():])]


def is_searched(relative: str, options: tuple) -> bool:
    """検索の絞り込み（--include・--exclude・-g・-t など）を通って、このファイルが探されるか。読み切れない絞り込みでは外さない。"""
    *directories, name = relative.split(os.sep)
    targets_by_option = {"--include": [name], "--exclude": [name], "--exclude-dir": directories,
                         **dict.fromkeys(("-g", "--glob", "--iglob"), [*directories, name])}
    included, excluded = [], False
    for option, value in options:
        if option in ("-t", "--type"):
            # rg の型の一覧に、deny の一覧に当たるファイル名は無い
            included.append(False)
        if option not in targets_by_option:
            continue
        excludes = option.startswith("--exclude") or value.startswith("!")
        if UNINTERPRETED_FILTER.search(value):
            matched = not excludes
        else:
            matched = any(re.match(glob_to_regex(pattern), target)
                          for pattern in expand_braces(value.lstrip("!")) for target in targets_by_option[option])
        if excludes:
            excluded = excluded or matched
        else:
            included.append(matched)
    return not excluded and (not included or any(included))


@functools.lru_cache(maxsize=None)
def find_denied_file(root: str, home: str, options: tuple):
    """root の下で探されるファイルのうち、deny の一覧に当たる最初の1つ。無ければ None。期限を過ぎたら TimeoutError を出す。"""
    for directory, subdirectories, files in os.walk(root):
        if time.monotonic() > SCAN_DEADLINE:
            raise TimeoutError
        subdirectories[:] = [d for d in subdirectories if d not in UNSCANNED_DIRS]
        for file in files:
            found = os.path.join(directory, file)
            if is_denied_anywhere(file, home) and is_searched(os.path.relpath(found, root), options):
                return found
    return None


def dumps_environment(tokens: list) -> bool:
    """環境変数を値ごと一覧で出すか（引数なしの env・printenv・set、export -p など）。"""
    if not tokens:
        return False
    name = os.path.basename(tokens[0])
    args, _ = split_redirects(tokens[1:])
    names = [t for t in args if not t.startswith("-")]
    if name == "env":
        return not [t for t in names if not ASSIGNMENT.match(t)]
    if name == "printenv":
        return not names or any(is_secret_name(t) for t in names)
    if name == "set":
        return not args
    if name in SHELL_DUMPERS:
        return not names or any(is_secret_name(n.split("=", 1)[0]) for n in names if "=" not in n)
    return False


def shows_alias_values(tokens: list) -> bool:
    """エイリアスの値を出すか。alias は、名前=値 の引数だけなら定義で、名前だけの引数があればその値を、引数が無ければ全部の値を出す。"""
    if not tokens or tokens[0] != "alias":
        return False
    args, _ = split_redirects(tokens[1:])
    names = [arg for arg in args if not arg.startswith("-")]
    return not names or any("=" not in name for name in names)


def awk_reads_environment_values(name: str, args: list) -> bool:
    """awk が環境変数の値を取り出しうるか。添字が文字列で、secret らしくない名前だと分かる参照だけを除く。"""
    if name not in AWK_COMMANDS:
        return False
    return any(match.group(1) is None or is_secret_name(match.group(1))
               for arg in args for match in AWK_ENVIRONMENT_VALUE.finditer(arg))


def prints_gh_token(name: str, args: list) -> bool:
    """gh が保存しているトークンを出力するか（gh auth token と、gh auth status の -t・--show-token）。"""
    if name != "gh" or args[:1] != ["auth"] or "--help" in args:
        return False
    if args[1:2] == ["token"]:
        return True
    return args[1:2] == ["status"] and any(GH_SHOW_TOKEN_OPTION.match(a) for a in args[2:])


def is_new_temp_dir(value: str, substitutions: list, home: str, variables=None) -> bool:
    """HOME の差し替え先が、$(mktemp ...) か、/tmp・$TMPDIR の配下（そのものは除く）か。同じホームのままでもよい。"""
    value = expand_variables(value, home, variables)
    if value == home:
        return True
    mark = re.fullmatch(SUBSTITUTION_MARK.pattern + r"((?:/[\w-][\w.-]*)*)", value)
    if mark:
        return bool(MKTEMP_BODY.match(substitutions[int(mark.group(1))]))
    if "__SUBST" in value:
        return False
    path = os.path.normpath(value)
    tmpdir = os.environ.get("TMPDIR", "").rstrip(os.sep)
    roots = TEMP_ROOTS + ((tmpdir, real_path(tmpdir)) if tmpdir else ())
    return any(path.startswith(root + os.sep) for root in roots)


def writes_home(tokens: list, substitutions=(), home: str = "", variables=None) -> bool:
    """HOME へ書き込む形か（HOME=、HOME+=、unset HOME、declare HOME=、printf -v HOME、read HOME など）。

    HOME=<作ったばかりの一時ディレクトリ> は通す。判定は元のホームで続けるので、~ は厳しめに判定される。
    """
    stripped = strip_prefixes(tokens)
    if stripped and os.path.basename(stripped[0]) in SEARCH_COMMANDS:
        # 検索語としての HOME= は書き込みではない。前に置いた代入だけを見る
        tokens = tokens[:len(tokens) - len(stripped)]
    for token in tokens:
        if token.startswith("HOME+="):
            return True
        if token.startswith("HOME=") and not is_new_temp_dir(token[len("HOME="):], list(substitutions), home, variables):
            return True
    if stripped and os.path.basename(stripped[0]) in HOME_WRITERS and "HOME" in stripped[1:]:
        return True
    return any(t == "-v" and following == "HOME" for t, following in zip(tokens, tokens[1:]))


def is_tightening_chmod(args: list) -> bool:
    """chmod が権限を絞るだけか。モードを解釈できなければ、絞るだけとはみなさない。"""
    mode = next((a for a in args if not a.startswith("-") or re.match(r"^-[rwxXst]+$", a)), "")
    if TIGHTENING_NUMERIC_MODE.match(mode):
        return True
    clauses = mode.split(",") if mode else []
    return bool(clauses) and all(TIGHTENING_SYMBOLIC_CLAUSE.match(c) for c in clauses)


class BashChecker:
    """1つの Bash コマンドを、単純コマンドごとに判定する。同じコマンドの中の cd を追う。"""

    def __init__(self, home: str, cwd: str, substitutions=None, variables=None):
        self.home = home
        self.cwd = cwd
        self.cwd_guarded = False
        self.listed_guarded = False
        # いる複合コマンドの深さと、いちばん外側に入ってから一覧を出したか。終わりの後ろのパイプと書き出しの判定に使う
        self.depth = 0
        self.group_listed = False
        # 直前の find が対象範囲を走査したか。\\; で区切られた続きの動作（-exec・-print など）の判定に使う
        self.find_guarded = False
        self.loop_combinations = 1
        # 開いているサブシェルの外側の作業ディレクトリ。分岐ごとの写しで共有しないよう、書き換えない組で持つ
        self.outer_cwds = ()
        self.substitutions = list(substitutions or [])
        self.variables = dict(variables or {})
        # 同じコマンドで代入した名前。置換の中を判定する内側の BashChecker とも共有する
        self.assigned = set()

    def check(self, command: str):
        self.assigned.update(ASSIGNED_NAME.findall(command))
        self.assigned -= literal_variables(command)
        own_names = set(ASSIGNED_NAME.findall(command))
        command, heredocs = strip_heredoc_bodies(command)
        # 区切り語を引用しない heredoc の本文は展開されるので、変数の参照と置換を判定する
        for body, quoted, _ in heredocs:
            if quoted:
                continue
            variable = secret_variable(body, self.assigned)
            if variable:
                return f"heredoc の中で、環境変数 {variable} の値を展開します"
            # heredoc の本文では引用符は特別な意味を持たない。heredoc として読んで置換を取り出す
            _, inner_bodies, unclosed = extract_substitutions(body, [], heredoc=True)
            if unclosed and (looks_guarded(body, self.home) or HOME_REFERENCES.search(body)):
                return "heredoc の中に、解析できない置換とホームを指す書き方があります"
            for inner_body in inner_bodies:
                inner = BashChecker(self.home, self.cwd, [], self.variables)
                inner.assigned = self.assigned
                if inner.check(inner_body) or inner.listed_guarded:
                    return "heredoc の中のコマンド置換で、secret を含みうる場所を指しています"
        words = {os.path.basename(w.strip("'\"")) for w in re.split(r"[\s;&|()]+", command) if w}
        if any(INTERPRETER.match(w) for w in words):
            # インタプリタは heredoc の本文をコードとして実行するので、本文に書かれたパスを読みうる
            if any(self.heredoc_reads_guarded(*heredoc) for heredoc in heredocs):
                return "インタプリタに渡す heredoc の中で、secret を含みうる場所を指しています"
            # 区切り語を解析できなかった heredoc は、ホームを指す書き方があれば止める
            if re.search(r"<<(?!<)", command) and (looks_guarded(command, self.home) or HOME_REFERENCES.search(command)):
                return "解析できない heredoc と、ホームを指す書き方が一緒に使われています"
        runs_code = any(INTERPRETER.match(w) or w in DEFERRED_EXPANDERS for w in words)
        command, self.substitutions, unclosed = extract_substitutions(command, self.substitutions)
        if unclosed and (
                looks_guarded(expand_variables(command, self.home), self.home) or HOME_REFERENCES.search(command)):
            return "解析できないコマンド置換と、ホームを指す書き方が一緒に使われています"
        # インタプリタや envsubst・ssh などは単一引用符の中も後で展開しうるので、そのときは引用符の中も見る
        expanded = command if runs_code else expandable_text(command)
        variable = secret_variable(hide_existence_checks(expanded), self.assigned)
        if variable:
            return f"環境変数 {variable} の値を出力しうるコマンドです"
        # 同じコマンドで代入した aliases は、シェルの表ではなく、ただの変数である
        if any(table not in own_names for table in ALIAS_TABLE_REFERENCE.findall(expanded)):
            return ALIAS_VALUES_REASON
        return self.check_commands(split_simple_commands(command))

    def heredoc_reads_guarded(self, body: str, quoted: bool, to_python: bool) -> bool:
        """heredoc の本文が、対象範囲のファイルを読みうるか。"""
        if not looks_guarded(expand_variables(body, self.home), self.home):
            return False
        # 区切り語を引用しないと、本文がシェルに展開されてから Python へ渡る。展開が無いときだけ、書いたとおりに解析できる
        as_written = quoted or not re.search(r"[$`]", body)
        return not (to_python and as_written and python_only_mentions(body, self.home))

    def check_commands(self, commands: list):
        for index, (separator, tokens) in enumerate(commands):
            rest = commands[index + 1:]
            self.cross_subshells(separator)
            self.enter_groups(tokens)
            stripped = tokens
            while stripped and stripped[0] in SHELL_KEYWORDS:
                stripped = stripped[1:]
            if len(stripped) > 2 and stripped[0] == "for" and stripped[2] == "in":
                return self.check_loop(separator, stripped, rest)
            reason = self.check_simple(separator, tokens)
            if reason:
                return reason
            self.group_listed = self.group_listed or self.listed_guarded
            if tokens[0] in GROUP_ENDS:
                self.depth = max(0, self.depth - 1)
        return None

    def cross_subshells(self, separator: str):
        """( で作業ディレクトリを覚え、) で戻す。サブシェルの中の cd は、外のコマンドに効かない。"""
        for char in separator:
            if char == "(":
                self.outer_cwds += ((self.cwd, self.cwd_guarded),)
            elif char == ")" and self.outer_cwds:
                *outer, (self.cwd, self.cwd_guarded) = self.outer_cwds
                self.outer_cwds = tuple(outer)

    def enter_groups(self, tokens: list):
        for token in tokens:
            if token in GROUP_STARTS:
                if self.depth == 0:
                    self.group_listed = False
                self.depth += 1
            if token not in SHELL_KEYWORDS:
                return

    def check_loop(self, separator: str, tokens: list, rest: list):
        """語の並びに対象範囲があれば止める。無ければ、値を1つずつ変数に入れて、後ろのコマンドを判定する。

        値を入れるのは、for n in .zshrc.local; do cat ~/$n; done のように、本体でパスになる形を止めるため。
        """
        if is_pipe(separator) and self.listed_guarded:
            return "secret を含みうる場所の一覧を、パイプの後段で開きうるコマンドへ渡しています"
        reason = self.check_substitutions(tokens)
        if reason:
            return reason
        name, words = tokens[1], [expand_variables(w, self.home, self.variables) for w in tokens[3:]]
        for word in words:
            # 本体で変数がどう動くかは追いきれないので、名前を出すだけの本体でも止める
            if any(judge_arg(c, self.home, self.cwd, self.cwd_guarded) == BLOCK for c in [word] + path_candidates(word)):
                return f"for が {word} を読もうとしています（secret を含みうる場所）"
        combinations = self.loop_combinations * len(words)
        if combinations > MAX_LOOP_COMBINATIONS:
            words = []
        for word in words or [None]:
            branch = copy.copy(self)
            branch.loop_combinations = combinations if words else self.loop_combinations
            branch.variables = {k: v for k, v in self.variables.items() if k != name}
            # コマンド置換や未解決の変数を含む値は代入できないので、変数のまま残す
            if word is not None and "__SUBST" not in word and "$" not in word:
                branch.variables[name] = word
            reason = branch.check_commands(rest)
            if reason:
                return reason
            self.listed_guarded = self.listed_guarded or branch.listed_guarded
        return None

    def check_substitutions(self, tokens: list):
        """引数に埋め込まれたコマンド置換の中身を、今の作業ディレクトリで判定する。"""
        stripped = strip_prefixes(tokens)
        # ファイルへ書き出すと、後のコマンドがその一覧を開けるので、出すだけとはみなさない
        prints = (bool(stripped) and os.path.basename(stripped[0]) in ("echo", "printf")
                  and not saves_to_file(tokens))
        for token in tokens:
            for mark in SUBSTITUTION_MARK.finditer(token):
                body = self.substitutions[int(mark.group(1))]
                inner = BashChecker(self.home, self.cwd, self.substitutions, self.variables)
                inner.cwd_guarded = self.cwd_guarded
                inner.assigned = self.assigned
                reason = inner.check(body)
                if inner.listed_guarded and not reason and prints:
                    # 名前の一覧を文字として出すだけ。パイプの後段へ渡るときは、一覧として判定する
                    self.listed_guarded = True
                elif reason or inner.listed_guarded:
                    return f"コマンド置換の中で、secret を含みうる場所を指しています（{reason or '一覧'}）"
        return None

    def check_simple(self, separator: str, tokens: list):
        if self.find_guarded and (tokens == ["!"] or " ".join(tokens).startswith(("-", "! -"))):
            # find の \\; の後ろに続く動作
            self.listed_guarded = True
            return None if find_hides_content(tokens) else "find が、secret を含みうる場所のファイルを読みうるコマンドを動かします"
        self.find_guarded = False
        if is_pipe(separator) and self.listed_guarded:
            consumer = strip_prefixes(tokens)
            name = os.path.basename(consumer[0]) if consumer else ""
            if name not in SAFE_CONSUMERS and not filters_names_only(consumer):
                return "secret を含みうる場所の一覧を、パイプの後段で開きうるコマンドへ渡しています"
        elif not is_pipe(separator):
            self.listed_guarded = tokens[0] in GROUP_ENDS and self.group_listed
            if self.listed_guarded and saves_to_file(tokens):
                return SAVED_LIST_REASON
        while tokens and tokens[0] in SHELL_KEYWORDS:
            tokens = tokens[1:]
        if dumps_environment(tokens) or dumps_environment(strip_prefixes(tokens)):
            # パイプの後段で名前だけに絞る形も止める。値が複数行だと、行ごとに切っても値の一部が出る
            return "環境変数を値ごと一覧で出すコマンドです。名前だけ見るなら awk 'BEGIN{for(k in ENVIRON) print k}' を使って"
        if shows_alias_values(strip_prefixes(tokens)):
            return ALIAS_VALUES_REASON
        reason = self.check_substitutions(tokens)
        if reason:
            return reason
        # HOME へ書き込むと、~ や $HOME の展開先が判定の基準とずれるので、どの形でも止める
        if writes_home(tokens, self.substitutions, self.home, self.variables):
            return "HOME へ書き込んでいます。判定の基準のホームとずれるので止めます"
        # 代入だけの単純コマンドは、以降のコマンドの変数として覚える。HOME は判定の基準なので上書きさせない。
        # VAR=x cmd のような前置きの代入は、bash が引数を先に展開するので、その引数の判定には使わない
        if all(ASSIGNMENT.match(token) for token in tokens):
            for token in tokens:
                name, value = token.split("=", 1)
                if name != "HOME":
                    value = expand_variables(value, self.home, {k: v for k, v in self.variables.items() if k != name})
                    self.variables[name] = expand(value, self.home, "") if value.startswith("~") else value
        tokens = strip_prefixes(tokens)
        if not tokens:
            return None
        name = os.path.basename(tokens[0])
        args, sources = split_redirects(tokens[1:])
        # 入力リダイレクトは、どのコマンドでも中身を読む経路になる
        for source in sources:
            if judge_arg(source, self.home, self.cwd, self.cwd_guarded, variables=self.variables) == BLOCK:
                return f"{source} を入力リダイレクトで読もうとしています"
        if awk_reads_environment_values(name, args):
            return "awk で環境変数の値を取り出しうるコマンドです"
        if prints_gh_token(name, args):
            return "gh が保存しているトークンを出力するコマンドです。認証の状態だけ見るなら gh auth status を使って"
        if name == "cd":
            self.change_directory(args)
            return None
        # まとめたショートオプション（-vf~/.x など）は、どこからがパスか分からないので文字列で判定する
        if any(a.startswith("-") and not a.startswith("--") and
               looks_guarded(expand_variables(a, self.home, self.variables), self.home) for a in args):
            return f"{name} のオプションが、secret を含みうる場所を指しています"
        if name in ("echo", "printf") and any(self.names_guarded_by_variable(a) for a in args):
            if self.depth and saves_to_file(tokens):
                return SAVED_LIST_REASON
            self.listed_guarded = True
        targets = without_search_patterns(args) if name in SEARCH_COMMANDS else args
        if name == "sed":
            targets = [a for a in targets if not SED_SUBSTITUTION.fullmatch(a)]
        candidates = [c for arg in targets for c in path_candidates(arg)]
        if name in DELIMITER_COMMANDS:
            candidates = [c for c in candidates if c.strip("/")]
        if name == "chmod" and is_tightening_chmod(args):
            return None
        if is_metadata_command(name, args):
            if name not in NON_LISTING_COMMANDS:
                self.listed_guarded = self.listed_guarded or self.touches_guarded(candidates)
                self.find_guarded = name == "find" and self.listed_guarded
            return None
        if searches_cwd_recursively(name, args) and self.cwd_is_guarded():
            return f"{name} が、パスを省いて作業ディレクトリ（secret を含みうる場所）を走査します"
        interpreter = bool(INTERPRETER.match(name))
        for candidate in candidates:
            if judge_arg(candidate, self.home, self.cwd, self.cwd_guarded, interpreter, variables=self.variables) == BLOCK:
                return f"{name} が {candidate} を読もうとしています（secret を含みうる場所）"
        return self.check_search_range(name, args)

    def check_search_range(self, name: str, args: list):
        """再帰検索の範囲に deny の一覧に当たるファイルがあれば、名指ししていなくても止める。権限は見ない。"""
        search = content_search(name, args)
        if search is None:
            return None
        targets, options = search
        # 範囲を調べられないときに止めるか。一覧のファイルが絞り込みで外れるなら、調べられなくても通す
        may_reach = any(is_searched(example, options) for example in denied_examples())
        for target in [expanded for target in targets for expanded in expand_braces(target)]:
            target = expand_variables(target, self.home, self.variables)
            if "$" in target or "__SUBST" in target or (self.cwd is None and not target.startswith(("/", "~"))):
                if may_reach:
                    return (f"{name} で探す場所がコマンドの文字列から分からず、.env などが入るかを確かめられません。"
                            "場所を文字のまま書くか、--include などで探すファイルの種類を絞って")
                continue
            path = expand(target, self.home, self.cwd or "/")
            for root in glob.glob(path) if GLOB_CHARS.search(target) else [path]:
                try:
                    found = find_denied_file(root, self.home, options)
                except TimeoutError:
                    if may_reach:
                        return (f"{name} で探す範囲が広く、{target} の中に .env などがあるかを調べきれませんでした。"
                                "範囲を狭めるか、--include などで探すファイルの種類を絞って")
                    continue
                if found:
                    return self.describe_denied_search(name, found)
        return None

    def describe_denied_search(self, name: str, found: str) -> str:
        file = os.path.basename(found)
        excluded = ".env*" if file.startswith(".env") else file
        option = f"-g '!{excluded}'" if name == "rg" else f"--exclude='{excluded}'"
        shown = os.path.relpath(found, self.cwd) if self.cwd and found.startswith(self.cwd + os.sep) else found
        hint = "git grep を --no-index なしで使って" if name == "git" else f"{option} を付けて検索して"
        return f"{name} で探す範囲に {shown}（secret を含みうるファイル）があり、中身が出力に混ざりえます。{hint}"

    def change_directory(self, args: list):
        target = expand_variables(next((a for a in args if not a.startswith("-")), "~"), self.home, self.variables)
        if "$" in target or "`" in target or GLOB_CHARS.search(target) or "__SUBST" in target:
            self.cwd, self.cwd_guarded = None, looks_guarded(target, self.home) or "HOME" in target
        elif self.cwd is not None or target.startswith(("/", "~")):
            self.cwd = real_path(expand(target, self.home, self.cwd or "/"))

    def names_guarded_by_variable(self, arg: str) -> bool:
        """同じコマンドの変数を展開すると、対象範囲のパスになる文字列か。"""
        return (not looks_guarded(expand_variables(arg, self.home), self.home)
                and looks_guarded(expand_variables(arg, self.home, self.variables), self.home))

    def cwd_is_guarded(self) -> bool:
        if self.cwd is None:
            return self.cwd_guarded
        return classify(self.cwd, self.home, "/") != ALLOW

    def touches_guarded(self, candidates: list) -> bool:
        """中身を出さないコマンドが、対象範囲を指したか。引数が無ければ作業ディレクトリが対象になる。"""
        if not candidates:
            return self.cwd_is_guarded() or (self.cwd is not None and guarded_area(self.cwd, self.home))
        base = self.cwd or "/"
        return any(judge_arg(c, self.home, self.cwd, self.cwd_guarded, variables=self.variables) == BLOCK or
                   guarded_area(expand(expand_variables(c, self.home, self.variables), self.home, base), self.home)
                   for c in candidates)


def check_bash(command: str, home: str, cwd: str):
    """ブロックの理由を返す。許可なら None。"""
    return BashChecker(home, cwd).check(command)


def decide(data: dict, home: str):
    tool = data.get("tool_name")
    tool_input = data["tool_input"]
    cwd = data.get("cwd") or os.getcwd()
    if tool == "Read":
        return check_path(tool_input["file_path"], home, cwd)
    if tool == "Grep":
        return check_path(tool_input.get("path") or cwd, home, cwd)
    if tool == "Bash":
        return check_bash(tool_input["command"], home, cwd)
    return None


def block(reason: str, data=None) -> int:
    print(f"ブロック: {reason}。中身を出さずに構造だけ見るなら ~/.claude/bin/show-config-structure <path> を使って。", file=sys.stderr)
    if isinstance(data, dict) and data.get("tool_name") == "Bash":
        try:
            from hook_support import NOT_RUN_NOTE
            print(NOT_RUN_NOTE, file=sys.stderr)
        except Exception:  # 注意書きを出せないことを理由に、読み取りを通さない
            pass
    return BLOCK_EXIT


def suspicious_after_error(raw: str, data, home: str) -> bool:
    """判定中に例外が出たとき、止めるべきか。対象範囲のパス・ホームの参照・対象範囲の作業ディレクトリを見る。"""
    # deny の一覧を読めずにここへ来ることもあるので、一覧を使わずに文字列だけで見る
    if any(prefix in raw for prefix in guarded_prefixes(home)) or HOME_REFERENCES.search(raw):
        return True
    cwd = data.get("cwd") if isinstance(data, dict) else None
    if not isinstance(cwd, str) or not cwd:
        return False
    real = real_path(cwd)
    return real == real_path(home) or guarded_area(real, home)


def describe_error(error: Exception) -> str:
    """例外の型、見つからなかったパス、このフックの中の発生箇所を返す。

    例外の文言（str(error)）は入力の断片を含みうるので出さない。パスは OSError が持つものだけを出す。
    """
    parts = [type(error).__name__]
    if isinstance(error, OSError) and error.filename is not None:
        parts.append(f"対象: {error.filename}")
    own_frames = [frame for frame in traceback.extract_tb(error.__traceback__) if frame.filename == __file__]
    if own_frames:
        parts.append(f"発生箇所: {own_frames[-1].name}:{own_frames[-1].lineno}")
    return "、".join(parts)


def main() -> int:
    raw = sys.stdin.read()
    home = resolve_home()
    data = None
    try:
        data = json.loads(raw)
        reason = decide(data, home)
    except Exception as error:
        if suspicious_after_error(raw, data, home):
            return block(f"入力を判定できませんでした（{describe_error(error)}）。対象範囲を指しうるので止めます", data)
        return 0
    return block(reason, data) if reason else 0


if __name__ == "__main__":
    sys.exit(main())
