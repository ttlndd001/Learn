import time

import pandas as pd
import requests
import json

API_KEY = 'AIzaSyDzCA72-thcIhfAY6CnwcB5ACwlJNWfr2A'
URL = 'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key=' + API_KEY


# ==== Hàm dịch câu ====
def translate_with_gemini(text):
    headers = {
        'Content-Type': 'application/json'
    }

    data = {
        "contents": [
            {
                "parts": [
                    {
                        "text": f"Dịch câu sau sang tiếng Việt: {text}"
                    }
                ]
            }
        ]
    }

    response = requests.post(URL, headers=headers, json=data)

    if response.status_code == 200:
        try:
            return response.json()['candidates'][0]['content']['parts'][0]['text']
        except (KeyError, IndexError):
            return "Lỗi xử lý phản hồi"
    else:
        return f"Lỗi HTTP: {response.status_code}"


# Bước 1: Đọc file TSV
df = pd.read_csv("idiom_examples_split.tsv", sep="\t")

# Bước 2: Tạo chuỗi "<id>. <sentence>"
lines = df.apply(lambda row: f"{row['ID']}. {row['sentence']}", axis=1)

# Bước 3: Nối tất cả dòng lại bằng dấu chấm
combined_text = ".".join(lines)
translated = translate_with_gemini(combined_text)
with open("abc_translated.txt", "w", encoding="utf-8") as outfile:
    outfile.write(translated + "\n")
print(f"Đã dịch: ")

print("✅ Đã hoàn tất dịch file.")