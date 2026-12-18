#!/usr/bin/env python3
"""
Build an InDesign IDML package (also opens in Affinity) from tagged text + a style config.

  python3 build_idml.py TEXT.txt STYLES.json [-o OUT.idml] [--lang cs]

TEXT.txt syntax (see references/tagged-text.md):
  === Story name | cols=1 pages=2 frame=top:60 valign=bottom master=none
  @stylekey paragraph text with {b:bold} {red:colour} <br> <tab>
  # comment

Writes OUT.idml and OUT_report.txt (page plan + typography leftovers).
"""
import argparse
import json
import math
import re
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import typography  # noqa: E402

DOM = "18.0"
NS = 'xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging"'
HDR = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
MM = 72 / 25.4
LSEP, ZWSP = "\u2028", "\u200b"
NOCS = "CharacterStyle/$ID/[No character style]"


def q(v):
    return escape(str(v), {'"': "&quot;"})


def attrs(d):
    return " ".join(f'{k}="{q(v)}"' for k, v in d.items())


def slug(name):
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


class Doc:
    def __init__(self, cfg, lang=None):
        d = cfg["document"]
        self.cfg = cfg
        self.W = round(d["width_mm"] * MM, 3)
        self.H = round(d["height_mm"] * MM, 3)
        m = d.get("margins_mm", {})
        self.mt = round(m.get("top", 15) * MM, 3)
        self.mb = round(m.get("bottom", 15) * MM, 3)
        self.mi = round(m.get("inside", 15) * MM, 3)
        self.mo = round(m.get("outside", 15) * MM, 3)
        self.cols = d.get("columns", 1)
        self.gut = round(d.get("gutter_mm", 5) * MM, 3)
        self.bleed = round(d.get("bleed_mm", 3) * MM, 3)
        self.cpp = d.get("chars_per_page", 3000)
        self.tw = self.W - self.mi - self.mo
        self.colw = round((self.tw - (self.cols - 1) * self.gut) / self.cols, 3)
        self.lang = (lang or d.get("language", "cs")).lower()
        self.typo_opts = cfg.get("typography", {})
        self._packs = {}
        self.warnings = []
        pack = self.pack(self.lang)
        self.lang_id = pack.indesign_language if pack else typography.load(self.lang).indesign_language
        self.typo = pack
        self.hyph_min = typography.load(self.lang).hyphenate_min
        self.ps = cfg["paragraph_styles"]
        self.aliases = cfg.get("aliases", {})
        self.cs = dict(cfg.get("character_styles", {}))
        self.cs.setdefault("nb", {"name": "Nezlomit", "nobreak": True})
        self.cs.setdefault("url", {"name": "Webová adresa", "no_language": True})
        self.colors = cfg.get("colors", {})

    def pack(self, lang):
        """Typography pack for a language (None = no rules); per-language options may be
        given as "typography": {"de": {...}} next to the options for the main language."""
        lang = (lang or self.lang).lower()
        if lang not in self._packs:
            opts = {k: v for k, v in self.typo_opts.items() if not isinstance(v, dict)}
            opts.update(self.typo_opts.get(lang, {}))
            pk = typography.load(lang, opts)
            if not pk.active:
                print(f"note: no typography rules for '{lang}' – hyphenation language only")
            self._packs[lang] = pk if pk.active else None
        return self._packs[lang]

    # ---- names ----
    def pself(self, key):
        return f"ParagraphStyle/{self.ps[key]['name']}"

    def cself(self, key):
        return NOCS if key is None else f"CharacterStyle/{self.cs[key]['name']}"

    def color_ref(self, name):
        if name in ("Black", "Paper", "Registration"):
            return f"Color/{name}"
        if name not in self.colors:
            sys.exit(f"unknown colour: {name}")
        return f"Color/{slug(name)}"

    def expr(self, v):
        if isinstance(v, (int, float)):
            return v
        return eval(v, {"__builtins__": {}}, {"text_width": self.tw, "col_width": self.colw, "mm": MM})


# ---------------------------------------------------------------- source
def parse_source(path, doc):
    stories, cur = [], None
    for n, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = raw.rstrip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("=== "):
            head, _, opts = line[4:].partition("|")
            o = dict(kv.split("=", 1) for kv in opts.split())
            cur = {"name": head.strip(), "opts": o, "paras": []}
            stories.append(cur)
            continue
        m = re.match(r"@([\w-]+)\s+(.*)$", line)
        if not m or cur is None:
            sys.exit(f"line {n}: unknown format: {line!r}")
        key = doc.aliases.get(m.group(1), m.group(1))
        if key not in doc.ps and key.endswith("k") and key[:-1] in doc.ps:
            key = key[:-1]                    # e.g. odrk → odr when the preset has no "last item" style
        if key not in doc.ps:
            sys.exit(f"line {n}: unknown paragraph style @{m.group(1)}")
        cur["paras"].append((key, m.group(2), n))
    return stories


def parse_inline(text, doc, typo=None):
    keys = "|".join(re.escape(k) for k in doc.cs if "+" not in k)
    text = text.replace("<br>", LSEP).replace("<tab>", "\t")
    if typo:
        text = typo.normalize(text)
    chars, flags, stack, i = [], [], [], 0
    while i < len(text):
        m = re.match(r"\{(" + keys + "):", text[i:])
        if m:
            stack.append(m.group(1)); i += m.end(); continue
        if text[i] == "}" and stack:
            stack.pop(); i += 1; continue
        chars.append(text[i]); flags.append(frozenset(stack)); i += 1
    if stack:
        raise ValueError(f"unclosed tag in: {text}")
    return "".join(chars), flags


def pick_cstyle(flags, doc):
    best, size = None, 0
    for k in doc.cs:
        parts = set(k.split("+"))
        if parts <= flags and len(parts) > size:
            best, size = k, len(parts)
    return best


def build_runs(text, doc, typo=None):
    plain, flags = parse_inline(text, doc, typo)
    if typo:
        plain2, spans = typo.apply(plain)
        assert len(plain2) == len(plain)
        flags = list(flags)
        for a, b, kind in spans:
            for k in range(a, b):
                flags[k] = flags[k] | {kind}
        plain = plain2
    runs = []
    for k, ch in enumerate(plain):
        f = flags[k]
        if "url" in f and ch == "/" and plain[k - 1:k] != "/" and plain[k + 1:k + 2] != "/":
            ch += ZWSP
        cs = pick_cstyle(f, doc)
        if runs and runs[-1][0] == cs:
            runs[-1][1] += ch
        else:
            runs.append([cs, ch])
    return runs


# ---------------------------------------------------------------- resources
BALANCE_KEYS = re.compile(r"^(h\d|perex|quote|vyzva|foto|caption|obalka)")
LIST_KEYS = re.compile(r"^(odr|cis|ul|ol)")
RUNT_GREP = r"(?<=\s)\S{1,12}\s\S{1,12}[[:punct:]]*$"   # last two short words stay together


def eff(doc, key, prop, default=None):
    """Effective value of a style property, following "based" up to _base."""
    seen = set()
    while key and key not in seen:
        seen.add(key)
        p = doc.ps[key]
        if prop in p:
            return p[prop]
        key = p.get("based", "_base" if key != "_base" else None)
    return default


def wrap_settings(key, doc):
    """Balanced text (web: text-wrap balance / pretty) as InDesign settings.
    balance  → Balance Ragged Lines; default on for headings, lead, quotes, captions
    no_runts → GREP style keeping the last two words together; default on for justified
               text and lists. Both can be set per style in styles.json."""
    if key == "_base":
        return False, False
    just = eff(doc, key, "just", "LeftAlign")
    justified = "Justified" in just
    balance = doc.ps[key].get("balance", bool(BALANCE_KEYS.match(key)) and not justified
                              and not doc.ps[key].get("list"))
    if balance and justified:
        doc.warnings.append(f"@{key}: balance has no effect on a justified style – not written")
        balance = False
    runts = doc.ps[key].get("no_runts", justified or bool(LIST_KEYS.match(key)) or bool(doc.ps[key].get("list")))
    return balance, runts


def pstyle_xml(key, doc):
    p = doc.ps[key]
    name = p["name"]
    a = {"Self": doc.pself(key), "Name": name, "Imported": "false", "KeyboardShortcut": "0 0"}
    nxt = p.get("next")
    a["NextStyle"] = doc.pself(nxt) if nxt else a["Self"]
    based = p.get("based", "_base" if key != "_base" else None)
    if key == "_base":
        a.update({"PointSize": 10, "FontStyle": "Regular", "FillColor": "Color/Black",
                  "Justification": "LeftAlign", "Hyphenation": "true", "HyphenateCapitalizedWords": "false",
                  "HyphenateWordsLongerThan": 6, "HyphenateAfterFirst": doc.hyph_min, "HyphenateBeforeLast": doc.hyph_min,
                  "HyphenateLadderLimit": 2, "HyphenationZone": 0, "HyphenateLastWord": "false",
                  "HyphenateAcrossColumns": "false", "KeepLinesTogether": "true", "KeepFirstLines": 2,
                  "KeepLastLines": 2, "KeepAllLinesTogether": "false", "KeepWithNext": 0,
                  "MinimumWordSpacing": 85, "DesiredWordSpacing": 100, "MaximumWordSpacing": 125,
                  "SpaceBefore": 0, "SpaceAfter": 0, "FirstLineIndent": 0, "LeftIndent": 0, "RightIndent": 0,
                  "Capitalization": "Normal", "Tracking": 0, "Composer": "HL Composer",
                  "StartParagraph": "Anywhere", "SpanColumnType": "SingleColumn"})
        if doc.lang_id:
            a["AppliedLanguage"] = doc.lang_id
    simple = {"style": "FontStyle", "size": "PointSize", "just": "Justification", "sb": "SpaceBefore",
              "sa": "SpaceAfter", "fi": "FirstLineIndent", "li": "LeftIndent", "ri": "RightIndent",
              "keepnext": "KeepWithNext", "track": "Tracking", "start": "StartParagraph"}
    for k, ak in simple.items():
        if k in p:
            a[ak] = p[k]
    for k, ak in {"keepall": "KeepAllLinesTogether", "hyph": "Hyphenation"}.items():
        if k in p:
            a[ak] = "true" if p[k] else "false"
    if "caps" in p:
        a["Capitalization"] = "AllCaps" if p["caps"] else "Normal"
    if "color" in p:
        a["FillColor"] = doc.color_ref(p["color"])
    if p.get("span"):
        a["SpanColumnType"] = "SpanColumns"; a["SpanSplitColumnCount"] = "All"
    if p.get("list") == "bullet":
        a["BulletsAndNumberingListType"] = "BulletList"
    if p.get("list") == "number":
        a.update({"BulletsAndNumberingListType": "NumberedList", "NumberingExpression": "^#.^t",
                  "NumberingFormat": "1, 2, 3, 4...", "NumberingStartAt": 1, "NumberingContinue": "false"})
    props = [f'<BasedOn type="object">{q(doc.pself(based))}</BasedOn>' if based
             else '<BasedOn type="string">$ID/[No paragraph style]</BasedOn>',
             '<PreviewColor type="enumeration">Nothing</PreviewColor>']
    if "lead" in p:
        props.append(f'<Leading type="unit">{p["lead"]}</Leading>')
    if "font" in p:
        props.append(f'<AppliedFont type="string">{q(p["font"])}</AppliedFont>')
    if p.get("list") == "bullet":
        props.append(f'<BulletChar BulletCharacterType="UnicodeOnly" BulletCharacterValue="{ord(p.get("bullet", "•"))}"/>')
        props.append('<BulletsTextAfter type="string">^t</BulletsTextAfter>')
    if p.get("list") == "number":
        props.append('<AppliedNumberingList type="object">NumberingList/$ID/[Default]</AppliedNumberingList>')
    balance, runts = wrap_settings(key, doc)
    if key != "_base":
        props.append('<BalanceRaggedLines type="enumeration">%s</BalanceRaggedLines>'
                     % ("FullyBalanced" if balance else "NoBalancing"))
        if runts:
            props.append('<AllGREPStyles type="list"><ListItem type="record">'
                         f'<AppliedCharacterStyle type="object">{q(doc.cself("nb"))}</AppliedCharacterStyle>'
                         f'<GrepExpression type="string">{escape(RUNT_GREP)}</GrepExpression>'
                         '</ListItem></AllGREPStyles>')
        else:
            props.append('<AllGREPStyles type="list"/>')
    if "tabs" in p:
        items = "".join(
            '<ListItem type="record"><Alignment type="enumeration">%s</Alignment>'
            '<AlignmentCharacter type="string">.</AlignmentCharacter><Leader type="string"></Leader>'
            '<Position type="unit">%s</Position></ListItem>' % (al, round(doc.expr(pos), 3))
            for al, pos in p["tabs"])
        props.append(f'<TabList type="list">{items}</TabList>')
    return f'<ParagraphStyle {attrs(a)}><Properties>{"".join(props)}</Properties></ParagraphStyle>'


def cstyle_xml(key, doc):
    c = doc.cs[key]
    a = {"Self": doc.cself(key), "Imported": "false", "KeyboardShortcut": "0 0", "Name": c["name"]}
    if "style" in c: a["FontStyle"] = c["style"]
    if "color" in c: a["FillColor"] = doc.color_ref(c["color"])
    if "position" in c: a["Position"] = c["position"]
    if "caps" in c: a["Capitalization"] = c["caps"]
    if "size" in c: a["PointSize"] = c["size"]
    if c.get("nobreak"): a["NoBreak"] = "true"
    if c.get("no_language"): a["AppliedLanguage"] = "$ID/[No Language]"
    props = '<BasedOn type="string">$ID/[No character style]</BasedOn><PreviewColor type="enumeration">Nothing</PreviewColor>'
    if "font" in c:
        props += f'<AppliedFont type="string">{q(c["font"])}</AppliedFont>'
    return f'<CharacterStyle {attrs(a)}><Properties>{props}</Properties></CharacterStyle>'


def styles_xml(doc):
    cs = [f'<CharacterStyle Self="{NOCS}" Imported="false" Name="$ID/[No character style]"/>']
    cs += [cstyle_xml(k, doc) for k in doc.cs]
    ps = ['<ParagraphStyle Self="ParagraphStyle/$ID/[No paragraph style]" Name="$ID/[No paragraph style]" Imported="false"/>',
          '<ParagraphStyle Self="ParagraphStyle/$ID/NormalParagraphStyle" Name="$ID/NormalParagraphStyle" Imported="false" '
          'NextStyle="ParagraphStyle/$ID/NormalParagraphStyle" KeyboardShortcut="0 0"><Properties>'
          '<BasedOn type="string">$ID/[No paragraph style]</BasedOn><PreviewColor type="enumeration">Nothing</PreviewColor>'
          '</Properties></ParagraphStyle>']
    ps += [pstyle_xml(k, doc) for k in doc.ps]
    default_ps = doc.pself(doc.cfg.get("default_style", next(k for k in doc.ps if k != "_base")))
    obj = ('<RootObjectStyleGroup Self="u_os">'
           '<ObjectStyle Self="ObjectStyle/$ID/[None]" Name="$ID/[None]" AppliedParagraphStyle="ParagraphStyle/$ID/[No paragraph style]" FillColor="Swatch/None" StrokeColor="Swatch/None" StrokeWeight="0"/>'
           '<ObjectStyle Self="ObjectStyle/$ID/[Normal Graphics Frame]" Name="$ID/[Normal Graphics Frame]" FillColor="Swatch/None" StrokeColor="Swatch/None" StrokeWeight="0"><Properties><BasedOn type="object">ObjectStyle/$ID/[None]</BasedOn></Properties></ObjectStyle>'
           f'<ObjectStyle Self="ObjectStyle/$ID/[Normal Text Frame]" Name="$ID/[Normal Text Frame]" AppliedParagraphStyle="{q(default_ps)}" FillColor="Swatch/None" StrokeColor="Swatch/None" StrokeWeight="0"><Properties><BasedOn type="object">ObjectStyle/$ID/[None]</BasedOn></Properties>'
           f'<TextFramePreference TextColumnCount="{doc.cols}" TextColumnGutter="{doc.gut}"/></ObjectStyle>'
           '</RootObjectStyleGroup>')
    return (HDR + f'<idPkg:Styles {NS} DOMVersion="{DOM}">'
            f'<RootCharacterStyleGroup Self="u_cs">{"".join(cs)}</RootCharacterStyleGroup>'
            f'<RootParagraphStyleGroup Self="u_ps">{"".join(ps)}</RootParagraphStyleGroup>'
            '<RootCellStyleGroup Self="u_cell"><CellStyle Self="CellStyle/$ID/[None]" Name="$ID/[None]" AppliedParagraphStyle="ParagraphStyle/$ID/[No paragraph style]"/></RootCellStyleGroup>'
            '<RootTableStyleGroup Self="u_tbl"><TableStyle Self="TableStyle/$ID/[No table style]" Name="$ID/[No table style]"/>'
            '<TableStyle Self="TableStyle/$ID/[Basic Table]" Name="$ID/[Basic Table]"/></RootTableStyleGroup>'
            f'{obj}</idPkg:Styles>')


def graphic_xml(doc):
    out = ['<Color Self="Color/Black" Model="Process" Space="CMYK" ColorValue="0 0 0 100" ColorOverride="Specialblack" AlternateSpace="NoAlternateColor" AlternateColorValue="" Name="Black" ColorEditable="false" ColorRemovable="false" Visible="true" SwatchCreatorID="7937"/>',
           '<Color Self="Color/Paper" Model="Process" Space="CMYK" ColorValue="0 0 0 0" ColorOverride="Specialpaper" AlternateSpace="NoAlternateColor" AlternateColorValue="" Name="Paper" ColorEditable="true" ColorRemovable="false" Visible="true" SwatchCreatorID="7937"/>',
           '<Color Self="Color/Registration" Model="Registration" Space="CMYK" ColorValue="100 100 100 100" ColorOverride="Specialregistration" AlternateSpace="NoAlternateColor" AlternateColorValue="" Name="Registration" ColorEditable="false" ColorRemovable="false" Visible="true" SwatchCreatorID="7937"/>']
    for name, cmyk in doc.colors.items():
        out.append(f'<Color Self="Color/{slug(name)}" Model="Process" Space="CMYK" ColorValue="{" ".join(map(str, cmyk))}" '
                   f'ColorOverride="Normal" AlternateSpace="NoAlternateColor" AlternateColorValue="" Name="{q(name)}" '
                   'ColorEditable="true" ColorRemovable="true" Visible="true" SwatchCreatorID="7937"/>')
    out.append('<Swatch Self="Swatch/None" Name="None" ColorEditable="false" ColorRemovable="false" Visible="true" SwatchCreatorID="7937"/>')
    out.append('<StrokeStyle Self="StrokeStyle/$ID/Solid" Name="$ID/Solid"/>')
    return HDR + f'<idPkg:Graphic {NS} DOMVersion="{DOM}">{"".join(out)}</idPkg:Graphic>'


def fonts_xml(doc):
    out = []
    for i, (fam, styles) in enumerate(doc.cfg.get("fonts", {}).items()):
        fx = "".join(
            f'<Font Self="di_f{i}_{j}" FontFamily="{q(fam)}" Name="{q(fam)} {q(st)}" PostScriptName="{q(ps)}" '
            f'Status="Installed" FontStyleName="{q(st)}" FontType="OpenTypeCFF" WritingScript="0" '
            f'FullName="{q(fam)} {q(st)}" FullNameNative="{q(fam)} {q(st)}" FontStyleNameNative="{q(st)}" PlatformName="$ID/" Version=""/>'
            for j, (st, ps) in enumerate(styles.items()))
        out.append(f'<FontFamily Self="di_fam{i}" Name="{q(fam)}">{fx}</FontFamily>')
    return HDR + f'<idPkg:Fonts {NS} DOMVersion="{DOM}">{"".join(out)}</idPkg:Fonts>'


def margin_pref(doc):
    # IDML stores Left/Right; on facing pages Left = inside
    return (f'<MarginPreference ColumnCount="{doc.cols}" ColumnGutter="{doc.gut}" Top="{doc.mt}" Bottom="{doc.mb}" '
            f'Left="{doc.mi}" Right="{doc.mo}" ColumnDirection="Horizontal"/>')


def preferences_xml(doc, npages):
    return (HDR + f'<idPkg:Preferences {NS} DOMVersion="{DOM}">'
            f'<DocumentPreference PageHeight="{doc.H}" PageWidth="{doc.W}" PagesPerDocument="{npages}" FacingPages="true" '
            f'DocumentBleedTopOffset="{doc.bleed}" DocumentBleedBottomOffset="{doc.bleed}" DocumentBleedInsideOrLeftOffset="{doc.bleed}" '
            f'DocumentBleedOutsideOrRightOffset="{doc.bleed}" DocumentBleedUniformSize="true" AllowPageShuffle="true" '
            'PageBinding="LeftToRight" ColumnDirection="Horizontal" ColumnGuideLocked="true" MasterTextFrame="false" '
            'Intent="PrintIntent" StartPageNumber="1"/>'
            + margin_pref(doc) +
            '<TextPreference TypographersQuotes="true" SmartTextReflow="true" AddPages="EndOfStory" LimitToMasterTextFrames="false" '
            'PreserveFacingPageSpreads="false" DeleteEmptyPages="false"/>'
            f'<GridPreference BaselineStart="{doc.mt}" BaselineDivision="{doc.cfg["document"].get("baseline_pt", 12)}" BaselineShown="false" '
            'BaselineGridRelativeOption="TopOfPageOfBaselineGridRelativeOption" DocumentGridShown="false" DocumentGridSnapto="false"/>'
            '<ViewPreference HorizontalMeasurementUnits="Millimeters" VerticalMeasurementUnits="Millimeters" '
            'TypographicMeasurementUnits="Points" TextSizeMeasurementUnits="Points" PrintDialogMeasurementUnits="Millimeters" '
            'LineMeasurementUnits="Points" PointsPerInch="72"/>'
            '</idPkg:Preferences>')


# ---------------------------------------------------------------- stories / spreads
def story_xml(sid, paras, doc, inline=None, lang=None):
    body = []
    typo = doc.pack(lang)
    lang_attr = ""
    if lang and lang.lower() != doc.lang:
        lang_attr = f' AppliedLanguage="{q(typography.load(lang).indesign_language)}"'
    for idx, (key, text, _n) in enumerate(paras):
        runs = inline if inline is not None else build_runs(text, doc, typo)
        if doc.ps[key].get("lead_tab"):
            runs.insert(0, [None, "\t"])
        csr = []
        for k, (cs, t) in enumerate(runs):
            br = "<Br/>" if (k == len(runs) - 1 and idx < len(paras) - 1) else ""
            content = t.replace("\x00PAGE\x00", "\x00")
            content = escape(content).replace("\x00", "<?ACE 18?>")
            csr.append(f'<CharacterStyleRange AppliedCharacterStyle="{q(doc.cself(cs))}"><Content>{content}</Content>{br}</CharacterStyleRange>')
        body.append(f'<ParagraphStyleRange AppliedParagraphStyle="{q(doc.pself(key))}"{lang_attr}>{"".join(csr)}</ParagraphStyleRange>')
    return (HDR + f'<idPkg:Story {NS} DOMVersion="{DOM}">'
            f'<Story Self="{sid}" AppliedTOCStyle="n" TrackChanges="false" StoryTitle="$ID/" AppliedNamedGrid="n">'
            '<StoryPreference OpticalMarginAlignment="true" OpticalMarginSize="10" FrameType="TextFrameType" '
            'StoryOrientation="Horizontal" StoryDirection="LeftToRightDirection"/>'
            '<InCopyExportOption IncludeGraphicProxies="true" IncludeAllResources="false"/>'
            f'{"".join(body)}</Story></idPkg:Story>')


def rect_path(x0, y0, x1, y1):
    pts = [(x0, y0), (x0, y1), (x1, y1), (x1, y0)]
    pp = "".join(f'<PathPointType Anchor="{x} {y}" LeftDirection="{x} {y}" RightDirection="{x} {y}"/>' for x, y in pts)
    return f'<Properties><PathGeometry><GeometryPathType PathOpen="false"><PathPointArray>{pp}</PathPointArray></GeometryPathType></PathGeometry></Properties>'


def text_frame(doc, fid, story, prev, nxt, box, cols, transform="1 0 0 1 0 0", vjust="TopAlign"):
    x0, y0, x1, y1 = (round(v, 3) for v in box)
    colw = round(((x1 - x0) - (cols - 1) * doc.gut) / cols, 3)
    return (f'<TextFrame Self="{fid}" ParentStory="{story}" PreviousTextFrame="{prev}" NextTextFrame="{nxt}" '
            f'ContentType="TextType" ItemLayer="u_layer" Locked="false" Visible="true" '
            f'AppliedObjectStyle="ObjectStyle/$ID/[Normal Text Frame]" ItemTransform="{transform}">'
            f'{rect_path(x0, y0, x1, y1)}'
            f'<TextFramePreference TextColumnCount="{cols}" TextColumnGutter="{doc.gut}" TextColumnFixedWidth="{colw}" '
            f'UseFixedColumnWidth="false" VerticalJustification="{vjust}" FirstBaselineOffset="AscentOffset" AutoSizingType="Off"/>'
            '</TextFrame>')


def page_xml(doc, pid, name, master, x_off):
    return (f'<Page Self="{pid}" Name="{name}" AppliedMaster="{master}" OverrideList="" TabOrder="" '
            f'GeometricBounds="0 0 {doc.H} {doc.W}" ItemTransform="1 0 0 1 {x_off} {-doc.H / 2}" '
            'MasterPageTransform="1 0 0 1 0 0" GridStartingPoint="TopOutside" UseMasterGrid="true">'
            '<Properties><PageColor type="enumeration">UseMasterColor</PageColor></Properties>'
            f'{margin_pref(doc)}</Page>')


def master_xml(doc, files):
    W, H = doc.W, doc.H
    pages = page_xml(doc, "u_mp_l", "A", "n", -W) + page_xml(doc, "u_mp_r", "A", "n", 0)
    items, stories = "", []
    f = doc.cfg.get("folio")
    if f:
        key = f.get("style")
        tmpl = f.get("template", "#").replace("#", "\x00PAGE\x00")
        runs = []
        plain, flags = parse_inline(tmpl, doc, doc.typo)
        for ch, fl in zip(plain, flags):
            cs = pick_cstyle(fl, doc)
            if runs and runs[-1][0] == cs:
                runs[-1][1] += ch
            else:
                runs.append([cs, ch])
        off = f.get("offset_mm", 8) * MM
        length, thick = 120, 14
        for side, sid in (("l", "u_folio_ls"), ("r", "u_folio_rs")):
            if f.get("placement", "outer-vertical") == "outer-vertical":
                tx = (-W + off) if side == "l" else (W - off - thick)
                tr, box = f"0 -1 1 0 {tx} {length / 2}", (0, 0, length, thick)
            else:   # bottom-outside
                y0 = H / 2 - off - thick
                box = (-W + doc.mo, y0, -W + doc.mo + length, y0 + thick) if side == "l" else (W - doc.mo - length, y0, W - doc.mo, y0 + thick)
                tr = "1 0 0 1 0 0"
            items += text_frame(doc, f"u_folio_{side}", sid, "n", "n", box, 1, transform=tr, vjust="CenterAlign")
            files[f"Stories/Story_{sid}.xml"] = story_xml(sid, [(key, "", 0)], doc, inline=[list(r) for r in runs])
            stories.append(sid)
    files["MasterSpreads/MasterSpread_u_master.xml"] = (
        HDR + f'<idPkg:MasterSpread {NS} DOMVersion="{DOM}">'
        '<MasterSpread Self="u_master" Name="A-Master" NamePrefix="A" BaseName="Master" ShowMasterItems="true" '
        'PageCount="2" OverriddenPageItemProps="" PrimaryTextFrame="n" ItemTransform="1 0 0 1 0 0">'
        f'{pages}{items}</MasterSpread></idPkg:MasterSpread>')
    return stories


def plan_pages(stories, doc):
    plan = []
    for i, st in enumerate(stories):
        n = sum(len(t) for _, t, _ in st["paras"])
        cols = int(st["opts"].get("cols", doc.cols))
        default = max(1, math.ceil(n / (doc.cpp * cols / doc.cols)))
        plan += [i] * int(st["opts"].get("pages", default))
    return plan


def build(text_path, cfg_path, out_path, lang=None):
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    doc = Doc(cfg, lang)
    stories = parse_source(text_path, doc)
    sids = [f"u_st{i + 1:02d}" for i in range(len(stories))]
    plan = plan_pages(stories, doc)
    npages = len(plan)
    files = {}
    for sid, st in zip(sids, stories):
        files[f"Stories/Story_{sid}.xml"] = story_xml(sid, st["paras"], doc, lang=st["opts"].get("lang"))
    folio_stories = master_xml(doc, files)

    frames = {}
    for si in set(plan):
        pnos = [p for p, s in enumerate(plan) if s == si]
        ids = [f"u_tf{si + 1:02d}_{k}" for k in range(len(pnos))]
        for k, pno in enumerate(pnos):
            frames[pno] = (si, ids[k], ids[k - 1] if k else "n", ids[k + 1] if k + 1 < len(ids) else "n")

    W, H = doc.W, doc.H
    groups = [[0]] + [list(range(i, min(i + 2, npages))) for i in range(1, npages, 2)]
    spread_files = []
    for gi, grp in enumerate(groups):
        sp = f"u_sp{gi + 1:02d}"
        parts = []
        for pno in grp:
            right = pno % 2 == 0
            st = stories[frames[pno][0]]
            master = "n" if st["opts"].get("master") == "none" else "u_master"
            parts.append(page_xml(doc, f"u_pg{pno + 1:02d}", str(pno + 1), master, 0 if right else -W))
        for pno in grp:
            right = pno % 2 == 0
            si, fid, prev, nxt = frames[pno]
            o = stories[si]["opts"]
            x0 = (doc.mi if right else -W + doc.mo)
            x1 = (W - doc.mo if right else -doc.mi)
            y0, y1 = -H / 2 + doc.mt, H / 2 - doc.mb
            fr = o.get("frame")
            if fr:
                where, _, h = fr.partition(":")
                h = float(h) * MM
                if where == "top":
                    y1 = y0 + h
                elif where == "bottom":
                    y0 = y1 - h
            parts.append(text_frame(doc, fid, sids[si], prev, nxt, (x0, y0, x1, y1),
                                    int(o.get("cols", doc.cols)),
                                    vjust={"bottom": "BottomAlign", "center": "CenterAlign"}.get(o.get("valign"), "TopAlign")))
        files[f"Spreads/Spread_{sp}.xml"] = (
            HDR + f'<idPkg:Spread {NS} DOMVersion="{DOM}">'
            f'<Spread Self="{sp}" PageCount="{len(grp)}" BindingLocation="{0 if gi == 0 else 1}" AllowPageShuffle="true" '
            f'ItemTransform="1 0 0 1 0 0" ShowMasterItems="true" FlattenerOverride="Default">{"".join(parts)}</Spread></idPkg:Spread>')
        spread_files.append(f"Spreads/Spread_{sp}.xml")

    files["Resources/Styles.xml"] = styles_xml(doc)
    files["Resources/Graphic.xml"] = graphic_xml(doc)
    files["Resources/Fonts.xml"] = fonts_xml(doc)
    files["Resources/Preferences.xml"] = preferences_xml(doc, npages)
    files["XML/BackingStory.xml"] = (
        HDR + f'<idPkg:BackingStory {NS} DOMVersion="{DOM}"><XmlStory Self="u_bs" AppliedTOCStyle="n" TrackChanges="false" '
        'StoryTitle="$ID/" AppliedNamedGrid="n"><ParagraphStyleRange AppliedParagraphStyle="ParagraphStyle/$ID/NormalParagraphStyle">'
        f'<CharacterStyleRange AppliedCharacterStyle="{NOCS}"/></ParagraphStyleRange></XmlStory></idPkg:BackingStory>')
    files["META-INF/container.xml"] = (
        HDR + '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<rootfiles><rootfile full-path="designmap.xml" media-type="text/xml"/></rootfiles></container>')
    all_st = sids + folio_stories
    files["designmap.xml"] = (
        HDR + f'<?aid style="50" type="document" readerVersion="6.0" featureSet="257" product="{DOM}(0)" ?>\n'
        f'<Document {NS} DOMVersion="{DOM}" Self="d" StoryList="{" ".join(all_st)}" ZeroPoint="0 0" ActiveLayer="u_layer" '
        'CMYKProfile="Coated FOGRA39 (ISO 12647-2:2004)" RGBProfile="sRGB IEC61966-2.1" SolidColorIntent="UseColorSettings" '
        'AfterBlendingIntent="UseColorSettings" DefaultImageIntent="UseColorSettings" RGBPolicy="PreserveEmbeddedProfiles" '
        'CMYKPolicy="CombinationOfPreserveAndSafeCmyk" AccurateLABSpots="false">'
        '<idPkg:Graphic src="Resources/Graphic.xml"/><idPkg:Fonts src="Resources/Fonts.xml"/>'
        '<NumberingList Self="NumberingList/$ID/[Default]" Name="$ID/[Default]" ContinueNumbersAcrossStories="false" ContinueNumbersAcrossDocuments="false"/>'
        '<idPkg:Styles src="Resources/Styles.xml"/><idPkg:Preferences src="Resources/Preferences.xml"/>'
        '<Layer Self="u_layer" Name="Text" Visible="true" Locked="false" IgnoreWrap="false" ShowGuides="true" LockGuides="false" '
        'UI="true" Expendable="true" Printable="true"><Properties><LayerColor type="enumeration">LightBlue</LayerColor></Properties></Layer>'
        f'<Section Self="u_sec" Length="{npages}" Name="" ContinueNumbering="true" IncludeSectionPrefix="false" '
        'PageNumberStyle="Arabic" PageStart="u_pg01" SectionPrefix="" Marker=""/>'
        '<idPkg:MasterSpread src="MasterSpreads/MasterSpread_u_master.xml"/>'
        + "".join(f'<idPkg:Spread src="{f}"/>' for f in spread_files)
        + '<idPkg:BackingStory src="XML/BackingStory.xml"/>'
        + "".join(f'<idPkg:Story src="Stories/Story_{s}.xml"/>' for s in all_st)
        + '</Document>')

    out_path = Path(out_path)
    with zipfile.ZipFile(out_path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.adobe.indesign-idml-package", compress_type=zipfile.ZIP_STORED)
        for name, data in files.items():
            z.writestr(name, data.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)

    lines = [f"Pages: {npages}, stories: {len(stories)}", ""]
    lines += [f"  p. {p + 1:2d}: {stories[s]['name']}" for p, s in enumerate(plan)]
    langs = sorted({st["opts"].get("lang", doc.lang).lower() for st in stories})
    lines += ["", "Languages: " + ", ".join(
        f"{lg} ({typography.load(lg).indesign_language}{'' if doc.pack(lg) else ', no typography rules'})" for lg in langs)]
    if doc.warnings:
        lines += ["", "Style warnings:"] + [f"  {w}" for w in doc.warnings]
    lines += ["", "Typography leftovers:"]
    notes = []
    for st in stories:
        typo = doc.pack(st["opts"].get("lang"))
        if not typo:
            continue
        for key, text, n in st["paras"]:
            plain = "".join(t for _, t in build_runs(text, doc, typo))
            notes += [f"  line {n}: {x}" for x in typo.leftovers(plain)]
    lines += notes or ["  none"]
    report = out_path.with_name(out_path.stem + "_report.txt")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\n→ {out_path}\n→ {report}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("text")
    ap.add_argument("styles")
    ap.add_argument("-o", "--out")
    ap.add_argument("--lang", help="language pack code; overrides document.language in the styles file")
    a = ap.parse_args()
    build(a.text, a.styles, a.out or Path(a.text).with_suffix(".idml"), a.lang)
