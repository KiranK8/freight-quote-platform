"""Quote documents: PDF (WeasyPrint) and Excel (openpyxl), German and English (phase 11,
decision 120).

data.py     everything a document shows, read once from the database (the same numbers
            the quote page shows: amounts as stored, never recalculated)
pdf.py      HTML template quote.html.j2 + quote.css -> PDF (WeasyPrint, only in the API
            container: it needs the Pango text libraries of Linux)
xlsx.py     the same quote as an Excel workbook with formulas (Amount = Rate x Quantity,
            subtotal, VAT, total) and a hidden _meta sheet (quote number, version, hash)
store.py    generated on the first download, kept below the quotes folder with path and
            SHA-256 in quote.quote_document; regenerated only for a new quote version
"""
