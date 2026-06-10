import os
from io import BytesIO
from fpdf import FPDF


def _find_chinese_font():
    for path in [
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\msyh.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
    ]:
        if os.path.isfile(path):
            return path
    return None


def export_certificate_pdf(volunteer_name, volunteer_no, total_hours, activity_name=""):
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    font_path = _find_chinese_font()
    font = "CN" if font_path else "Helvetica"
    if font_path:
        pdf.add_font("CN", "", font_path)
    pdf.add_page()
    pdf.set_font(font, "", 22)
    pdf.cell(0, 20, "志愿者服务电子证书", ln=True, align="C")
    pdf.ln(10)
    pdf.set_font(font, "", 14)
    pdf.multi_cell(0, 10, f"兹证明志愿者 {volunteer_name}（编号：{volunteer_no}）")
    if activity_name:
        pdf.multi_cell(0, 10, f"参与「{activity_name}」志愿服务，")
    pdf.multi_cell(0, 10, f"累计服务时长 {total_hours} 小时。")
    pdf.ln(20)
    pdf.set_font(font, "", 12)
    pdf.cell(0, 10, "志愿者服务管理系统", ln=True, align="R")
    buf = BytesIO()
    pdf.output(buf)
    return buf.getvalue()
