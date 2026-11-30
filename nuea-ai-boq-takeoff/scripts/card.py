"""The การ์ดบ้าน tab build_boq.py puts first: the whole house on one screen, every number a formula on another tab.

Four tiles (price, baht per m², floor area, the instalment check), the cost of each work category with a bar, and the
7 instalments as a strip. Made to be read in five seconds, and to be the picture people share.
"""

SHEET = "การ์ดบ้าน"
STAGE_SHORT = ["ฐานราก", "หลังคา", "ก่ออิฐ", "ฉาบ · ท่อ", "ฝ้า · กระเบื้อง", "สี · ประตู", "สุขภัณฑ์ · ไฟ"]
CREDIT = "ทำด้วย Skill BOQ ของช่อง nuea.ai · github.com/HaNorthRich/nuea-ai-boq-takeoff-skill"
BAR = 20   # bar length in characters at 100% (only █: ░ falls back to boxes in the system Thai fonts)


def bar(share):
    """A text bar that a spreadsheet formula draws, so it moves with the numbers."""
    return f'IF(ISNUMBER({share}),REPT("█",ROUND({share}*{BAR},0)),"")'


def ops(b, cmd, put, band, header_block, names, pay=True):
    """Append the card tab (b: build_boq's names; names: the four work category sheets, in order).
    pay=False: a BOQ built before the instalments (build_boq --no-instalments): no check tile, no strip."""
    from instalments import PAY
    ref = b.sheet_ref
    S, P = ref("สรุปราคา"), ref(PAY)
    cmd("home.insertSheet", name=SHEET, before=1)
    cmd("sheet.activate", sheet=SHEET)
    header_block("การ์ดบ้าน · บ้านหลังนี้ในหน้าเดียว", "G")   # H1 is the yellow "BOQ" tag
    put("H1", [["BOQ"]])
    cmd("home.fillColor", range="H1", color=b.YELLOW)
    cmd("home.fontColor", range="H1", color=b.INK)
    cmd("home.bold", range="H1", on=True)
    cmd("home.alignCenter", range="H1")

    # four tiles: label above, big number below
    tiles = [("ราคารวมทั้งสิ้น (บาท)", f"={S}!E22", b.MONEY), ("ราคาต่อตารางเมตร (บาท)", f"={S}!C25", "#,##0"),
             ("พื้นที่ใช้สอย (ตร.ม.)", f"={S}!C24", "#,##0.00"),
             ("ตรวจยอดแบ่งงวด", f'=IF(LEFT({P}!E6,1)="⚠","⚠ ดูแท็บแบ่งงวด",{P}!E6)', None) if pay   # short: the full reason is on แบ่งงวด
             else ("แบ่งงวด", "ยังไม่ได้แบ่งงวด", None)]
    for i, (label, formula, fmt) in enumerate(tiles):
        a, z = "ACEG"[i], "BDFH"[i]
        put(f"{a}5", [[label], [formula]])
        cmd("home.mergeAcross", range=f"{a}5:{z}6")
        cmd("home.fillColor", range=f"{a}5:{z}6", color=b.MINT)
        if fmt:
            cmd("home.numberFormat", range=f"{a}6", code=fmt)
    cmd("home.fontColor", range="A5:H5", color=b.MUTED)
    cmd("home.alignCenter", range="A5:H6")
    cmd("home.alignMiddle", range="A5:H6")
    cmd("home.fontSize", range="A6:H6", size=20)
    cmd("home.bold", range="A6:H6", on=True)
    cmd("home.fontSize", range="G6", size=13)
    cmd("home.rowHeight", rows="5:5", height=22)
    cmd("home.rowHeight", rows="6:6", height=40)

    # the cost of each category
    put("A8", [["ค่าก่อสร้างแยกหมวด", None, "บาท", None, "สัดส่วน", "", None, None]])
    band("A8:H8", b.INK)
    for i, name in enumerate(names):
        r = 9 + i
        put(f"A{r}", [[name, None, f"={S}!E{12 + i}", None, f"={S}!F{12 + i}", f"={bar(f'{S}!F{12 + i}')}"]])
        cmd("home.mergeAcross", range=f"C{r}:D{r}")
        cmd("home.mergeAcross", range=f"F{r}:H{r}")
    cmd("home.numberFormat", range="C9:C12", code=b.MONEY)
    cmd("home.numberFormat", range="E9:E12", code="0.0%")
    cmd("home.borders", range="A8:H12", preset="insideHorizontal", style="thin", color=b.GREY)
    cmd("home.rowHeight", rows="8:8", height=26)
    cmd("home.alignMiddle", range="A8:H19")
    cmd("home.rowHeight", rows="9:12", height=24)

    # the instalments as a strip: number, what is built, share of the work, the payment
    if pay:
        strip(b, cmd, put, band, P)
    detail = "สรุปราคา · แบ่งงวด · ตรวจก่อนจ่าย" if pay else "สรุปราคา และแท็บหมวดงาน"
    put("A22", [["อ่านยังไง: ทุกตัวเลขในหน้านี้เป็นสูตรที่ดึงจากแท็บอื่น แก้ราคาในแท็บหมวดงาน หน้านี้เปลี่ยนตามเอง"],
                [f"รายละเอียดอยู่ที่แท็บ {detail} · ตัวเลขเป็นค่าประมาณ ต้องให้วิศวกรหรือผู้ประมาณราคาตรวจก่อนใช้จริง"],
                [None], [CREDIT]])
    finish(b, cmd)


def strip(b, cmd, put, band, P):
    """The 7 instalments as a strip under the categories (rows 14–20)."""
    put("A14", [["แบ่งจ่าย 7 งวด ตามลำดับก่อสร้าง"]])
    band("A14:H14", b.INK)
    put("A15", [["งวด", *range(1, 8)], ["งาน", *STAGE_SHORT],
                ["% ของงาน", *[f"={P}!D{13 + i}" for i in range(7)]],
                ["จ่ายจริง (บาท)", *[f"={P}!H{13 + i}" for i in range(7)]],
                ["จ่ายสะสม", *[f"={P}!I{13 + i}" for i in range(7)]]])
    cmd("home.fillColor", range="B15:H15", color=b.YELLOW)
    cmd("home.bold", range="B15:H15", on=True)
    cmd("home.fontSize", range="B15:H15", size=14)
    cmd("home.alignCenter", range="B15:H19")
    cmd("home.wrapText", range="B16:H16", on=True)
    cmd("home.fontColor", range="A15:A19", color=b.MUTED)
    cmd("home.numberFormat", range="B17:H17", code="0.0%")
    cmd("home.numberFormat", range="B18:H18", code="#,##0")
    cmd("home.numberFormat", range="B19:H19", code="0%")
    cmd("home.bold", range="B18:H18", on=True)
    cmd("home.borders", range="A15:H19", preset="insideHorizontal", style="thin", color=b.GREY)
    cmd("home.rowHeight", rows="14:14", height=26)
    cmd("home.rowHeight", rows="15:15", height=30)
    cmd("home.rowHeight", rows="16:16", height=34)
    cmd("home.rowHeight", rows="17:19", height=24)
    put("A20", [[f'="เงินล่วงหน้า "&ROUND({P}!C7*100,1)&"% ตอนเซ็นสัญญา หักคืนในงวด 1 · เงินประกันผลงาน "'
                 f'&ROUND({P}!C8*100,1)&"% คืนเมื่อครบ "&{P}!C9&" เดือนหลังรับมอบ"']])
    cmd("home.fontColor", range="A20", color=b.MUTED)


def finish(b, cmd):
    """Fonts, widths and page setup of the card tab."""
    cmd("home.fontColor", range="A22:A25", color=b.MUTED)
    cmd("home.italic", range="A25", on=True)
    cmd("home.fontName", range="A1:H25", name=b.FONT)
    for cols, w in [("A:A", 18), ("B:H", 14)]:
        cmd("home.columnWidth", cols=cols, chars=w)
    cmd("view.gridlines", on=False)
    cmd("pageLayout.size", paper="A4")
    cmd("pageLayout.orientation", orientation="landscape")
    cmd("pageLayout.scaleToFit", width=1)
    cmd("sheet.tabColor", sheet=SHEET, color=b.YELLOW)
