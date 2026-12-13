# from pypdf import PdfReader

# def get_pdf_metadata(file_path):

#     pdf_reader = PdfReader(file_path)
#     metadata = pdf_reader.metadata
#     print("PDF Metadata:")
#     for key, value in metadata.items():
#         print(f"{key}: {value}")
#     return metadata
    
# get_pdf_metadata("C:\\Project\\V_T_T\\docs\\_OceanofPDF.com_AI_Engineering_Building_Applications_-_Chip_Huyen.pdf")

from sentence_transformers import SentenceTransformer

model = SentenceTransformer("all-MiniLM-L6-v2")

text = "The broadband plan provides 100 Mbps speed."

embedding = model.encode(text)

print(embedding)
print(len(embedding))