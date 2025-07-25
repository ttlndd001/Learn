import pandas as pd

# Đọc file gốc
df = pd.read_csv("idioms_dataset.tsv", sep="\t")

# Danh sách chứa các câu đã tách
sentences_data = []

# Lặp qua từng dòng để tách các câu
for idx, row in df.iterrows():
    if pd.notna(row["Examples"]):
        examples = [s.strip() for s in row["Examples"].split("|") if s.strip()]
        for sentence in examples:
            sentences_data.append({"ID": idx, "sentence": sentence})

# Tạo DataFrame mới
df_sentences = pd.DataFrame(sentences_data)

# Xuất ra file tsv mới
df_sentences.to_csv("idiom_examples_split.tsv", sep="\t", index=False)
