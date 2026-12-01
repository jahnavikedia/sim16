"""build_docx.py -- editable Word versions of the two SIM16 reports (report tooling, not part of the C code)

Same content as the PDFs (build_reports.py): memory dumps from output/*.txt and
`./sim16 list`, diagrams rendered from the same SVGs, real Word tables, and a
footer page field in ##/## form.

    report/.venv/bin/python report/build_docx.py     (needs python-docx; run `make sim16 outputs` first)

Outputs: report/Assignment1_CPU_Design.docx, report/Assignment2_Program_Layout.docx
"""

import html
import os
import re
import subprocess
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_reports as br  # noqa: E402  (shared data, dumps and SVG diagrams)

NAVY = RGBColor(0x1F, 0x3B, 0x5C)
MONO = "Courier New"
IMG_DIR = os.path.join(br.BUILD, "img")
LINES_PER_PAGE = 71     # trace page budget, same grouping as the PDF (block lines + 2 each)


def plain(s):
    """HTML fragment from build_reports -> plain text."""
    s = re.sub(r"<br\s*/?>", "\n", s)
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def svg_to_png(svg, name):
    """Render one SVG diagram to a 2x PNG with headless Chrome."""
    os.makedirs(IMG_DIR, exist_ok=True)
    w, h = [float(v) for v in re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups()]
    svg = re.sub(r'style="width:[^"]*"', 'style="width:%dpx;height:%dpx"' % (w, h), svg, count=1)
    page = os.path.join(IMG_DIR, name + ".html")
    png = os.path.join(IMG_DIR, name + ".png")
    with open(page, "w") as f:
        f.write('<!doctype html><html><body style="margin:0;background:#fff">%s</body></html>' % svg)
    subprocess.run([br.CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--force-device-scale-factor=2", "--window-size=%d,%d" % (w, h),
                    "--screenshot=" + png, "file://" + page], capture_output=True, check=True)
    return png


def page_field(paragraph, instr):
    """Insert a Word field (PAGE / NUMPAGES) formatted with two digits."""
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), instr)
    run = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "01"
    run.append(t)
    fld.append(run)
    paragraph._p.append(fld)


def shade(cell_or_par, color):
    """Background colour for a table cell or a paragraph."""
    el = cell_or_par._tc.get_or_add_tcPr() if hasattr(cell_or_par, "_tc") else cell_or_par._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    el.append(shd)


class Doc:
    """A report as a Word document: pages, numbered figures and tables."""

    def __init__(self, title):
        self.title = title
        self.fig = 0
        self.tab = 0
        self.d = Document()
        self.first = True
        st = self.d.styles["Normal"]
        st.font.name = "Arial"
        st.font.size = Pt(10)
        sec = self.d.sections[0]
        sec.page_width, sec.page_height = Inches(8.5), Inches(11)
        sec.left_margin = sec.right_margin = Inches(0.7)
        sec.top_margin, sec.bottom_margin = Inches(0.6), Inches(0.6)
        sec.different_first_page_header_footer = True     # no header on the title page
        for footer in (sec.footer, sec.first_page_footer):
            p = footer.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            page_field(p, r'PAGE \# "00"')
            p.add_run("/")
            page_field(p, r'NUMPAGES \# "00"')
        hp = sec.header.paragraphs[0]
        hp.text = "SIM16 · %s\t\t%s" % (title, br.COURSE)
        for r in hp.runs:
            r.font.size = Pt(8)
            r.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    # ---- structure
    def new_page(self):
        if not self.first:
            self.d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        self.first = False

    def heading(self, text, sub=None):
        p = self.d.add_paragraph()
        r = p.add_run(plain(text))
        r.bold, r.font.size, r.font.color.rgb = True, Pt(15), NAVY
        p.paragraph_format.space_after = Pt(2)
        if sub:
            s = self.d.add_paragraph()
            sr = s.add_run(plain(sub))
            sr.font.size, sr.font.color.rgb = Pt(10), RGBColor(0x55, 0x55, 0x55)

    def caption(self, text, center=False):
        p = self.d.add_paragraph()
        r = p.add_run(plain(text))
        r.bold, r.font.size, r.font.color.rgb = True, Pt(9.5), NAVY
        p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(6), Pt(4)
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def figure_cap(self, caption):
        self.fig += 1
        self.caption("Figure %d: %s" % (self.fig, caption), center=True)

    def note(self, text):
        p = self.d.add_paragraph()
        r = p.add_run(plain(text))
        r.font.size, r.font.color.rgb = Pt(9.5), RGBColor(0x44, 0x44, 0x44)

    # ---- content
    def table(self, caption, header, rows, widths, mono_cols=(), size=9):
        """A numbered table; caption above. Cells are HTML fragments or text."""
        self.tab += 1
        self.caption("Table %d: %s" % (self.tab, caption))
        t = self.d.add_table(rows=1, cols=len(header))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, h in enumerate(header):
            c = t.rows[0].cells[i]
            c.text = ""
            r = c.paragraphs[0].add_run(h)
            r.bold, r.font.size = True, Pt(size)
            shade(c, "E8EEF5")
        for row in rows:
            cells = t.add_row().cells
            for i, val in enumerate(row):
                cells[i].text = ""
                lines = plain(val).split("\n")
                for k, line in enumerate(lines):
                    p = cells[i].paragraphs[0] if k == 0 else cells[i].add_paragraph()
                    r = p.add_run(line)
                    r.font.size = Pt(size)
                    if i in mono_cols:
                        r.font.name = MONO
                    if "<b>" in val:
                        r.bold = True
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Inches(w)
        self.d.add_paragraph().paragraph_format.space_after = Pt(2)

    def mono(self, lines, size=8):
        """A memory dump / listing: monospace, light grey, exact line height."""
        p = self.d.add_paragraph()
        shade(p, "F7F7F7")
        pf = p.paragraph_format
        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        pf.line_spacing = Pt(size * 1.12)
        pf.space_after = Pt(4)
        for k, line in enumerate(lines):
            r = p.add_run(line)
            r.font.name, r.font.size = MONO, Pt(size)
            if k < len(lines) - 1:
                r.add_break()

    def image(self, svg, name, width):
        p = self.d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(svg_to_png(svg, name), width=Inches(width))

    def save(self, name):
        path = os.path.join(br.ROOT, "report", name + ".docx")
        self.d.save(path)
        return path


# ---------------------------------------------------------------- shared pages

def title_page(doc, assignment, subtitle):
    doc.new_page()
    for _ in range(9):
        doc.d.add_paragraph()
    for text, size, bold, color in [(br.COURSE, 16, False, RGBColor(0x55, 0x55, 0x55)),
                                    ("Assignment: " + assignment, 28, True, NAVY),
                                    ("SIM16 — " + subtitle, 14, False, RGBColor(0x44, 0x44, 0x44)),
                                    ("", 12, False, None), ("", 12, False, None),
                                    ("TEAM", 11, False, RGBColor(0x77, 0x77, 0x77))] + \
                                   [(n, 20, True, None) for n in br.NAMES]:
        p = doc.d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(text)
        r.font.size, r.bold = Pt(size), bold
        if color is not None:
            r.font.color.rgb = color


def contributions_page(doc):
    doc.new_page()
    doc.heading("Team contributions")
    doc.table("Team member contributions", ["Member", "Code", "Report"],
              [("<b>%s</b>" % m, c, r) for m, c, r in br.CONTRIB], [1.0, 3.6, 2.5], size=10)
    doc.note("isa.h (the shared instruction-set definition) is the team's jointly agreed design.")


def run_page(doc, assignment):
    doc.new_page()
    doc.heading("How to compile and run", "Needs only a C compiler (gcc or clang). Windows: WSL or MinGW.")
    if assignment == 1:
        sees = "8! then 8², memory after every instruction; ends with Output: 40320 and Output: 64"
        rows = [("./sim16 factorial", "8! in assembly, memory after every instruction", "29 steps, Output: 40320"),
                ("./sim16 power", "8² (C → assembly), memory after every instruction", "20 steps, Output: 64"),
                ("./sim16 list factorial", "Assembly listing: address, machine code, source", "8 instructions, 2 data words"),
                ("./sim16 list power", "Assembly listing of the 8² program", "13 instructions, 3 data words"),
                ("./test_cpu", "Unit tests + golden runs", "0 failed")]
    else:
        sees = "load view, the 4 segments after each of the 5 recursive calls, final state; ends with Output: 120"
        rows = [("./sim16 recursive", "Load view, 4 segments after every recursive call, final view", "5 calls, 52 steps, Output: 120"),
                ("./sim16 list recursive", "Assembly listing: address, machine code, source", "19 instructions, 2 data words"),
                ("./test_cpu", "Unit tests + golden runs", "0 failed")]
    doc.table("How to compile and run", ["Step", "Action", "Command"],
              [("1", "Unzip, open a terminal in the folder", "cd sim16_assignment%d" % assignment),
               ("2", "Compile", "make"), ("3", "Run", "./sim16"), ("", "You will see", sees)],
              [0.5, 2.3, 4.3], mono_cols=(2,))
    doc.table("Other commands", ["Command", "Shows", "Expected result"], rows, [1.9, 3.2, 2.0], mono_cols=(0,))
    srcs = "src/text.c src/cpu.c src/loader.c src/assembler.c src/programs.c src/printer.c"
    doc.table("Compile without make", ["Command"],
              [("cc -std=c99 -Wall -o sim16 src/main.c " + srcs,),
               ("cc -std=c99 -Wall -o test_cpu tests/test_cpu.c " + srcs,)], [7.1], mono_cols=(0,), size=8)


def map_table(doc, rows, caption):
    doc.table(caption, ["C source", "SIM16 assembly", "Addr"], rows, [3.0, 3.2, 0.9], mono_cols=(0, 1, 2))


def trace_pages(doc, run_lines, title, short, listing, before=None):
    blocks, summary = br.chunks(run_lines)
    load, steps, final = blocks[0], blocks[1:-1], blocks[-1]
    if before:
        doc.new_page()
        doc.heading(title)
        before()
    doc.new_page()
    doc.heading(title)
    doc.tab += 1
    doc.caption("Table %d: Assembly listing (./sim16 list %s)" % (doc.tab, short[1]))
    doc.mono(listing, 8.5)
    doc.new_page()
    doc.heading(title)
    doc.mono(run_lines[:1] + load)
    doc.figure_cap("%s loaded into memory (step 0)" % short[0])
    groups, cur, used = [], [], 0
    for b in steps:
        if cur and used + len(b) + 2 > LINES_PER_PAGE:
            groups.append(cur)
            cur, used = [], 0
        cur.append(b)
        used += len(b) + 2
    groups.append(cur)
    for g in groups:
        doc.new_page()
        doc.heading(title)
        for b in g:
            doc.mono(b)
        doc.figure_cap("Execution trace, %s (steps %s–%s): memory after every instruction"
                       % (short[0], g[0][1].split()[1], g[-1][1].split()[1]))
    doc.new_page()
    doc.heading(title)
    doc.mono(final + ["", summary])
    doc.figure_cap("%s final state (after HALT)" % short[0])


# ---------------------------------------------------------------- the two reports

def build_a1():
    doc = Doc("Assignment 1: CPU Design")
    title_page(doc, "CPU Design", "a 16-bit CPU of our own design")
    contributions_page(doc)

    doc.new_page()
    doc.heading("CPU design", "16-bit words · 256-word memory · 8 registers · 24 instructions")
    doc.image(br.cpu_block_diagram(), "a1_block_diagram", 7.1)
    doc.figure_cap("SIM16 CPU block diagram")

    doc.new_page()
    doc.heading("Instruction encoding")
    doc.image(br.bit_layout(), "a1_bit_layout", 6.4)
    doc.figure_cap("Instruction word layout (one 16-bit word per instruction)")
    doc.table("Instruction encoding (all 24 instructions)",
              ["Op", "Mnemonic", "Fmt", "Syntax", "Meaning", "Example", "Hex"],
              [(r[0], "<b>%s</b>" % r[1], r[2], r[3], r[4], r[5], r[6])
               for r in br.ENCODING], [0.65, 0.75, 0.35, 1.45, 2.15, 1.2, 0.55], mono_cols=(3, 5, 6), size=7.5)

    doc.new_page()
    doc.heading("ISA summary")
    doc.table("Registers", ["Register", "Name", "Role"], [("<b>%s</b>" % a, b, c) for a, b, c in br.REGISTERS],
              [1.2, 0.9, 5.0], mono_cols=(1,))
    doc.table("Instruction formats", ["Fmt", "Shape", "Instructions"],
              [("N", "HALT", "HALT, NOP, RET"), ("R", "ADD rd, rs", "MOV, ADD, SUB, MUL, CMP"),
               ("I", "LDI rd, imm8", "LDI, LD, ST, ADDI, SUBI, CMPI"), ("M", "LDR rd, [rs+off5]", "LDR, STR"),
               ("J", "JMP addr8", "JMP, JZ, JNZ, JN, CALL"), ("S", "PUSH rd", "PUSH, POP, OUT")],
              [0.6, 2.4, 4.1], mono_cols=(1,))
    doc.image(br.memory_map(), "a1_memory_map", 4.6)
    doc.figure_cap("Memory map: the 4 segments")

    run_page(doc, 1)
    trace_pages(doc, br.read_output("factorial_trace.txt"), "Program 1: 8! written in assembly",
                ("8!", "factorial"), br.sim16_list("factorial"))

    def power_tables():
        map_table(doc, br.POWER_MAP, "power.c next to its SIM16 assembly")
        doc.table("Register mapping", ["C variable", "Register"],
                  [("r", "R0"), ("i", "R1"), ("exponent", "R2 (copy of global)"), ("base", "R3 (copy of global)")],
                  [1.5, 3.0], mono_cols=(0,))
    trace_pages(doc, br.read_output("power_trace.txt"), "Program 2: 8² written in C, translated to assembly",
                ("8²", "power"), br.sim16_list("power"), before=power_tables)
    return doc


def build_a2():
    doc = Doc("Assignment 2: Program Layout & Execution")
    title_page(doc, "Program Layout & Execution", "recursive factorial in four memory segments")
    contributions_page(doc)

    doc.new_page()
    doc.heading("Program layout", "Recursive factorial (fact(5) = 120) in SIM16 memory")
    doc.image(br.program_layout(), "a2_program_layout", 5.6)
    doc.figure_cap("Program layout in memory: TEXT, DATA, HEAP, STACK")

    doc.new_page()
    doc.heading("Stack frame and calling convention",
                "One argument on the stack, result in R0; CALL and RET build and remove the frame")
    doc.image(br.stack_frame(), "a2_stack_frame", 7.1)
    doc.figure_cap("Stack frame (3 words) with FP and SP; CALL and RET steps")

    doc.new_page()
    doc.heading("C to assembly")
    map_table(doc, br.RECURSIVE_MAP, "fact_recursive.c next to its SIM16 assembly")
    doc.note("Argument k is read from [FP+2]; R1 is reloaded after the recursive CALL (caller-saved).")

    blocks, summary = br.chunks(br.read_output("recursive_calls.txt"))
    load, calls, final = blocks[0], blocks[1:-1], blocks[-1]
    calls = [[l for l in v if not l.startswith("OUTPUT>")] for v in calls]     # I/O left out of memory views
    for v in calls:
        while v and v[-1] == "":
            v.pop()

    doc.new_page()
    doc.heading("Program loaded into memory")
    doc.mono(load, 8.5)
    doc.figure_cap("Program loaded into memory (step 0): the 4 segments, code decoded")
    for k, v in enumerate(calls, 1):
        t = v[1].strip()
        name, step = t.split(": ", 1)[1].split()[0], t.split()[-1]
        doc.new_page()
        doc.heading("Recursive call %d: %s" % (k, name))
        doc.mono(v, 8.5)
        doc.figure_cap("Memory after CALL #%d: %s (step %s)" % (k, name, step))
    doc.new_page()
    doc.heading("End of the program")
    doc.mono(final + ["", summary], 8.5)
    doc.figure_cap("Final state (after HALT): stack empty, result = 120")

    doc.new_page()
    doc.heading("Stack growth", "The stack right after each of the 5 recursive calls (taken from the views above)")
    doc.image(br.stack_growth([br.parse_stack(v) for v in calls]), "a2_stack_growth", 7.1)
    doc.figure_cap("Stack growth summary: fact(5) to fact(1)")

    run_page(doc, 2)
    return doc


if __name__ == "__main__":
    for build, name in [(build_a1, "Assignment1_CPU_Design"), (build_a2, "Assignment2_Program_Layout")]:
        doc = build()
        path = doc.save(name)
        print("%s: %d figures, %d tables" % (os.path.relpath(path, br.ROOT), doc.fig, doc.tab))
