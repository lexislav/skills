"""
Small PDF reader and incremental updater, standard library only.

  pdf = Pdf(data)                          parse (classic xref tables with /Prev chains)
  pdf.pages()                              -> [(objnum, dict)] in page order
  pdf.get(obj)                             -> resolved value (follows references)
  add_bleed_box(data, bleed_pt)            -> new bytes: original + an incremental update
                                              writing /BleedBox (and keeping /TrimBox)
  inspect(data)                            -> dict for reports and tests: boxes, fonts,
                                              colour operators, images, links, bookmarks

Only what Typst writes is supported: classic cross-reference tables, uncompressed object
headers. A file with cross-reference streams is refused with a clear message.
"""
import re
import struct
import zlib

WS = b" \t\r\n\f\x00"
DELIM = b"()<>[]{}/%"


class Ref:
    __slots__ = ("num", "gen")

    def __init__(self, num, gen=0):
        self.num, self.gen = num, gen

    def __eq__(self, other):
        return isinstance(other, Ref) and (self.num, self.gen) == (other.num, other.gen)

    def __hash__(self):
        return hash((self.num, self.gen))

    def __repr__(self):
        return f"Ref({self.num}, {self.gen})"


class Name(str):
    """A PDF name (/Type) – a str subclass so dict keys stay readable."""


class Stream:
    def __init__(self, dic, raw):
        self.dict, self.raw = dic, raw

    def data(self):
        f = self.dict.get("Filter")
        filters = f if isinstance(f, list) else ([f] if f else [])
        d = self.raw
        for x in filters:
            if x == "FlateDecode":
                d = zlib.decompress(d)
            else:
                return None            # DCT, JPX, … – image data, not decoded here
        return d


class PdfError(Exception):
    pass


# ------------------------------------------------------------------ lexer / parser
class Parser:
    def __init__(self, data, pos=0):
        self.d, self.i = data, pos

    def skip(self):
        d, n = self.d, len(self.d)
        while self.i < n:
            c = d[self.i:self.i + 1]
            if c in (b" ", b"\t", b"\r", b"\n", b"\f", b"\x00"):
                self.i += 1
            elif c == b"%":
                while self.i < n and d[self.i:self.i + 1] not in (b"\r", b"\n"):
                    self.i += 1
            else:
                break

    def token(self):
        self.skip()
        d, i = self.d, self.i
        c = d[i:i + 1]
        if c in (b"[", b"]", b"{", b"}"):
            self.i += 1
            return c
        if c == b"<" and d[i + 1:i + 2] == b"<":
            self.i += 2
            return b"<<"
        if c == b">" and d[i + 1:i + 2] == b">":
            self.i += 2
            return b">>"
        j = i + 1 if c == b"/" else i
        while j < len(d) and d[j:j + 1] not in WS and d[j:j + 1] not in DELIM:
            j += 1
        if j == i:
            raise PdfError(f"unexpected byte {c!r} at {i}")
        self.i = j
        return d[i:j]

    def value(self):
        self.skip()
        d, i = self.d, self.i
        c = d[i:i + 1]
        if c == b"(":
            return self._string()
        if c == b"<" and d[i + 1:i + 2] != b"<":
            j = d.index(b">", i)
            self.i = j + 1
            h = re.sub(rb"\s", b"", d[i + 1:j])
            return bytes.fromhex((h + b"0" * (len(h) % 2)).decode())
        t = self.token()
        if t == b"<<":
            out = {}
            while True:
                self.skip()
                if self.d[self.i:self.i + 2] == b">>":
                    self.i += 2
                    return out
                k = self.token()
                if not k.startswith(b"/"):
                    raise PdfError(f"dictionary key expected at {self.i}, got {k!r}")
                out[Name(k[1:].decode("latin-1"))] = self.value()
        if t == b"[":
            out = []
            while True:
                self.skip()
                if self.d[self.i:self.i + 1] == b"]":
                    self.i += 1
                    return out
                out.append(self.value())
        if t.startswith(b"/"):
            return Name(t[1:].decode("latin-1"))
        if t == b"true":
            return True
        if t == b"false":
            return False
        if t == b"null":
            return None
        if re.fullmatch(rb"[+-]?\d+", t):
            # an integer may be the start of "n g R"
            save = self.i
            m = re.compile(rb"\s+(\d+)\s+R(?=[\s/\[\]<>()%]|$)").match(self.d, self.i)
            if m:
                self.i = m.end()
                return Ref(int(t), int(m.group(1)))
            self.i = save
            return int(t)
        if re.fullmatch(rb"[+-]?(\d+\.?\d*|\.\d+)", t):
            return float(t)
        return t.decode("latin-1")         # operator or keyword

    def _string(self):
        d, i, depth, out = self.d, self.i + 1, 1, bytearray()
        esc = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f",
               b"(": b"(", b")": b")", b"\\": b"\\"}
        while i < len(d):
            c = d[i:i + 1]
            if c == b"\\":
                nxt = d[i + 1:i + 2]
                if nxt in esc:
                    out += esc[nxt]; i += 2
                elif nxt.isdigit():
                    m = re.match(rb"[0-7]{1,3}", d[i + 1:i + 4])
                    out.append(int(m.group(0), 8) & 255); i += 1 + len(m.group(0))
                else:
                    i += 2               # line continuation or unknown escape
                continue
            if c == b"(":
                depth += 1
            elif c == b")":
                depth -= 1
                if depth == 0:
                    self.i = i + 1
                    return bytes(out)
            out += c
            i += 1
        raise PdfError("unterminated string")


# ------------------------------------------------------------------ serializer
def _num(v):
    if isinstance(v, float):
        s = f"{v:.5f}".rstrip("0").rstrip(".")
        return s if s not in ("", "-0") else "0"
    return str(v)


def dump(v):
    if isinstance(v, Ref):
        return f"{v.num} {v.gen} R".encode()
    if isinstance(v, Name):
        return b"/" + v.encode("latin-1")
    if isinstance(v, bool):
        return b"true" if v else b"false"
    if v is None:
        return b"null"
    if isinstance(v, (int, float)):
        return _num(v).encode()
    if isinstance(v, bytes):
        return b"<" + v.hex().encode() + b">"
    if isinstance(v, str):                 # plain text string
        return b"(" + v.encode("latin-1").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"
    if isinstance(v, list):
        return b"[" + b" ".join(dump(x) for x in v) + b"]"
    if isinstance(v, dict):
        return b"<<" + b"".join(b"/" + k.encode("latin-1") + b" " + dump(x) for k, x in v.items()) + b">>"
    raise TypeError(type(v))


# ------------------------------------------------------------------ file
class Pdf:
    def __init__(self, data):
        if not data.startswith(b"%PDF-"):
            raise PdfError("not a PDF file")
        self.data = data
        self.offsets = {}                  # objnum -> byte offset (newest wins)
        self.trailer = {}
        self._cache = {}
        m = list(re.finditer(rb"startxref\s+(\d+)", data))
        if not m:
            raise PdfError("no startxref")
        self._read_xref(int(m[-1].group(1)))

    def _read_xref(self, pos):
        seen = set()
        first = True
        while pos is not None and pos not in seen:
            seen.add(pos)
            p = Parser(self.data, pos)
            p.skip()
            if self.data[p.i:p.i + 4] != b"xref":
                raise PdfError("cross-reference streams are not supported (only classic xref tables, "
                               "as Typst writes them)")
            p.i += 4
            while True:
                p.skip()
                if self.data[p.i:p.i + 7] == b"trailer":
                    p.i += 7
                    break
                start, count = int(p.token()), int(p.token())
                for k in range(count):
                    p.skip()
                    row = self.data[p.i:p.i + 20]
                    off, _gen, kind = row[:10], row[11:16], row[17:18]
                    p.i += 18
                    num = start + k
                    if kind == b"n" and num not in self.offsets:
                        self.offsets[num] = int(off)
            tr = p.value()
            if first:
                self.trailer = tr
                first = False
            pos = tr.get("Prev")

    def obj(self, num):
        """Raw object (dict, Stream, …) by number, as stored."""
        if num in self._cache:
            return self._cache[num]
        off = self.offsets.get(num)
        if off is None:
            return None
        p = Parser(self.data, off)
        n, g, kw = p.token(), p.token(), p.token()
        if int(n) != num or kw != b"obj":
            raise PdfError(f"object {num}: bad header at {off}")
        v = p.value()
        p.skip()
        if self.data[p.i:p.i + 6] == b"stream":
            i = p.i + 6
            if self.data[i:i + 2] == b"\r\n":
                i += 2
            elif self.data[i:i + 1] in (b"\n", b"\r"):
                i += 1
            length = self.get(v.get("Length"))
            v = Stream(v, self.data[i:i + length])
        self._cache[num] = v
        return v

    def get(self, v):
        while isinstance(v, Ref):
            v = self.obj(v.num)
        return v

    def dict_of(self, v):
        v = self.get(v)
        return v.dict if isinstance(v, Stream) else v

    def root(self):
        return self.get(self.trailer["Root"])

    def pages(self):
        out = []

        def walk(ref, inherited):
            node = self.get(ref)
            inh = dict(inherited)
            for k in ("MediaBox", "Resources", "CropBox", "Rotate"):
                if k in node:
                    inh[k] = node[k]
            if node.get("Type") == "Pages":
                for kid in node.get("Kids", []):
                    walk(kid, inh)
            else:
                d = dict(node)
                for k, v in inh.items():
                    d.setdefault(k, v)
                out.append((ref.num if isinstance(ref, Ref) else None, d))
        walk(self.root()["Pages"], {})
        return out


# ------------------------------------------------------------------ incremental update
def incremental_update(data, changed, new_objects=(), trailer_extra=None):
    """Append an update. changed = {objnum: value} replaces existing objects;
    new_objects = [value | (dict, stream_bytes)] are appended with fresh numbers
    (returned in order). Values are Python structures (see dump)."""
    pdf = Pdf(data)
    size = int(pdf.trailer["Size"])
    out = bytearray(data)
    if not out.endswith(b"\n"):
        out += b"\n"
    offsets = {}

    def write(num, v):
        offsets[num] = len(out)
        if isinstance(v, tuple):
            dic, raw = v
            dic = dict(dic, Length=len(raw))
            out.extend(f"{num} 0 obj\n".encode() + dump(dic) + b"\nstream\n" + raw + b"\nendstream\nendobj\n")
        else:
            out.extend(f"{num} 0 obj\n".encode() + dump(v) + b"\nendobj\n")

    for num, v in changed.items():
        write(num, v)
    new_nums = []
    for v in new_objects:
        write(size, v)
        new_nums.append(size)
        size += 1
    xref = len(out)
    out += b"xref\n"
    nums = sorted(offsets)
    # contiguous subsections
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out += f"{nums[i]} {j - i + 1}\n".encode()
        for n in nums[i:j + 1]:
            out += f"{offsets[n]:010d} 00000 n\r\n".encode()
        i = j + 1
    tr = {Name("Size"): size, Name("Root"): pdf.trailer["Root"], Name("Prev"): _last_startxref(data)}
    for k in ("Info", "ID"):
        if k in pdf.trailer:
            tr[Name(k)] = pdf.trailer[k]
    tr.update(trailer_extra or {})
    out += b"trailer\n" + dump(tr) + f"\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out), new_nums


def _last_startxref(data):
    return int(list(re.finditer(rb"startxref\s+(\d+)", data))[-1].group(1))


def _box(v):
    return [float(x) for x in v]


def add_bleed_box(data, bleed_pt, icc=None, output_condition=None):
    """Write /BleedBox = TrimBox grown by bleed_pt (clipped to the MediaBox) on every page.
    Pages without a TrimBox get TrimBox = MediaBox shrunk by nothing (left alone) – then the
    BleedBox equals the MediaBox. Optionally embed an ICC profile as output intent."""
    pdf = Pdf(data)
    changed = {}
    for num, page in pdf.pages():
        raw = dict(pdf.get(Ref(num)))
        media = _box(pdf.get(page["MediaBox"]))
        trim = _box(pdf.get(page.get("TrimBox", page["MediaBox"])))
        bleed = [max(media[0], trim[0] - bleed_pt), max(media[1], trim[1] - bleed_pt),
                 min(media[2], trim[2] + bleed_pt), min(media[3], trim[3] + bleed_pt)]
        raw[Name("BleedBox")] = [round(x, 5) for x in bleed]
        raw.setdefault(Name("TrimBox"), [round(x, 5) for x in trim])
        changed[num] = raw
    new = []
    if icc:
        # new objects get numbers from the trailer's /Size on: profile = size, intent = size + 1
        size = int(pdf.trailer["Size"])
        cond = output_condition or "Custom"
        new.append(({Name("N"): 4, Name("Filter"): Name("FlateDecode")}, zlib.compress(icc)))
        new.append({Name("Type"): Name("OutputIntent"), Name("S"): Name("GTS_PDFX"),
                    Name("OutputConditionIdentifier"): cond, Name("Info"): cond,
                    Name("DestOutputProfile"): Ref(size)})
        cat = dict(pdf.root())
        cat[Name("OutputIntents")] = [Ref(size + 1)]
        changed[pdf.trailer["Root"].num] = cat
    out, _ = incremental_update(data, changed, new)
    return out


# ------------------------------------------------------------------ inspection
COLOR_OPS = {"k": "CMYK", "K": "CMYK", "rg": "RGB", "RG": "RGB", "g": "Gray", "G": "Gray"}
SPACE_OPS = {"sc", "scn", "SC", "SCN"}      # colour in the space chosen by cs / CS
DEVICE = {"DeviceCMYK": "CMYK", "DeviceRGB": "RGB", "DeviceGray": "Gray"}


def _content_ops(stream_bytes):
    """Yield (operator, operands) of a content stream (strings and inline images skipped)."""
    p = Parser(stream_bytes)
    n = len(stream_bytes)
    operands = []
    while True:
        p.skip()
        if p.i >= n:
            return
        c = stream_bytes[p.i:p.i + 1]
        try:
            if c in (b"(", b"<", b"[", b"/") or c.isdigit() or c in (b"-", b"+", b"."):
                operands.append(p.value())
                continue
            t = p.token()
        except PdfError:
            p.i += 1
            continue
        op = t.decode("latin-1")
        if op == "BI":                          # inline image: skip to EI
            j = stream_bytes.find(b"EI", p.i)
            p.i = n if j < 0 else j + 2
            operands = []
            continue
        yield op, operands
        operands = []


def icc_description(profile):
    """The 'desc' text of an ICC profile (v2 'desc' or v4 'mluc'), or None."""
    try:
        count = struct.unpack_from(">I", profile, 128)[0]
        for i in range(count):
            sig, off, size = struct.unpack_from(">4sII", profile, 132 + 12 * i)
            if sig != b"desc":
                continue
            kind = profile[off:off + 4]
            if kind == b"desc":
                ln = struct.unpack_from(">I", profile, off + 8)[0]
                return profile[off + 12: off + 12 + ln].split(b"\0")[0].decode("latin-1").strip() or None
            if kind == b"mluc":
                ln, o = struct.unpack_from(">II", profile, off + 20)
                return profile[off + o: off + o + ln].decode("utf-16-be").strip() or None
    except (struct.error, UnicodeDecodeError):
        pass
    return None


def describe_space(pdf, cs):
    """A readable name for a colour space object: 'CMYK', 'ICC-based RGB (sRGB IEC61966-2.1)',
    'Separation (Black)', 'Pattern' …"""
    cs = pdf.get(cs)
    if isinstance(cs, Name):
        return DEVICE.get(str(cs), str(cs))
    if isinstance(cs, list) and cs:
        kind = str(cs[0])
        if kind == "ICCBased":
            st = pdf.get(cs[1])
            nc = st.dict.get("N") if isinstance(st, Stream) else None
            base = {1: "Gray", 3: "RGB", 4: "CMYK"}.get(nc, "?")
            desc = icc_description(st.data() or b"") if isinstance(st, Stream) else None
            return f"ICC-based {base}" + (f" ({desc})" if desc else "")
        if kind in ("Separation", "DeviceN") and len(cs) > 1:
            names = pdf.get(cs[1])
            names = names if isinstance(names, list) else [names]
            return f"{kind} ({', '.join(str(pdf.get(x)) for x in names)})"
        return kind
    return "?"


def _font_name(pdf, font):
    f = pdf.dict_of(font)
    name = f.get("BaseFont", "?")
    desc = f.get("FontDescriptor")
    if desc is None and f.get("DescendantFonts"):
        df = pdf.dict_of(pdf.get(f["DescendantFonts"])[0])
        desc = df.get("FontDescriptor")
    embedded = False
    if desc is not None:
        dd = pdf.dict_of(desc)
        embedded = any(k in dd for k in ("FontFile", "FontFile2", "FontFile3"))
    return str(name), embedded


def inspect(data):
    pdf = Pdf(data)
    info = {"pages": [], "fonts": {}, "color_ops": {}, "images": [], "links": [], "bookmarks": 0,
            "lang": None, "title": None, "tagged": False, "output_intents": 0, "xobject_spaces": set()}
    root = pdf.root()
    info["lang"] = pdf.get(root.get("Lang"))
    info["tagged"] = bool(pdf.get(root.get("MarkInfo", {})).get("Marked")) if root.get("MarkInfo") else False
    info["output_intents"] = len(pdf.get(root.get("OutputIntents", [])) or [])
    if "Info" in pdf.trailer:
        t = pdf.get(pdf.get(pdf.trailer["Info"]).get("Title"))
        if isinstance(t, bytes):
            t = t[2:].decode("utf-16-be") if t.startswith(b"\xfe\xff") else t.decode("latin-1")
        info["title"] = t
    ol = pdf.get(root.get("Outlines"))
    if ol:
        def count(node):
            n = 0
            item = node.get("First")
            while item is not None:
                it = pdf.get(item)
                n += 1 + count(it)
                item = it.get("Next")
            return n
        info["bookmarks"] = count(ol)
    seen_xobj = set()
    for num, page in pdf.pages():
        boxes = {k: _box(pdf.get(page[k])) for k in ("MediaBox", "TrimBox", "BleedBox", "CropBox") if k in page}
        info["pages"].append(boxes)
        res = pdf.dict_of(page.get("Resources", {}))
        for _, fref in (pdf.dict_of(res.get("Font", {})) or {}).items():
            name, emb = _font_name(pdf, fref)
            info["fonts"][name] = info["fonts"].get(name, True) and emb
        for _, xref in (pdf.dict_of(res.get("XObject", {})) or {}).items():
            _xobject(pdf, xref, info, seen_xobj)
        contents = page.get("Contents")
        streams = pdf.get(contents)
        streams = streams if isinstance(streams, list) else [contents]
        for s in streams:
            st = pdf.get(s)
            if isinstance(st, Stream):
                _scan_ops(st.data() or b"", info, pdf, pdf.dict_of(res.get("ColorSpace", {})) or {})
        for a in pdf.get(page.get("Annots", [])) or []:
            ad = pdf.get(a)
            if ad.get("Subtype") == "Link":
                act = pdf.get(ad.get("A", {})) or {}
                uri = pdf.get(act.get("URI"))
                info["links"].append(uri.decode("latin-1") if isinstance(uri, bytes) else (uri or "internal"))
    info["xobject_spaces"] = sorted(info["xobject_spaces"])
    return info


def _scan_ops(data, info, pdf=None, spaces=None):
    """Count colour-setting operators by colour space. Device operators (k, rg, g) count as
    CMYK / RGB / Gray; sc/scn count under the space the last cs/CS chose, by its name."""
    current = {"fill": "Gray", "stroke": "Gray"}           # the PDF default space
    names = {}
    for op, operands in _content_ops(data):
        if op in ("cs", "CS") and operands and isinstance(operands[-1], Name):
            n = str(operands[-1])
            if n not in names:
                names[n] = DEVICE.get(n) or (describe_space(pdf, spaces[Name(n)] if Name(n) in spaces
                                                            else spaces.get(n)) if pdf and spaces else n)
            current["fill" if op == "cs" else "stroke"] = names[n]
            continue
        if op in COLOR_OPS:
            k = COLOR_OPS[op]
        elif op in SPACE_OPS:
            k = current["fill" if op in ("sc", "scn") else "stroke"]
        else:
            continue
        info["color_ops"][k] = info["color_ops"].get(k, 0) + 1


def _xobject(pdf, ref, info, seen):
    key = ref.num if isinstance(ref, Ref) else id(ref)
    if key in seen:
        return
    seen.add(key)
    x = pdf.get(ref)
    if not isinstance(x, Stream):
        return
    d = x.dict
    if d.get("Subtype") == "Image":
        cs = pdf.get(d.get("ColorSpace"))
        if isinstance(cs, list):
            kind = str(cs[0])
            if kind == "ICCBased":
                n = pdf.dict_of(cs[1]).get("N")
                kind = {1: "ICC Gray", 3: "ICC RGB", 4: "ICC CMYK"}.get(n, "ICC")
        else:
            kind = str(cs) if cs else "?"
        info["images"].append({"width": d.get("Width"), "height": d.get("Height"), "space": kind,
                               "filter": str(d.get("Filter"))})
        info["xobject_spaces"].add(kind)
    elif d.get("Subtype") == "Form":
        res = pdf.dict_of(d.get("Resources", {})) or {}
        for _, fref in (pdf.dict_of(res.get("Font", {})) or {}).items():
            name, emb = _font_name(pdf, fref)
            info["fonts"][name] = info["fonts"].get(name, True) and emb
        for _, xr in (pdf.dict_of(res.get("XObject", {})) or {}).items():
            _xobject(pdf, xr, info, seen)
        _scan_ops(x.data() or b"", info)


def mm(v):
    return round(v / 72 * 25.4, 2)
