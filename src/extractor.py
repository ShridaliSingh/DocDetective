import os
import docx
import pptx
import pymupdf

def extract(path) -> str:
    _ , ext = os.path.splitext(path)

    if ext not in ['.pptx', '.docx', '.txt', '.pdf']:
        return "The uploaded file is not supported." 
    
    raw_text = ""
    if ext == ".txt":
        with open(path , "r", encoding="utf-8") as file:
            return file.read()
        
    elif ext == ".pptx":
        ppt = pptx.Presentation(path) #list of slides with shapes
        for slide in ppt.slides:
            for shape in slide.shapes:
                txt = ""
                if shape.has_text_frame:
                    txt = shape.text_frame.text
                    raw_text += "\n" + txt
                elif shape.has_table:
                    tab = shape.table.rows
                    for r in tab:
                        cells = r.cells
                        for cell in cells:
                            if cell.has_text_frame:
                                txt = cell.text_frame.text
                                raw_text += "\n" + txt
        return raw_text
                
    elif ext == ".docx":
        doc = docx.Document(path)
        para = doc.paragraphs #list of all paras in doc
        tab = doc.tables #list of tables
        for p in para:
            if p.text:
                raw_text += "\n" + p.text
        for t in tab:
            rows = t.rows
            for r in rows:
                cells = r.cells
                for c in cells:
                    cpara = c.paragraphs
                    for cp in cpara:
                        if cp.text:
                            txt = cp.text
                            raw_text += "\n" + txt
        return raw_text

    elif ext == ".pdf":
        pdf = pymupdf.open(path) #a pdf object with pages which has text
        for page in pdf:
            if page.get_text():
                raw_text += "\n" + page.get_text()
        return raw_text
            






