"""A small client for a Blazor Server page, over its long-polling HTTP
transport (stdlib only). juris.ohchr.org has no search API: its search form
lives on the server, which sends the page as binary render batches and takes
the user's events back. This module keeps the page as a tree of nodes and
sends the events a browser would send. Findings and pitfalls: docs/un-doc.md
in the repo.

    page = Page("https://juris.ohchr.org/", "BasicSearch", user_agent, answers)
    page.wait(lambda: page.find("input", id="inputEnterText"), 20)
    page.fire(node, "change", {"value": "refoulement"})
"""
from __future__ import annotations

import http.cookiejar
import json
import queue
import re
import struct
import threading
import time
import urllib.parse
import urllib.request


MAX_REQUESTS = 300  # in one session: a search takes 40-120, with all filters


class BlazorError(Exception):
    """The page did not behave as expected; never the same as 'no results'."""


# --- MessagePack, the subset SignalR uses ---------------------------------


def pack(o) -> bytes:
    if o is None:
        return b"\xc0"
    if o is True or o is False:
        return b"\xc3" if o else b"\xc2"
    if isinstance(o, int):
        return bytes([o]) if 0 <= o < 128 else b"\xd3" + struct.pack(">q", o)
    if isinstance(o, str):
        d = o.encode("utf-8")
        return b"\xdb" + struct.pack(">I", len(d)) + d
    if isinstance(o, list):
        head = bytes([0x90 | len(o)]) if len(o) < 16 else b"\xdc" + struct.pack(">H", len(o))
        return head + b"".join(map(pack, o))
    if o == {}:
        return b"\x80"
    raise TypeError(type(o))


_LEN = {0xd9: 1, 0xda: 2, 0xdb: 4, 0xc4: 1, 0xc5: 2, 0xc6: 4, 0xdc: 2, 0xdd: 4, 0xde: 2, 0xdf: 4}
_INT = {0xcc: (1, False), 0xcd: (2, False), 0xce: (4, False), 0xcf: (8, False),
        0xd0: (1, True), 0xd1: (2, True), 0xd2: (4, True), 0xd3: (8, True)}


def unpack(b: bytes, i: int = 0):
    """(value, next index)"""
    c = b[i]
    i += 1
    if c < 0x80:
        return c, i
    if c >= 0xe0:
        return c - 256, i
    if c in (0xc0, 0xc2, 0xc3):
        return {0xc0: None, 0xc2: False, 0xc3: True}[c], i
    if c in _INT:
        size, signed = _INT[c]
        return int.from_bytes(b[i:i + size], "big", signed=signed), i + size
    if c in _LEN:
        n = int.from_bytes(b[i:i + _LEN[c]], "big")
        i += _LEN[c]
    elif c < 0xa0:
        n = c & 15
    elif c < 0xc0:
        n = c & 31
    else:
        raise BlazorError(f"unknown MessagePack type {c:#x}")
    if c < 0x90 or c in (0xde, 0xdf):
        d = {}
        for _ in range(n):
            k, i = unpack(b, i)
            d[k], i = unpack(b, i)
        return d, i
    if c < 0xa0 or c in (0xdc, 0xdd):
        a = []
        for _ in range(n):
            v, i = unpack(b, i)
            a.append(v)
        return a, i
    raw = b[i:i + n]
    return (raw if c in (0xc4, 0xc5, 0xc6) else raw.decode("utf-8")), i + n


def _varint(b: bytes, i: int):
    n = shift = 0
    while True:
        c = b[i]
        i += 1
        n |= (c & 127) << shift
        shift += 7
        if c < 128:
            return n, i


def to_frame(message: list) -> bytes:
    d = pack(message)
    n, head = len(d), b""
    while True:
        low, n = n & 127, n >> 7
        head += bytes([low | (128 if n else 0)])
        if not n:
            return head + d


def from_frames(b: bytes):
    i = 0
    while i < len(b):
        n, i = _varint(b, i)
        yield unpack(b, i)[0]
        i += n


# --- The page as a tree ----------------------------------------------------


class Node:
    __slots__ = ("kind", "name", "text", "attrs", "events", "children", "parent")

    def __init__(self, kind, name=None, text=None):
        self.kind, self.name, self.text = kind, name, text  # kind: element, text, markup, component, region
        self.attrs, self.events, self.children, self.parent = {}, {}, [], None

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    def content(self) -> str:
        """The visible text, spaces collapsed."""
        out = []
        for n in self.walk():
            if n.kind == "text":
                out.append(n.text or "")
            elif n.kind == "markup":
                out.append(re.sub(r"<[^>]*>", " ", re.sub(r"(?s)<svg.*?</svg>", " ", n.text or "")))
            elif n.kind == "element":
                out.append(" ")
        return re.sub(r"\s+", " ", "".join(out)).strip()


class Tree:
    """Applies render batches (RenderBatchWriter's format) to nodes."""

    def __init__(self):
        self.components: dict[int, Node] = {}

    def component(self, cid: int) -> Node:
        if cid not in self.components:
            self.components[cid] = Node("component", str(cid))
        return self.components[cid]

    def apply(self, b: bytes) -> None:
        diffs, refs, gone, _, strings = struct.unpack("<5i", b[-20:])
        num = lambda p: struct.unpack_from("<i", b, p)[0]  # noqa: E731

        def string(k):
            if k < 0:
                return None
            n, p = _varint(b, num(strings + 4 * k))
            return b[p:p + n].decode("utf-8")

        def attribute(node, k):
            p = refs + 4 + 20 * k
            name, value, handler = string(num(p + 4)), string(num(p + 8)), struct.unpack_from("<Q", b, p + 12)[0]
            if handler:
                node.events[name.removeprefix("on")] = handler
            else:
                node.attrs[name] = value

        def insert(parent, at, k):
            """Insert reference frame k; returns (children added, frames used)."""
            p = refs + 4 + 20 * k
            kind = num(p)
            if kind == 1:  # element
                node, end, i = Node("element", string(num(p + 8))), k + num(p + 4), k + 1
                while i < end and num(refs + 4 + 20 * i) == 3:
                    attribute(node, i)
                    i += 1
                while i < end:
                    n, used = insert(node, len(node.children), i)
                    i += used
            elif kind == 2:
                node, end = Node("text", text=string(num(p + 4))), k + 1
            elif kind == 8:
                node, end = Node("markup", text=string(num(p + 4))), k + 1
            elif kind == 4:  # component: its parameters are not sent
                node, end = self.component(num(p + 8)), k + num(p + 4)
            elif kind == 5:  # region: its children belong to the parent
                i, end, added = k + 1, k + num(p + 4), 0
                while i < end:
                    n, used = insert(parent, at + added, i)
                    added += n
                    i += used
                return added, end - k
            else:  # reference captures and other frames that draw nothing
                return 0, 1
            node.parent = parent
            parent.children.insert(at, node)
            return 1, end - k

        for d in range(num(diffs)):
            p = num(diffs + 4 + 4 * d)
            here, moves = self.component(num(p)), []
            for e in range(num(p + 4)):
                q = p + 8 + 16 * e
                kind, at, arg = num(q), num(q + 4), num(q + 8)
                if kind == 1:
                    insert(here, at, arg)
                elif kind == 2:
                    here.children.pop(at).parent = None
                elif kind == 3:
                    attribute(here.children[at], arg)
                elif kind == 4:
                    name = string(arg)
                    here.children[at].attrs.pop(name, None)
                    here.children[at].events.pop(name.removeprefix("on"), None)
                elif kind in (5, 8):
                    here.children[at].text = string(num(refs + 4 + 20 * arg + 4))
                elif kind == 6:
                    here = here.children[at]
                elif kind == 7:
                    here = here.parent
                elif kind == 9:
                    moves.append((at, arg))
                elif kind == 10:
                    old = list(here.children)
                    for a, z in moves:
                        here.children[z] = old[a]
                    moves = []
                else:
                    raise BlazorError(f"unknown edit type {kind}")
        for g in range(num(gone)):
            self.components.pop(num(gone + 4 + 4 * g), None)


# --- The connection --------------------------------------------------------


class Page:
    """`answers(identifier, args)` gives the value of a JavaScript call."""

    def __init__(self, base: str, path: str, user_agent: str, answers=lambda name, args: None, timeout: int = 60):
        self.base, self.answers, self.timeout = base, answers, timeout
        self.tree, self.roots, self.location = Tree(), [], base + path
        self.interop, self.calls, self.requests, self._stop = 1, 0, 0, False
        self.pending: set[str] = set()  # calls the server has not confirmed yet
        self.delay = 0.0  # the slowest recent round trip, in seconds
        self.objects: dict[str, tuple[str, int]] = {}  # JavaScript component id -> (init call, .NET object)
        self._in: queue.Queue = queue.Queue()
        self._open = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self._open.addheaders = [("User-Agent", user_agent)]
        html = self._http(base + path).decode("utf-8")
        parts = [json.loads(x) for x in re.findall(r"<!--Blazor:(\{.*?\})-->", html) if '"descriptor"' in x]
        if not parts:
            raise BlazorError("the page holds no Blazor components")
        state = re.search(r"<!--Blazor-Server-Component-State:(.*?)-->", html)
        told = json.loads(self._http(base + "_blazor/negotiate?negotiateVersion=1", b""))
        self._url = base + "_blazor?id=" + (told.get("connectionToken") or told["connectionId"])
        self._http(self._url)
        self._http(self._url, b'{"protocol":"blazorpack","version":1}\x1e')
        threading.Thread(target=self._poll, daemon=True).start()
        self._send(["0", "StartCircuit", [base, base + path, json.dumps(parts), state.group(1) if state else ""]])

    def _http(self, url, data=None, method=None) -> bytes:
        if self.requests >= MAX_REQUESTS and method != "DELETE":
            raise BlazorError(f"stopped after {self.requests} requests: the page may be looping")
        self.requests += 1
        head = {} if data is None else {"Content-Type": "application/octet-stream"}
        with self._open.open(urllib.request.Request(url, data, head, method=method), timeout=100) as r:
            return r.read()

    def _poll(self):
        first = True
        while not self._stop:
            try:
                d = self._http(self._url)
            except Exception as e:  # noqa: BLE001 - handed to the main thread
                self._in.put(e)
                return
            if first and d:
                d, first = d.partition(b"\x1e")[2], False  # the handshake's answer
            self._in.put(d)

    def _send(self, *messages):
        t = time.time()
        self._http(self._url, b"".join(to_frame([1, {}, i, target, args]) for i, target, args in messages))
        self.delay = max(time.time() - t, 0.8 * self.delay)

    def _handle(self, d):
        if isinstance(d, Exception):
            raise BlazorError(f"the connection was lost: {d}")
        replies = []
        for m in from_frames(d):
            if m[0] == 7:
                raise BlazorError("the server closed the connection")
            if m[0] != 1:
                continue
            target, a = m[3], m[4]
            if target == "JS.Error":
                raise BlazorError(f"the server stopped the page: {a[0]}")
            if target == "JS.EndInvokeDotNet":
                self.pending.discard(a[0])
                if a[1] is False:
                    raise BlazorError(f"the page refused an action: {str(a[2])[:200]}")
            elif target == "JS.AttachComponent":
                self.roots.append(a[0])
            elif target == "JS.RenderBatch":
                self.tree.apply(a[1])
                replies.append([None, "OnRenderCompleted", [a[0], None]])
            elif target == "JS.BeginInvokeJS":
                name, args = a[1], json.loads(a[2] or "[]")
                if name.endswith("console.error"):  # the page failed and is about to build itself anew, for ever
                    raise BlazorError("the page reported an error (a JavaScript call may need a real answer)")
                if name.endswith("attachWebRendererInterop"):
                    self.interop = args[1]["__dotNetObject"]
                elif name.endswith("navigationManager.navigateTo"):
                    self.location = urllib.parse.urljoin(self.base, args[0])
                    replies.append([None, "OnLocationChanged", [self.location, None, False]])
                elif len(args) > 1 and isinstance(args[1], dict) and isinstance(args[1].get("dotNetInstance"), dict):
                    self.objects[args[0]] = (name, args[1]["dotNetInstance"]["__dotNetObject"])
                if a[0]:
                    value = json.dumps(self.answers(name, args))
                    replies.append([None, "EndInvokeJSFromDotNet", [a[0], True, f"[{a[0]},true,{value}]"]])
        if replies:
            self._send(*replies)

    def wait(self, ready, seconds: float, quiet: float = 0.0, what: str = "an answer"):
        """Take in what the server sends until ready() is true, every call is
        confirmed, and nothing more came for `quiet` seconds (longer on a slow
        connection). Returns ready()'s value, or raises. Never let a silence
        alone stand for "ready": from the cloud the pauses are longer."""
        end, last = time.time() + seconds, time.time()
        while True:
            got = None if self.pending else ready()
            if got and time.time() - last >= (max(quiet, 3 * self.delay) if quiet else 0):
                return got
            if time.time() > end:
                if got:
                    return got
                raise BlazorError(f"waited {seconds:.0f} s for {what} (round trip {self.delay:.1f} s): the connection may be "
                                  "slow, or the page may have changed")
            try:
                d = self._in.get(timeout=0.1)
            except queue.Empty:
                continue
            last = time.time()
            self._handle(d)

    def call(self, obj: int, method: str, args: list):
        self.calls += 1
        self.pending.add(str(self.calls))
        self._send([None, "BeginInvokeDotNetFromJS", [str(self.calls), None, method, obj, json.dumps(args)]])

    def fire(self, node: Node, event: str, args: dict | None = None):
        if event not in node.events:
            raise BlazorError(f"<{node.name}> takes no '{event}' event")
        e = {"eventHandlerId": node.events[event], "eventName": event, "eventFieldInfo": None}
        self.call(self.interop, "DispatchEventAsync", [e, args or {"type": event, "detail": 1}])

    def nodes(self):
        for r in self.roots:
            yield from self.tree.component(r).walk()

    def find_all(self, name: str, has=None, **attrs) -> list[Node]:
        out = []
        for n in self.nodes():
            if n.kind == "element" and n.name == name and all(n.attrs.get(k.rstrip("_").replace("_", "-")) == v for k, v in attrs.items()):
                if has is None or has(n):
                    out.append(n)
        return out

    def find(self, name: str, has=None, **attrs) -> Node | None:
        return next(iter(self.find_all(name, has, **attrs)), None)

    def text(self) -> str:
        return " ".join(self.tree.component(r).content() for r in self.roots)

    def close(self):
        self._stop = True
        try:
            self._http(self._url, method="DELETE")
        except Exception:  # noqa: BLE001 - the answer is already in hand
            pass
