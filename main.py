import csv
import shutil
from datetime import datetime, timedelta


import re

import pandas as pd
import json

from telebot import apihelper



import os
import random
import tempfile
from gtts import gTTS
from collections import defaultdict, deque
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from googletrans import Translator
import zipfile
import schedule
import time
import threading
#for handle_all_messages

translator = Translator()

# 🔑 BẬT middleware TRƯỚC KHI tạo bot
apihelper.ENABLE_MIDDLEWARE = True



ADMIN_KEY = os.getenv("ADMIN_API")  # thay bằng key bảo mật bạn muốn

ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID")   # ID admin nhận file

from flask import Flask, request
import telebot
import os

API_KEY =os.getenv("B_API")
bot = telebot.TeleBot(API_KEY)

public_url = "https://nguoiaydh.pythonanywhere.com"  # URL ngrok của bạn
bot.remove_webhook()
bot.set_webhook(url=f"{public_url}/{API_KEY}")

app = Flask(__name__)

# Example handler
@bot.message_handler(commands=['start'])
def start(message):
    bot.reply_to(message, "Bot đã sẵn sàng!")



# Dữ liệu người dùng
user_data = {}

#record score mode or not
score_record_state = True

upload_mode = {}  # Ghi nhớ người dùng đang chuẩn bị upload loại nào


# --- Global variables ---
dict_folder = "dict"
default_dict_file = "vocabulary.txt"

current_dicts = defaultdict(list)  # Key: user_id, Value: danh sách từ đang sử dụng
dict_names = {}  # Key: user_id, Value: tên tệp từ điển đang dùng (nếu có)

user_dicts = defaultdict(list)  # Temporary user dict storage
selected_user_dict = {}  # Track which user selected their own dict

# Bộ nhớ lưu tạm trạng thái kiểm tra
user_test_data_race = {}  # {user_id: {"index": int, "score": int, "questions": list}}

# Bộ nhớ tạm giữ trạng thái làm bài cho từng người dùng
user_sessions_race = {}

# Bổ sung danh sách lưu câu hỏi sai của mỗi người dùng
user_saved_questions = {}  # Dạng: {user_id: set([qid1, qid2, ...])}

#ghi lại user_id
recorded_user_ids = {}


#Test idiom
#
#
#

# Đường dẫn đến file idioms_dataset.tsv
IDIOM_FILE = "idioms_dataset.tsv"





# ====== GỬI TỰ ĐỘNG CUỐI NGÀY ======
def daily_job():
    export_all_data(ADMIN_CHAT_ID)

def run_schedule():
    schedule.every().day.at("23:59").do(daily_job)
    while True:
        schedule.run_pending()
        time.sleep(60)

threading.Thread(target=run_schedule, daemon=True).start()

# ====== HÀM XUẤT TẤT CẢ DỮ LIỆU ======
def export_all_data(chat_id):
    today_str = datetime.now().strftime("%Y-%m-%d")
    zip_filename = f"{today_str}_all_data.zip"

    with zipfile.ZipFile(zip_filename, 'w') as zipf:
        # 1. Danh sách user
        user_file = "recorded_user_ids.txt"
        with open(user_file, "w", encoding="utf-8") as f:
            for uid, username in recorded_user_ids.items():
                f.write(f"{uid}|{username}\n")
        zipf.write(user_file)
        os.remove(user_file)

        # 2. Stats JSON
        stats_data = {
            "idiom_stats": idiom_stats,
            "vocab_stats": vocab_stats,
            "race_stats": race_stats,
            "word_fill_stats": word_fill_stats
        }
        stats_file = "all_stats.json"
        with open(stats_file, "w", encoding="utf-8") as f:
            json.dump(stats_data, f, ensure_ascii=False, indent=2)
        zipf.write(stats_file)
        os.remove(stats_file)

        # 3. User dicts -> all_user_dicts.zip
        temp_user_dict_zip = "all_user_dicts.zip"
        with zipfile.ZipFile(temp_user_dict_zip, 'w') as dict_zip:
            for user_id, word_list in user_dicts.items():
                dict_file = f"user_dict_{user_id}.txt"
                with open(dict_file, "w", encoding="utf-8") as f:
                    for word, mean in word_list:
                        f.write(f"{word}|{mean}\n")
                dict_zip.write(dict_file)
                os.remove(dict_file)
        zipf.write(temp_user_dict_zip)
        os.remove(temp_user_dict_zip)

        # 4. Saved questions
        saved_q_file = "user_saved_questions.json"
        json_data = {str(k): list(v) for k, v in user_saved_questions.items()}
        with open(saved_q_file, "w", encoding="utf-8") as f:
            json.dump(json_data, f, ensure_ascii=False, indent=2)
        zipf.write(saved_q_file)
        os.remove(saved_q_file)

    # Gửi file zip
    with open(zip_filename, "rb") as f:
        bot.send_document(chat_id, f)
    os.remove(zip_filename)






# Xử lý lệnh /findidiom many word
@bot.message_handler(commands=["findidiom"])
def find_idiom(message):
    query = message.text[len("/findidiom"):].strip().lower()
    if not query:
        bot.reply_to(message, "❗ Hãy nhập cụm từ cần tìm idiom. Ví dụ: /findidiom many word")
        return

    results = []
    with open(IDIOM_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            idiom = row["Idiom"].strip()
            if query in idiom.lower():
                # Tách định nghĩa và ví dụ thành từng dòng
                definitions = "\n".join(f"- {item.strip()}" for item in row["Definition"].split("|"))
                examples = "\n".join(f"- {item.strip()}" for item in row["Examples"].split("|"))

                result_text = (
                    f"<b>🔍 Idiom:</b> <i>{idiom}</i>\n"
                    f"<b>📘 Meaning:</b>\n{definitions}\n"
                    f"<b>💬 Example:</b>\n{examples}"
                )
                results.append(result_text)

    if results:
        for result in results:
            bot.send_message(message.chat.id, result, parse_mode="HTML")
    else:
        bot.reply_to(message, "😕 Không tìm thấy idiom nào chứa cụm từ đó.")


# Tải dữ liệu idioms
IDIOMS = []
with open('idioms.tsv', encoding='utf-8') as f:
    reader = csv.DictReader(f, delimiter='\t')
    for row in reader:
        row['idiom_id'] = int(row['idiom_id'])
        IDIOMS.append(row)

# Trạng thái kiểm tra của từng user
user_state_idiom = {}

# Lệnh /testidiom hoặc /testidiom 20-30
@bot.message_handler(commands=['testidiom'])
def handle_testidiom_command_idiom(message):
    global score_record_state
    score_record_state = True

    user_id = message.from_user.id
    text = message.text.strip()

    # Lấy khoảng dòng nếu có
    if ' ' in text:
        try:
            range_part = text.split(' ')[1]
            start, end = map(int, range_part.split('-'))
            filtered = [r for r in IDIOMS if start <= r['idiom_id'] <= end]
        except:
            bot.reply_to(message, "❗ Cú pháp không hợp lệ. Dùng /testidiom hoặc /testidiom 20-30")
            return
    else:
        filtered = IDIOMS

    if not filtered:
        bot.reply_to(message, "❗ Không tìm thấy idiom nào trong khoảng.")
        return

    # Tạo phiên kiểm tra
    random.shuffle(filtered)
    user_state_idiom[user_id] = {
        'questions': filtered,
        'index': 0,
        'score': 0,
        'wrong': 0
    }

    send_question_idiom(message.chat.id, user_id)



def send_question_idiom(chat_id, user_id):
    state = user_state_idiom[user_id]
    if state['index'] >= len(state['questions']):
        total = state['score'] + state['wrong']
        rate = round(state['score'] / total * 100) if total > 0 else 0
        bot.send_message(chat_id, f"✅ Hoàn thành!\nĐúng: {state['score']}, Sai: {state['wrong']}, Tỷ lệ: {rate}%")
        del user_state_idiom[user_id]
        return

    q = state['questions'][state['index']]
    correct_idiom = q['Idiom']

    # Lấy 3 lựa chọn sai
    distractors = [item['Idiom'] for item in random.sample(
        [i for i in IDIOMS if i['Idiom'] != correct_idiom], 3)]
    options = distractors + [correct_idiom]
    random.shuffle(options)

    markup = InlineKeyboardMarkup()
    for opt in options:
        markup.add(InlineKeyboardButton(opt, callback_data=f"idiom_{user_id}_{opt}"))

    # Escape markdown trong câu hỏi
    question_text = (q['Question'])

    bot.send_message(chat_id,
                     f"<b>ID:</b> {(q['idiom_id'])}\n<b>Question:</b> {question_text}",
                     parse_mode="HTML",
                     reply_markup=markup)


# Tạo dict toàn cục lưu thống kê
idiom_stats = {}
vocab_stats = {}
race_stats = {}
word_fill_stats = {}


def show_any_stats(test_type, test_stats, message):
    args = message.text.split()
    days = int(args[1]) if len(args) > 1 and args[1].isdigit() else 7  # Mặc định 7 ngày

    user_id = message.from_user.id
    today = datetime.now()

    lines = []
    lines.append(f"📊 Thống kê {test_type} {days} ngày gần nhất:")

    if user_id not in test_stats:
        lines.append("⚠️ Bạn chưa có thống kê nào.")
        return "<pre>" + "\n".join(lines) + "</pre>"

    stats = test_stats[user_id]
    found = False
    sum_correct = 0
    sum_wrong = 0

    for i in range(days):
        day = (today - timedelta(days=i)).strftime('%Y-%m-%d')
        if day in stats:
            correct = stats[day]['correct']
            wrong = stats[day]['wrong']
            total = correct + wrong
            rate = round(correct / total * 100) if total else 0

            sum_correct += correct
            sum_wrong += wrong

            line = f"📅 {day} :✅{str(correct).rjust(6)}|❌{str(wrong).rjust(6)}|🎯{str(rate).rjust(2)}%"
            lines.append(line)
            found = True

    if not found:
        lines.append("❌ Không có dữ liệu.")
    else:
        sum_total = sum_correct + sum_wrong
        sum_rate = round(sum_correct / sum_total * 100) if sum_total else 0
        lines.append(
            f"🏆Tổng {str(days).rjust(2)} ngày:✅{str(sum_correct).rjust(6)}|❌{str(sum_wrong).rjust(6)}|🎯{str(sum_rate).rjust(2)}%")

    return "<pre>" + "\n".join(lines) + "</pre>"


@bot.message_handler(commands=['statsidiom'])
def show_idiom_stats(message):
    msg=show_any_stats("Test idioms",idiom_stats, message)
    bot.reply_to(message, msg, parse_mode="HTML")
@bot.message_handler(commands=['statsrace'])
def show_race_stats(message):
    msg=show_any_stats("Test RACE", race_stats, message)
    bot.reply_to(message, msg, parse_mode="HTML")
@bot.message_handler(commands=['statsvocab'])
def show_vocab_stats(message):
    msg=show_any_stats("Test vocabulary", vocab_stats, message)
    bot.reply_to(message, msg, parse_mode="HTML")
@bot.message_handler(commands=['statswordfill'])
def show_word_fill_stats(message):
    msg=show_any_stats("Word fill", word_fill_stats, message)
    bot.reply_to(message, msg, parse_mode="HTML")
@bot.message_handler(commands=['statsall'])
def show_all_stats(message):
    msg=show_any_stats("Test vocabulary", vocab_stats, message)
    msg += "\n____________________\n"
    msg +=show_any_stats("Word fill", word_fill_stats, message)
    msg += "\n____________________\n"
    msg+=show_any_stats("Test RACE", race_stats, message)
    msg += "\n____________________\n"
    msg+=show_any_stats("Test idioms",idiom_stats, message)
    bot.reply_to(message, msg, parse_mode="HTML")

# Xử lý khi người dùng chọn đáp án
@bot.callback_query_handler(func=lambda call: call.data.startswith("idiom_"))
def handle_answer_callback_idiom(call):
    _, user_id_str, chosen = call.data.split('_', 2)
    user_id = int(user_id_str)

    if call.from_user.id != user_id or user_id not in user_state_idiom:
        bot.answer_callback_query(call.id, "⛔ Đây không phải phiên test của bạn!")
        return

    state = user_state_idiom[user_id]
    q = state['questions'][state['index']]
    correct = q['Idiom']

    result = "✅ Đúng!" if chosen == correct else "❌ Sai!"
    if chosen == correct:
        state['score'] += 1
    else:
        state['wrong'] += 1

    # Ghi lại thống kê theo ngày
    today = datetime.now().strftime('%Y-%m-%d')
    if user_id not in idiom_stats:
        idiom_stats[user_id] = {}
    if today not in idiom_stats[user_id]:
        idiom_stats[user_id][today] = {'correct': 0, 'wrong': 0}

    is_correct = chosen == correct
    if is_correct:
        idiom_stats[user_id][today]['correct'] += 1
    else:
        idiom_stats[user_id][today]['wrong'] += 1

    total = state['score'] + state['wrong']
    rate = round(state['score'] / total * 100) if total > 0 else 0

    # Tách định nghĩa thành từng dòng bắt đầu bằng "- "
    definition_lines = '\n'.join(f"- {line.strip()}" for line in q['Definition'].split('|') if line.strip())

    reply = (
        f"{result}\n"
        f"<b>Right Answer:</b> {(correct)}\n"
        f"<b>Your Answer:</b> {(chosen)}\n"
        f"<b>Example:</b> {(q['Examples'])}\n"
        f"<b>Meaning:</b>\n{definition_lines}\n\n"
        f"🎯 Đúng: {state['score']} | ❌ Sai: {state['wrong']} | Tỷ lệ: {rate}%"
    )

    bot.edit_message_reply_markup(chat_id=call.message.chat.id,
                                  message_id=call.message.message_id,
                                  reply_markup=None)
    bot.send_message(call.message.chat.id, reply, parse_mode="HTML")

    state['index'] += 1
    send_question_idiom(call.message.chat.id, user_id)

#
#
#




# 🧠 MIDDLEWARE: xử lý trước khi đi vào bất kỳ handler nào
@bot.middleware_handler(update_types=['message'])
def log_user_id(bot_instance, message):
    user_id = message.from_user.id
    username = message.from_user.username or "(no username)"

    if user_id not in recorded_user_ids:
        recorded_user_ids[user_id] = username
        print(f"📥 Ghi nhận user mới: {user_id} ({username})")




# đây là các lệnh quản trị 0 1 2
#
#
#
@bot.message_handler(commands=['noti'])
def handle_noti(message):
    user_id = message.from_user.id
    args = message.text.split(" ", 3)  # tách thành tối đa 4 phần

    if len(args) < 3:
        bot.reply_to(message, "❗ Cú pháp không hợp lệ. Dạng đúng: /noti <key> <mode> [message]")
        return

    input_key, mode = args[1], args[2]

    if input_key != ADMIN_KEY:
        bot.reply_to(message, "❌ Sai key bảo mật.")
        return

    #send mess to all user
    if mode == "0":
        if len(args) < 4:
            bot.reply_to(message, "❗ Thiếu nội dung tin nhắn để gửi.")
            return
        text_to_send = args[3]
        success = 0
        for user_id in recorded_user_ids:
            try:
                bot.send_message(user_id, text_to_send)
                success += 1
            except Exception as e:
                print(f"Không gửi được đến {user_id}: {e}")
        bot.reply_to(message, f"✅ Đã gửi tin nhắn đến {success} người dùng.")

    if mode == "00":
        try:
            export_all_data(message.chat.id)
            bot.reply_to(message, "✅ Đã xuất và gửi file dữ liệu tổng hợp.")
        except Exception as e:
            bot.reply_to(message, f"❌ Lỗi khi xuất dữ liệu: {e}")
        return

    elif mode == "01":
        bot.reply_to(message,
                     "📥 Hãy gửi file zip chứa dữ liệu tổng")
        upload_mode[user_id] = "all_data"

    #download list user
    elif mode == "1":
        if not recorded_user_ids:
            print("hâhhaa")
            bot.reply_to(message, "⚠️ Chưa có người dùng nào được ghi nhận.")
            return
        file_path = "recorded_user_ids.txt"
        with open(file_path, "w", encoding="utf-8") as f:
            for user_id, username in recorded_user_ids.items():
                f.write(f"{user_id}|{username}\n")
        with open(file_path, "rb") as f:
            bot.send_document(message.chat.id, f)
        bot.reply_to(message, "📄 File danh sách người dùng đã được gửi.")
        os.remove(file_path)



    #send all user dict to them, and for requester send all
    elif mode == "2":

        sent_users = []  # Danh sách UID đã gửi thành công

        zip_filename = "all_user_dicts.zip"

        with zipfile.ZipFile(zip_filename, 'w') as zipf:
            for user_id, word_list in user_dicts.items():
                try:
                    filename = f"user_dict_{user_id}.txt"
                    with open(filename, "w", encoding="utf-8") as f:
                        for word, mean in word_list:
                            f.write(f"{word}|{mean}\n")

                    zipf.write(filename)  # Thêm vào file zip
                    with open(filename, "rb") as f:
                        bot.send_document(user_id, f)
                    os.remove(filename)
                    sent_users.append(str(user_id))
                except Exception as e:
                    print(f"Không gửi được file cho {user_id}: {e}")
        # Gửi file zip cho người gửi yêu cầu
        try:
            with open(zip_filename, "rb") as f:
                bot.send_document(message.chat.id, f)
            os.remove(zip_filename)
        except Exception as e:
            print(f"❌ Không thể gửi file ZIP: {e}")

    # export all stats as JSON
    elif mode == "3":
        try:
            stats_data = {
                "idiom_stats": idiom_stats,
                "vocab_stats": vocab_stats,
                "race_stats": race_stats,
                "word_fill_stats": word_fill_stats
            }

            json_file = "all_stats.json"
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump(stats_data, f, ensure_ascii=False, indent=2)

            with open(json_file, "rb") as f:
                bot.send_document(message.chat.id, f)
            os.remove(json_file)

        except Exception as e:
            bot.reply_to(message, f"❌ Lỗi khi xuất dữ liệu: {e}")
    elif mode == "4":
        try:
            json_data = {str(k): list(v) for k, v in user_saved_questions.items()}
            json_file = "user_saved_questions.json"
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump(json_data, f, ensure_ascii=False, indent=2)

            with open(json_file, "rb") as f:
                bot.send_document(message.chat.id, f)
            os.remove(json_file)

        except Exception as e:
            bot.reply_to(message, f"❌ Lỗi khi xuất dữ liệu saved question: {e}")

    elif mode == "5":
        bot.reply_to(message, "📥 Hãy gửi file JSON chứa dữ liệu thống kê (idiom, vocab, race, word_fill).")
        upload_mode[user_id] = "stats"
    elif mode == "6":
        bot.reply_to(message, "📥 Hãy gửi file txt chứa dữ liệu người dùng ID|Username")
        upload_mode[user_id] = "users"
    elif mode == "7":
        bot.reply_to(message,
                     "📥 Hãy gửi file .zip chứa các từ điển người dùng (mỗi file tên dạng user_dict_<user_id>.txt).")
        upload_mode[user_id] = "user_dicts_zip"
    elif mode == "8":
        bot.reply_to(message,
                     "📥 Hãy gửi file JSON chứa dữ liệu các câu hỏi đã lưu của tất cả người dùng (user_id,question_id).")
        upload_mode[user_id] = "user_saved_questions"
    else:
        bot.reply_to(message, "❗ Mã lệnh không hợp lệ. Dùng 0 (gửi tin nhắn), 1 (xem user_id), 2 (gửi file dict), 3 (export all stats JSON, 4 (upload stats file, 5 (upload user file), 6 (upload user dictionary.")



def load_race_files_race(level_folder_race):
    """
    Tải danh sách các file .txt trong thư mục chỉ định và xáo trộn ngẫu nhiên.
    :param level_folder_race: 'high' hoặc 'middle'
    :return: Danh sách đường dẫn đầy đủ đến các file JSON
    """
    folder_path_race = os.path.join("RACE", level_folder_race)
    all_files_race = [os.path.join(folder_path_race, f) for f in os.listdir(folder_path_race) if f.endswith(".txt")]
    random.shuffle(all_files_race)
    return all_files_race

def get_current_question_race(session_race):
    """
    Trích xuất câu hỏi và các lựa chọn hiện tại từ session người dùng.
    :param session_race: dict trạng thái người dùng
    :return: Tuple (câu hỏi, danh sách lựa chọn)
    """
    file_data_race = session_race["current_file_data_race"]
    index_race = session_race["question_index_race"]
    question_race = file_data_race["questions"][index_race]
    options_race = file_data_race["options"][index_race]
    return question_race, options_race

def load_next_file_race(session_race):
    """
    Tải file tiếp theo từ hàng đợi file của session.
    :param session_race: dict trạng thái người dùng
    :return: True nếu có file mới, False nếu hết file
    """
    if not session_race["file_queue_race"]:
        return False

    filepath_race = session_race["file_queue_race"].pop()
    with open(filepath_race, "r", encoding="utf-8") as f_race:
        data_race = json.load(f_race)

    session_race["current_file_data_race"] = data_race
    session_race["question_index_race"] = 0
    return True

def send_next_question_race(chat_id_race, session_race):
    """
    Gửi câu hỏi tiếp theo tới người dùng.
    :param chat_id_race: ID cuộc trò chuyện Telegram
    :param session_race: dict trạng thái người dùng
    """
    index_race = session_race["question_index_race"]
    file_data_race = session_race["current_file_data_race"]

    # Nếu hết câu hỏi trong file, chuyển sang file tiếp theo
    if index_race >= len(file_data_race["questions"]):
        if not load_next_file_race(session_race):
            bot.send_message(chat_id_race, "🎉 Đã hoàn thành tất cả các câu hỏi.")
            return

        file_data_race = session_race["current_file_data_race"]
        index_race = 0
        bot.send_message(chat_id_race, f"📄 Bắt đầu đoạn mới:\n\n{file_data_race['article']}")

    # Gửi câu hỏi và lựa chọn
    question_race, options_race = get_current_question_race(session_race)
    reply_markup_race = ReplyKeyboardMarkup(one_time_keyboard=True, resize_keyboard=True)
    for opt_race in options_race:
        reply_markup_race.add(KeyboardButton(opt_race))

    bot.send_message(chat_id_race, f"\n❓ Câu hỏi {index_race + 1}:\n{question_race}", reply_markup=reply_markup_race)

@bot.message_handler(commands=['testrace'])
def handle_testrace_race(message_race):
    """
    Bắt đầu làm bài test RACE:
    - /testrace         → chọn ngẫu nhiên high/middle
    - /testrace 0 hoặc 1 → chọn cụ thể middle hoặc high
    """
    global score_record_state
    score_record_state = True

    args_race = message_race.text.split()
    chat_id_race = message_race.chat.id

    if len(args_race) == 2 and args_race[1] in ("0", "1"):
        level_race = "high" if args_race[1] == "1" else "middle"
    else:
        level_race = random.choice(["high", "middle"])

    file_list_race = load_race_files_race(level_race)

    # Tạo phiên session mới cho người dùng
    user_sessions_race[chat_id_race] = {
        "level_race": level_race,
        "file_queue_race": file_list_race,
        "current_file_data_race": None,
        "question_index_race": 0,
        "correct_race": 0,
        "wrong_race": 0
    }

    session_race = user_sessions_race[chat_id_race]

    if not load_next_file_race(session_race):
        bot.send_message(chat_id_race, "⚠️ Không có file nào trong thư mục.")
        return

    bot.send_message(chat_id_race, f"📖 Bắt đầu test RACE ({level_race}):\n\n{session_race['current_file_data_race']['article']}")
    send_next_question_race(chat_id_race, session_race)
@bot.message_handler(func=lambda m_race: m_race.chat.id in user_sessions_race and not m_race.text.startswith('/'))
def handle_answer_race(message_race):
    user_id = message_race.from_user.id
    chat_id_race = message_race.chat.id
    session_race = user_sessions_race[chat_id_race]
    index_race = session_race["question_index_race"]
    file_data_race = session_race["current_file_data_race"]

    correct_letter_race = file_data_race["answers"][index_race]
    options_race = file_data_race["options"][index_race]
    correct_answer_race = options_race[ord(correct_letter_race) - ord('A')]

    user_answer_race = message_race.text.strip()

    # Ghi lại thống kê theo ngày
    today = datetime.now().strftime('%Y-%m-%d')
    if user_id not in race_stats:
        race_stats[user_id] = {}
    if today not in race_stats[user_id]:
        race_stats[user_id][today] = {'correct': 0, 'wrong': 0}

    if user_answer_race == correct_answer_race:
        race_stats[user_id][today]['correct'] += 1
    else:
        race_stats[user_id][today]['wrong'] += 1

    if user_answer_race == correct_answer_race:
        session_race["correct_race"] += 1
        feedback_race = "✅ Chính xác!"
    else:
        session_race["wrong_race"] += 1
        feedback_race = f"❌ Sai rồi. Đáp án đúng là: {correct_answer_race}"

    total_race = session_race["correct_race"] + session_race["wrong_race"]
    accuracy_race = (session_race["correct_race"] / total_race) * 100 if total_race > 0 else 0

    feedback_race += f"\n🎯 Đúng: {session_race['correct_race']} | Sai: {session_race['wrong_race']} | Tỷ lệ: {accuracy_race:.1f}%"
    bot.send_message(chat_id_race, feedback_race)

    session_race["question_index_race"] += 1
    send_next_question_race(chat_id_race, session_race)


#Tính năng chung
#
#
#
#


@bot.message_handler(commands=['cleardict'])
def cleardict_command(message):
    """
    Xử lý lệnh /cleardict để xóa dữ liệu từ điển của người dùng khỏi biến user_dicts.
    """
    user_id = message.from_user.id
    if user_id in user_dicts:
        user_dicts[user_id].clear()  # Xóa danh sách từ của người dùng
        bot.reply_to(message, "✅ Từ điển của bạn đã được xóa.")
    else:
        bot.reply_to(message, "📭 Bạn chưa có dữ liệu từ điển nào để xóa.")

@bot.message_handler(commands=['upload'])
def upload_dict_command_race(message):
    """
    Lệnh /upload: Hướng dẫn người dùng gửi file từ điển cá nhân.
    """
    user_id = message.from_user.id
    upload_mode[user_id] = "dict"

    bot.reply_to(message, "📥 Hãy gửi file .txt chứa bộ từ điển của bạn.\n"
                          "Mỗi dòng phải có dạng: `từ|nghĩa`\n"
                          "Ví dụ:\n"
                          "apple|quả táo\n"
                          "run|chạy")


# Thư mục lưu trữ file người dùng
UPLOAD_FOLDER_race = 'user_uploads_race'
os.makedirs(UPLOAD_FOLDER_race, exist_ok=True)

# Lưu đường dẫn file người dùng
user_file_path = {}

#lưu tạm cho nút có không
temp_uploaded_dict = {}  # user_id: [(word, mean)]


def convert_outer_keys_to_int(d):
    """
    Chuyển key ngoài cùng của dict từ string sang int (nếu có thể).
    """
    return {int(k): v for k, v in d.items()}



# ====== HÀM CẬP NHẬT DỮ LIỆU ======

def update_users_from_txt(file_path):
    global recorded_user_ids
    count = 0
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            if "|" in line:
                uid_str, username = line.strip().split("|", 1)
                try:
                    uid = int(uid_str)
                except ValueError:
                    uid = uid_str
                recorded_user_ids[uid] = username.strip()
                count += 1
    return count


def update_stats_from_json(file_path):
    global idiom_stats, vocab_stats, race_stats, word_fill_stats
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    idiom_stats = convert_outer_keys_to_int(data.get("idiom_stats", {}))
    vocab_stats = convert_outer_keys_to_int(data.get("vocab_stats", {}))
    race_stats = convert_outer_keys_to_int(data.get("race_stats", {}))
    word_fill_stats = convert_outer_keys_to_int(data.get("word_fill_stats", {}))
    #print(f"hehe {word_fill_stats} {datetime.now()}")
    return True


def update_user_dicts_from_zip(file_path):
    global user_dicts
    count = 0
    with zipfile.ZipFile(file_path, "r") as zipf:
        for filename in zipf.namelist():
            if filename.startswith("user_dict_") and filename.endswith(".txt"):
                uid_str = filename[len("user_dict_"):-len(".txt")]
                try:
                    uid = int(uid_str)
                except ValueError:
                    continue
                lines = zipf.read(filename).decode("utf-8").splitlines()
                word_list = []
                for line in lines:
                    if "|" in line:
                        word, mean = line.split("|", 1)
                        word_list.append((word.strip(), mean.strip()))
                if word_list:
                    user_dicts[uid] = word_list
                    count += 1
    return count


def update_saved_questions_from_json(file_path):
    global user_saved_questions
    with open(file_path, "r", encoding="utf-8") as f:
        json_data = json.load(f)
    user_saved_questions = {int(k): set(v) for k, v in json_data.items()}
    return True

# ====== HANDLER XỬ LÝ FILE ======

@bot.message_handler(content_types=['document'])
def handle_uploaded_file(message):
    user_id = message.from_user.id
    file_info = bot.get_file(message.document.file_id)
    mode = upload_mode.get(user_id)

    if not mode:
        bot.reply_to(message, "⚠️ Hãy dùng lệnh /upload trước khi gửi file.")
        return

    # Tải file tạm
    temp_filename = f"temp_{message.document.file_name}"
    with open(temp_filename, 'wb') as f:
        f.write(bot.download_file(file_info.file_path))

    try:
        if mode == "users":
            count = update_users_from_txt(temp_filename)
            bot.reply_to(message, f"✅ Đã cập nhật {count} người dùng.")

        elif mode == "stats":
            update_stats_from_json(temp_filename)
            bot.reply_to(message, "✅ Đã cập nhật thống kê thành công.")

        elif mode == "user_dicts_zip":
            count = update_user_dicts_from_zip(temp_filename)
            bot.reply_to(message, f"✅ Đã cập nhật {count} từ điển người dùng.")

        elif mode == "user_saved_questions":
            update_saved_questions_from_json(temp_filename)
            bot.reply_to(message, "✅ Đã cập nhật câu hỏi đã lưu.")

        elif mode == "all_data":
            with zipfile.ZipFile(temp_filename, "r") as zipf:
                extracted_dir = "temp_all_data"
                zipf.extractall(extracted_dir)

                missing_files = []
                count_users = count_dicts = 0

                # Cập nhật users
                users_file = os.path.join(extracted_dir, "recorded_user_ids.txt")
                if os.path.exists(users_file):
                    count_users = update_users_from_txt(users_file)
                else:
                    missing_files.append("recorded_user_ids.txt")

                # Cập nhật thống kê
                stats_file = os.path.join(extracted_dir, "all_stats.json")
                if os.path.exists(stats_file):
                    update_stats_from_json(stats_file)
                else:
                    missing_files.append("all_stats.json")

                # Cập nhật từ điển user
                dicts_zip_path = os.path.join(extracted_dir, "all_user_dicts.zip")
                if os.path.exists(dicts_zip_path):
                    count_dicts = update_user_dicts_from_zip(dicts_zip_path)
                else:
                    missing_files.append("all_user_dicts.zip")

                # Cập nhật câu hỏi đã lưu
                saved_q_file = os.path.join(extracted_dir, "user_saved_questions.json")
                if os.path.exists(saved_q_file):
                    update_saved_questions_from_json(saved_q_file)
                else:
                    missing_files.append("user_saved_questions.json")

            # Tạo thông báo kết quả
            result_msg = f"✅ Đã cập nhật dữ liệu:\n👤 {count_users} users\n📚 {count_dicts} từ điển\n📊 Thống kê + câu hỏi đã lưu."
            if missing_files:
                result_msg += "\n⚠️ Thiếu các file: " + ", ".join(missing_files)

            bot.reply_to(message, result_msg)


        else:
            bot.reply_to(message, "⚠️ Mode upload không hợp lệ.")

    except Exception as e:
        bot.reply_to(message, f"❌ Lỗi khi xử lý: {e}")
    finally:
        os.remove(temp_filename)
        if extracted_dir and os.path.exists(extracted_dir):
            shutil.rmtree(extracted_dir)  # Xoá thư mục tạm
        upload_mode.pop(user_id, None)

@bot.callback_query_handler(func=lambda call: call.data.startswith("merge_dict_"))
def handle_merge_dict_response(call):
    """
    Xử lý khi người dùng chọn Có hoặc Không sau khi upload file từ điển
    """
    user_id = call.from_user.id
    choice = call.data.split("_")[2]

    if user_id not in temp_uploaded_dict:
        bot.answer_callback_query(call.id, "❌ Không tìm thấy dữ liệu đã upload.")
        return

    if choice == "yes":
        uploaded = temp_uploaded_dict.pop(user_id)
        user_dicts[user_id].extend(uploaded)
        bot.edit_message_text(chat_id=call.message.chat.id,
                              message_id=call.message.message_id,
                              text=f"✅ Đã gộp {len(uploaded)} từ vào từ điển hiện tại.")
    else:
        temp_uploaded_dict.pop(user_id)
        bot.edit_message_text(chat_id=call.message.chat.id,
                              message_id=call.message.message_id,
                              text="❌ Đã bỏ qua việc gộp từ điển.")


@bot.message_handler(commands=['t'])
def translate_text(message):
    raw_text = message.text[3:].strip()

    if not raw_text:
        bot.reply_to(message, "❗ Hãy nhập nội dung cần dịch sau lệnh /t.\nVí dụ:\n/t good morning\nHow are you?")
        return

    # Tách thành từng dòng
    lines = raw_text.splitlines()
    translator = Translator()
    translated_lines = []

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Làm sạch dòng khỏi emoji hoặc ký tự không cần thiết
        cleaned_line = re.sub(r'[^\w\s\-\'\".,!?]', '', line, flags=re.UNICODE).strip()

        if not cleaned_line:
            continue

        try:
            result = translator.translate(cleaned_line, dest='vi')

            if result.src == 'vi':
                translated_lines.append(f"🟢 `{cleaned_line}` (Tiếng Việt)")
            else:
                translated_lines.append(f"🔤 `{cleaned_line}` → 📘 {result.text}")

        except Exception as e:
            translated_lines.append(f"⚠️ Lỗi dịch dòng: `{line}`")
            print("Lỗi dịch:", e)

    if translated_lines:
        response = "\n".join(translated_lines)
        bot.reply_to(message, response, parse_mode='Markdown')
    else:
        bot.reply_to(message, "⚠️ Không có dòng nào hợp lệ để dịch.")


#code của quizz test
#
#
#
#
# ✅ Tải dữ liệu khi khởi động bot
quiz_df = pd.read_csv("test.tsv", sep="\t")  # ← đổi tên file nếu cần
quiz_df.dropna(inplace=True)
quiz_df["distractors"] = quiz_df["distractors"].apply(lambda x: x.split("|"))

# ✅ Bộ nhớ cho từng người dùng
user_sessions = {}


def create_quiz_session(user_id, start_id=0, end_id=None):
    session = {
        "questions": [],
        "index": 0,
        "correct": 0,
        "wrong": 0
    }

    filtered = quiz_df
    if end_id is not None:
        filtered = filtered[(quiz_df["id"] >= start_id) & (quiz_df["id"] <= end_id)]

    session["questions"] = random.sample(filtered.to_dict("records"), len(filtered))
    user_sessions[user_id] = session


def send_question(bot, chat_id, user_id):
    session = user_sessions[user_id]
    if session["index"] >= len(session["questions"]):
        total = session["correct"] + session["wrong"]
        ratio = round(session["correct"] / total * 100, 2) if total > 0 else 0
        bot.send_message(chat_id, f"✅ Kết thúc!\nĐúng: {session['correct']}\nSai: {session['wrong']}\nTỷ lệ: {ratio}%")
        del user_sessions[user_id]
        return

    q = session["questions"][session["index"]]
    choices = q["distractors"] + [q["solution"]]
    random.shuffle(choices)

    markup = InlineKeyboardMarkup()
    for c in choices:
        callback_data = f"quiz|{user_id}|{c}"
        markup.add(InlineKeyboardButton(c, callback_data=callback_data))

    bot.send_message(chat_id, f"[ID: {q['id']}] {q['gapped_text']}", reply_markup=markup)


def handle_answer_quiz(bot, call):
    _, user_id, selected = call.data.split("|")
    user_id = int(user_id)
    if user_id != call.from_user.id:
        bot.answer_callback_query(call.id, "⛔ Không phải lượt của bạn!")
        return

    session = user_sessions.get(user_id)
    if not session:
        bot.answer_callback_query(call.id, "⛔ Phiên đã kết thúc.")
        return

    current_q = session["questions"][session["index"]]
    correct_ans = current_q["solution"]
    full_text = current_q["filled_text"]
    qid = current_q["id"]

    is_correct = selected == correct_ans

    today = datetime.now().strftime('%Y-%m-%d')
    if user_id not in word_fill_stats:
        word_fill_stats[user_id] = {}
    if today not in word_fill_stats[user_id]:
        word_fill_stats[user_id][today] = {'correct': 0, 'wrong': 0}

    if is_correct:
        session["correct"] += 1
        result = "✅ Đúng!"
    else:
        session["wrong"] += 1
        result = "❌ Sai!"

    # Lựa chọn markup cho Add/Remove
    user_list = user_saved_questions.setdefault(user_id, set())
    markup = InlineKeyboardMarkup()
    if qid in user_list:
        markup.add(InlineKeyboardButton("❌ Remove from list", callback_data=f"remfromlist|{qid}"))
    else:
        markup.add(InlineKeyboardButton("➕ Add to list", callback_data=f"addtolist|{qid}"))

    #if we need to record score
    if score_record_state:
        key = 'correct' if is_correct else 'wrong'
        word_fill_stats[user_id][today][key] += 1
    # Gửi phản hồi
    reply = (
        f"[ID: {qid}] {result}\n"
        f"🔘 Bạn chọn: {selected}\n"
        f"✅ Đáp án đúng: {correct_ans}\n"
        f"📝 Câu đầy đủ: {full_text}\n"
        f"\n📊 Thống kê hiện tại:\n✔️ Đúng: {session['correct']} | ❌ Sai: {session['wrong']} | 🌟 Tỷ lệ đúng: {round(session['correct'] / (session['correct'] + session['wrong']) * 100, 2)}%"
    )

    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
    bot.send_message(call.message.chat.id, reply, reply_markup=markup)

    session["index"] += 1
    send_question(bot, call.message.chat.id, user_id)


def build_question_markup(qid, solution, distractors):
    options = distractors + [solution]
    random.shuffle(options)
    markup = InlineKeyboardMarkup()
    for opt in options:
        markup.add(InlineKeyboardButton(opt, callback_data=f"ans:{qid}:{opt}"))
    return markup


@bot.message_handler(commands=['test'])
def start_test(message):
    global score_record_state
    score_record_state = True
    parts = message.text.strip().split()
    if len(parts) == 2:
        arg = parts[1]
        if "-" in arg:
            try:
                start, end = map(int, arg.split("-"))
                create_quiz_session(message.from_user.id, start, end)
                send_question(bot, message.chat.id, message.from_user.id)
                return
            except:
                bot.send_message(message.chat.id, "❗ Định dạng không hợp lệ. Dùng: /test 20-30 hoặc /test 15")
                return
        else:
            try:
                qid = int(arg)
                # ✅ Kiểm tra và tạo session cho đúng 1 câu hỏi
                filtered = quiz_df[quiz_df["id"] == qid]
                if filtered.empty:
                    bot.send_message(message.chat.id, f"❗ Không tìm thấy câu hỏi với ID {qid}")
                    return
                session = {
                    "questions": filtered.to_dict("records"),
                    "index": 0,
                    "correct": 0,
                    "wrong": 0
                }
                user_sessions[message.from_user.id] = session
                send_question(bot, message.chat.id, message.from_user.id)
                return
            except:
                bot.send_message(message.chat.id, "❗ Sai định dạng. Dùng: /test 15 hoặc /test 20-30")
                return
    else:
        create_quiz_session(message.from_user.id)
        send_question(bot, message.chat.id, message.from_user.id)


#Start test wrong
#
#
@bot.callback_query_handler(func=lambda call: call.data.startswith("addtolist"))
def handle_add_to_list(call):
    qid = int(call.data.split("|")[1])
    user_id = call.from_user.id
    user_saved_questions.setdefault(user_id, set()).add(qid)
    bot.answer_callback_query(call.id, "➕ Đã thêm vào danh sách!")


@bot.callback_query_handler(func=lambda call: call.data.startswith("remfromlist"))
def handle_remove_from_list(call):
    qid = int(call.data.split("|")[1])
    user_id = call.from_user.id
    user_saved_questions.setdefault(user_id, set()).discard(qid)
    bot.answer_callback_query(call.id, "❌ Đã xóa khỏi danh sách!")

@bot.message_handler(commands=['testwrong'])
def test_saved_questions(message):
    global score_record_state
    score_record_state=False
    user_id = message.from_user.id
    saved_ids = user_saved_questions.get(user_id)
    if not saved_ids:
        bot.send_message(message.chat.id, "❓ Bạn chưa lưu câu hỏi nào.")
        return

    filtered = quiz_df[quiz_df["id"].isin(saved_ids)]
    if filtered.empty:
        bot.send_message(message.chat.id, "⚠️ Không tìm thấy câu nào trong danh sách.")
        return

    questions = filtered.to_dict("records")
    random.shuffle(questions)  # chỉ trộn ở đây

    session = {
        "questions": questions,
        "index": 0,
        "correct": 0,
        "wrong": 0
    }
    user_sessions[user_id] = session
    send_question(bot, message.chat.id, user_id)

#end testwrong

@bot.callback_query_handler(func=lambda call: call.data.startswith("quiz|"))
def handle_quiz_callback(call):
    handle_answer_quiz(bot, call)


#code của vocab test
#
#
#
#
#

def send_next_question(chat_id):
    session = user_sessions.get(chat_id)
    if session is None or session["index"] >= len(session["questions"]):
        correct = session["correct"]
        wrong = session["wrong"]
        total = correct + wrong
        ratio = round(100 * correct / total, 2) if total > 0 else 0
        bot.send_message(chat_id, f"✅ Đúng: {correct} ❌ Sai: {wrong} 🎯 Tỷ lệ: {ratio}%")
        return

    q = session["questions"][session["index"]]
    markup = build_question_markup(q["id"], q["solution"], q["distractors"])
    bot.send_message(chat_id, f"Câu {session['index'] + 1}:\n{q['gapped_text']}", reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("ans:"))
def handle_answer(call):
    chat_id = call.message.chat.id
    _, qid_str, user_answer = call.data.split(":", 2)
    qid = int(qid_str)

    session = user_sessions.get(chat_id)
    if session is None:
        return

    question = next(q for q in session["questions"] if q["id"] == qid)

    correct_answer = question["solution"]
    is_correct = user_answer.strip() == correct_answer.strip()

    if is_correct:
        session["correct"] += 1
        bot.send_message(chat_id, f"✅ Chính xác!\n{question['filled_text']}")
    else:
        session["wrong"] += 1
        bot.send_message(chat_id, f"❌ Sai! Đáp án đúng: {correct_answer}\n{question['filled_text']}")

    session["index"] += 1
    send_next_question(chat_id)


# --- Load vocabulary from file ---
def load_dict(file_path):
    vocab = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            parts = line.strip().split('|')
            if len(parts) == 2:
                vocab.append((parts[0].strip(), parts[1].strip()))
    return vocab


# --- Dictionary file management ---
@bot.message_handler(commands=['listdict'])
def list_dicts(message):
    files = [f for f in os.listdir(dict_folder) if f.endswith(".txt")]
    if not files:
        bot.reply_to(message, "Không tìm thấy từ điển nào trong thư mục.")
        return
    reply = "Danh sách từ điển có sẵn:\n"
    for i, f in enumerate(files):
        reply += f"{i + 1}. {f}\n"
    bot.reply_to(message, reply)


@bot.message_handler(commands=['selectdict'])
def select_dict(message):

    user_id = message.from_user.id
    parts = message.text.strip().split()
    if len(parts) != 2 or not parts[1].isdigit():
        bot.reply_to(message, "Dùng đúng định dạng: /selectdict <số thứ tự từ điển>")
        return
    index = int(parts[1]) - 1
    files = [f for f in os.listdir(dict_folder) if f.endswith(".txt")]
    if 0 <= index < len(files):
        global current_dicts, dict_names
        dict_names[user_id] = files[index]
        current_dicts[user_id] = load_dict(os.path.join(dict_folder, dict_names[user_id]))
        bot.reply_to(message, f"Đã chọn từ điển: {dict_names[user_id]} với {len(current_dicts[user_id])} từ.")
    else:
        bot.reply_to(message, "Chỉ số không hợp lệ.")


# --- User dictionary management ---
@bot.message_handler(commands=['newdict'])
def new_dict(message):
    user_id = message.from_user.id
    user_dicts[user_id] = []
    bot.reply_to(message, "Đã tạo từ điển tạm thời cho bạn. Dùng /add word|mean để thêm từ.")


@bot.message_handler(commands=['add'])
def add_word(message):
    user_id = message.from_user.id
    if user_id not in user_dicts:
        bot.reply_to(message, "Bạn chưa tạo từ điển. Dùng /newdict để tạo.")
        return
    try:
        _, content = message.text.split(' ', 1)
        word, mean = content.split('|')
        if len('|'.join([word, mean]).encode('utf-8')) > 100:
            bot.reply_to(message, "Từ quá dài.")
            return
        user_dicts[user_id].append((word.strip(), mean.strip()))
        bot.reply_to(message, f"Đã thêm: {word.strip()} | {mean.strip()}")
    except:
        bot.reply_to(message, "Định dạng sai. Dùng /add từ|nghĩa")


@bot.message_handler(commands=['selectuserdict'])
def use_user_dict(message):
    user_id = message.from_user.id
    if user_id not in user_dicts or not user_dicts[user_id]:
        bot.reply_to(message, "Từ điển của bạn chưa có dữ liệu.")
        return
    global current_dicts, dict_names
    selected_user_dict[user_id] = True
    current_dicts[user_id] = user_dicts[user_id]
    dict_names[user_id] = f"user_{user_id}.txt"
    bot.reply_to(message, "Đã chuyển sang dùng từ điển riêng của bạn.")


@bot.message_handler(commands=['download'])
def download_dict(message):
    user_id = message.from_user.id
    if user_id in current_dicts:
        data = current_dicts[user_id]
        if not data:
            bot.reply_to(message, "Không có dữ liệu để tải.")
            return
        file_path = f"temp_dict_{user_id}.txt"
        with open(file_path, 'w', encoding='utf-8') as f:
            for word, mean in data:
                f.write(f"{word}|{mean}\n")
        with open(file_path, 'rb') as f:
            bot.send_document(message.chat.id, f)
        os.remove(file_path)
    else:
        bot.send_message(message.chat.id, "You need selecting a dict")




@bot.message_handler(commands=['help'])
def handle_help(message):
    help_text = """
📚 *HƯỚNG DẪN SỬ DỤNG BOT HỌC TỪ VỰNG* 📚

📌 *Lệnh luyện đọc hiểu từ bộ đề RACE:*

- `/testrace` – Làm bài đọc hiểu ngẫu nhiên từ thư mục `race`
- `/testrace 0` – Làm bài ở cấp độ *middle* 
- `/testrace 1` – Làm bài ở cấp độ *high* 

▶️ Khi làm bài đọc hiểu:
- Mỗi bài gồm một đoạn văn và nhiều câu hỏi trắc nghiệm
- Mỗi câu hỏi hiển thị 4 lựa chọn (A–D)
- Chọn đáp án bằng cách nhấn nút
- Bot sẽ báo đúng/sai và đưa ra đáp án đúng để học lại
- Cuối mỗi bài sẽ có thống kê: số đúng, số sai, tỷ lệ %
- Hết một bài, bot tự động chuyển sang bài tiếp theo

───────────────────
📂 *QUẢN LÝ TỪ ĐIỂN*  
- `/listdict` → Xem các từ điển có sẵn  
- `/selectdict 2` → Chọn từ điển số 2  
- `/newdict` → Tạo từ điển cá nhân mới  
- `/add hello|xin chào` → Thêm từ mới  
- `/selectuserdict` → Sử dụng từ điển cá nhân  
- `/download` → Tải về từ điển hiện tại
- `/cleardict` → Xóa toàn bộ từ trong từ điển cá nhân  
- `/upload` → Tải lên file từ điển cá nhân (.txt dạng `từ|nghĩa`)  

───────────────────
🟢 *LUYỆN TỪ VỰNG*  
- `/go` → Luyện toàn bộ từ  
- `/go 20-40` → Luyện từ dòng 20 đến 40  
- Mỗi vòng chọn từ ngẫu nhiên, ưu tiên từ sai  
- Hiển thị nghĩa, ví dụ, phát âm (nếu bật)

───────────────────
🧪 *KIỂM TRA TRẮC NGHIỆM*  
- `/test` → Kiểm tra toàn bộ bộ câu hỏi  
- `/test 10` → Làm 1 câu trắc nghiệm theo ID  
- `/test 25-35` → Làm 10 câu từ dòng 25–35  
- Trộn đáp án, hiển thị kết quả sau mỗi câu  
- Thống kê tổng số đúng/sai, tỉ lệ %
───────────────────
*📚 Hướng dẫn sử dụng bot kiểm tra Idioms*
*Lệnh chính:*
- `/testidiom` — Kiểm tra toàn bộ bộ idioms
- `/testidiom 10-20` — Kiểm tra idioms từ dòng 10 đến dòng 20
- `/findidiom từ khóa` — Tìm idiom có chứa từ khóa (ví dụ: `/findidiom take over`)
*Định dạng dữ liệu idioms:*
- `Idiom` — Cụm thành ngữ
- `Definition` — Định nghĩa (nhiều dòng, cách nhau bởi dấu |)
- `Examples` — Ví dụ (nhiều dòng, cách nhau bởi dấu |)
*Một số lưu ý:*
- Định nghĩa và ví dụ sẽ được hiển thị theo từng dòng danh sách
- Nếu không nhập khoảng dòng, mặc định kiểm tra toàn bộ


───────────────────
🎧 *ÂM THANH*  
- `/mute` → Tắt phát âm từ  
- `/unmute` → Bật lại phát âm

───────────────────
📌 *ƯU TIÊN TỪ SAI*  
- `/priority 3` → Ưu tiên từ sai nhiều gấp 3  
- `/nopriority` → Tắt ưu tiên

───────────────────
📎 *TÙY CHỈNH VÍ DỤ*  
- `/setsentence 5 0` → Hiển thị 5 câu dễ  
- `/setsentence 10 1` → Hiển thị 10 câu khó  

───────────────────
🔍 *TÌM CÂU VÍ DỤ*  
- `/find look up` → 5 câu ví dụ dễ  
- `/find look up 10 1` → 10 câu khó
───────────────────
🌐 *DỊCH NHANH*  
- `/t hello` → Dịch từ hoặc câu sang tiếng Việt. Ví dụ: `/t I love this place`

- `/texttovoice <văn bản>` → Chuyển đoạn văn tiếng Anh thành giọng nói (MP3). Ví dụ: `/texttovoice Hello, how are you?`

- `/texttovoice 0 <văn bản>`  → Đọc văn bản tiếng Việt thành giọng nói.  Ví dụ: `/texttovoice 0 Tôi là Dương`

───────────────────
📊 *THỐNG KÊ*  
- Sau mỗi câu: báo đúng/sai  
- Kết thúc: hiện tổng số đúng/sai + tỷ lệ %
- `/statsvocab [số ngày]` - Thống kê luyện từ vựng.
- `/statswordfill [số ngày]` - Thống kê dạng điền từ.
- `/statsrace [số ngày]` - Thống kê bài test RACE.
- `/statsidiom [số ngày]` - Thống kê bài test idiom.
- `/statsall [số ngày]` - Tổng hợp tất cả thống kê.
───────────────────
💪 *CHÚC BẠN HỌC TỐT!* 💪
    """
    bot.send_message(message.chat.id, help_text, parse_mode='Markdown')


@bot.message_handler(commands=['start'])
def greet(message):
    bot.reply_to(message, "Chào bạn! Tôi đang hoạt động.")


@bot.message_handler(commands=['go'])
def handle_go(message):
    global score_record_state
    score_record_state = True
    chat_id = message.chat.id
    user_id = message.from_user.id

    args = message.text.strip().split()
    # --- Default dictionary on start ---
    if not os.path.exists(dict_folder):
        os.makedirs(dict_folder)

    default_path = os.path.join(dict_folder, default_dict_file)
    if user_id not in current_dicts and os.path.exists(default_path):
        current_dicts[user_id] = load_dict(default_path)
        dict_names = default_dict_file
    #end default


    vocab_slice = current_dicts[user_id]

    if len(args) == 2 and '-' in args[1]:
        try:
            start, end = map(int, args[1].split('-'))
            if start < 1 or end > len(current_dicts[user_id]) or start >= end:
                raise ValueError()
            vocab_slice = current_dicts[user_id][start - 1:end]
        except:
            bot.reply_to(message,
                         f"❗ Khoảng dòng không hợp lệ. Nhập lại: `/go 20-30` (1–{len(current_dicts[user_id])})",
                         parse_mode="Markdown")
            return

    if len(vocab_slice) < 4:
        bot.reply_to(message, "❗ Cần ít nhất 4 từ.")
        return

    user_data[chat_id] = {
        'correct': 0,
        'wrong': 0,
        'vocab_slice': vocab_slice,
        'current_question': None,
        'mute': False,
        'user_messages': [],
        'show_count': defaultdict(int),
        'target_count': defaultdict(lambda: 1),
        'recent_words': deque([], maxlen=5),
        'priority_weight': 2,
        'sentence_count': 5,
        'sentence_level': 0
    }

    send_next_question(chat_id)


@bot.message_handler(commands=['setsentence'])
def set_sentence_param(message):
    chat_id = message.chat.id
    args = message.text.strip().split()
    if len(args) != 3 or not args[1].isdigit() or not args[2] in ['0', '1']:
        bot.reply_to(message, "❗ Dùng: /setsentence a b Trong đó a: số câu, b: 0 (dễ) hoặc 1 (khó)")
        return
    a = int(args[1])
    b = int(args[2])
    user_data.setdefault(chat_id, {})['sentence_count'] = a
    user_data.setdefault(chat_id, {})['sentence_level'] = b
    bot.reply_to(message, f"📘 Đã đặt số câu ví dụ: {a}, độ khó: {b}")


@bot.message_handler(commands=['mute'])
def handle_mute(message):
    chat_id = message.chat.id
    user_data.setdefault(chat_id, {})['mute'] = True
    bot.reply_to(message, "🔇 Đã tắt độc phát âm.")


@bot.message_handler(commands=['unmute'])
def handle_unmute(message):
    chat_id = message.chat.id
    user_data.setdefault(chat_id, {})['mute'] = False
    bot.reply_to(message, "🔊 Đã bật độc phát âm.")


@bot.message_handler(commands=['priority'])
def handle_priority(message):
    chat_id = message.chat.id
    args = message.text.strip().split()
    val = 2
    if len(args) == 2 and args[1].isdigit():
        val = int(args[1])
    user_data.setdefault(chat_id, {})['priority_weight'] = val
    bot.reply_to(message, f"📌 Đã bật ưu tiên sai. Trọng số = {val}.")


@bot.message_handler(commands=['nopriority'])
def handle_nopriority(message):
    chat_id = message.chat.id
    user_data.setdefault(chat_id, {})['priority_weight'] = 0
    bot.reply_to(message, "❌ Đã tắt ưu tiên sai.")


def send_voice_from_text_race(text, chat_id, bot, lang='en'):
    """
    Chuyển văn bản thành giọng nói và gửi qua Telegram.

    Tham số:
    - text: Nội dung cần đọc
    - chat_id: ID người dùng hoặc nhóm
    - bot: Bot Telegram
    - lang: Ngôn ngữ ('en' hoặc 'vi')
    """
    try:
        tts = gTTS(text=text, lang=lang)
        with tempfile.NamedTemporaryFile(delete=False, suffix='.mp3') as tmp:
            tts.save(tmp.name)
            bot.send_voice(chat_id, voice=open(tmp.name, 'rb'))
        os.unlink(tmp.name)
    except Exception as e:
        bot.send_message(chat_id, f"❌ Lỗi tạo voice: {e}")


@bot.message_handler(commands=['texttovoice'])
def handle_texttovoice_command_race(message):
    chat_id = message.chat.id
    args = message.text[len('/texttovoice'):].strip()

    if not args:
        bot.reply_to(message, "❗ Hãy nhập văn bản cần đọc sau lệnh /texttovoice\nVí dụ:\n- /texttovoice Hello how are you\n- /texttovoice 0 Xin chào bạn")
        return

    # Ngôn ngữ mặc định là tiếng Anh
    lang = 'en'
    if args.startswith('0 '):
        lang = 'vi'
        args = args[2:].strip()

    if not args:
        bot.reply_to(message, "❗ Văn bản cần đọc không được để trống.")
        return

    send_voice_from_text_race(args, chat_id, bot, lang)



@bot.message_handler(commands=['find'])
def handle_find(message):
    chat_id = message.chat.id
    args = message.text.strip().split()

    if len(args) < 2:
        bot.reply_to(message, "❗ Dùng: `/find từ [số_câu] [độ_khó]`\nVí dụ: `/find look up 10 1`",
                     parse_mode="Markdown")
        return

    try:
        # Kiểm tra nếu có độ khó ở cuối
        level = int(args[-1]) if args[-1] in ['0', '1'] else 0
        count = int(args[-2]) if args[-2].isdigit() else 5
        word_parts = args[1:-2] if args[-2].isdigit() and args[-1] in ['0', '1'] else \
            args[1:-1] if args[-1].isdigit() else \
                args[1:]

        word = ' '.join(word_parts).strip()
    except Exception as e:
        bot.reply_to(message, f"❗ Cú pháp sai. Dùng: `/find từ [số_câu] [độ_khó]`", parse_mode="Markdown")
        return

    samples = extract_sentences(word, count=count, level=level)
    reply = f"📘 *Câu ví dụ chứa từ* `{word}`:\n\n"
    reply += '\n'.join(f"- {s}" for s in samples) if samples else "(Không tìm thấy)"
    bot.send_message(chat_id, reply, parse_mode='Markdown')


import requests


# def extract_sentences(word, count=5, level=0):
#     """
#     Lấy câu ví dụ từ API của Tatoeba cho từ tiếng Anh `word`.
#     `count`: số câu muốn lấy.
#     """
#     try:
#         url = f"https://tatoeba.org/eng/api_v0/search?query={word}&from=eng&orphans=no&unapproved=no&native=no&has_audio=no&sort=relevance"
#         response = requests.get(url, timeout=5)
#         data = response.json()
#         results = [item["text"] for item in data.get("results", []) if word.lower() in item["text"].lower()]
#         return results[:count]
#     except Exception as e:
#         return [f"(Lỗi khi truy cập Tatoeba: {e})"]

def extract_sentences(word, folder='dataset', count=5, level=0):
    results = []
    filenames = sorted(
        [f for f in os.listdir(folder) if f.startswith("sentences_data_") and f.endswith(".tsv")],
        key=lambda x: int(x.replace("sentences_data_", "").replace(".tsv", "")),
        reverse=(level == 1)
    )

    # Tạo các biến thể của từ để kiểm tra
    word_clean = word.strip().lower()
    variants = set()
    variants.add(word_clean)
    if '-' in word_clean:
        variants.add(word_clean.replace('-', ' '))
    if ' ' in word_clean:
        variants.add(word_clean.replace(' ', '-'))

    for filename in filenames:
        path = os.path.join(folder, filename)
        try:
            with open(path, encoding='utf-8') as f:
                for line in f:
                    parts = line.strip().split('\t')
                    if len(parts) >= 3:
                        sentence = parts[2].lower()
                        if any(v in sentence for v in variants):
                            results.append(parts[2])
                            if len(results) >= count:
                                return results
        except Exception as e:
            print(f"Lỗi đọc {filename}: {e}")

    return results


#     return results  # nếu tìm được ít hơn count, vẫn trả về

def create_question(user_id, vocab_slice):
    data = user_data[user_id]
    show_count = data['show_count']
    target_count = data['target_count']
    recent_words = set(data['recent_words'])

    candidates = [(item, target_count[item[0]] - show_count[item[0]])
                  for item in vocab_slice if item[0] not in recent_words]
    if not candidates:
        candidates = [(item, target_count[item[0]] - show_count[item[0]])
                      for item in vocab_slice]

    candidates.sort(key=lambda x: (-x[1], random.random()))
    correct = candidates[0][0]

    show_count[correct[0]] += 1
    data['recent_words'].append(correct[0])

    distractors = random.sample([v for v in vocab_slice if v != correct], 3)
    all_options = [correct] + distractors
    random.shuffle(all_options)

    meanings = [item[1] for item in all_options]
    correct_index = all_options.index(correct)

    keyboard = InlineKeyboardMarkup()
    for idx, meaning in enumerate(meanings):
        keyboard.add(InlineKeyboardButton(meaning, callback_data=str(idx)))
    keyboard.add(InlineKeyboardButton("📘 Show usages", callback_data='show_usages'))

    data['current_question'] = {
        'word': correct[0],
        'meanings': meanings,
        'correct_index': correct_index
    }

    return correct[0], keyboard


def send_next_question(chat_id):
    data = user_data[chat_id]
    word, keyboard = create_question(chat_id, data['vocab_slice'])
    bot.send_message(chat_id,
                     f"🄤 *Từ tiếng Anh:* `{word}`\n\nChọn nghĩa đúng:",
                     reply_markup=keyboard,
                     parse_mode='Markdown')


@bot.callback_query_handler(func=lambda call: True)
def handle_answer(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    data = user_data.get(chat_id)

    if not data or not data.get('current_question'):
        bot.answer_callback_query(call.id, "❓ Không tìm thấy câu hỏi.")
        return

    if call.data == 'show_usages':
        word_full = data['current_question']['word']
        word_en = word_full.split('/')[0].strip()
        samples = extract_sentences(word_en, count=data.get('sentence_count', 5), level=data.get('sentence_level', 0))
        reply = f"📘 *Câu ví dụ chứa từ* `{word_en}`:\n\n"
        reply += '\n'.join(f"- {s}" for s in samples) if samples else "(Không tìm thấy)"
        bot.send_message(chat_id, reply, parse_mode='Markdown')
        return

    selected_index = int(call.data)
    q = data['current_question']
    word_full = q['word']
    word_en = word_full.split('/')[0].strip()
    meanings = q['meanings']
    correct_index = q['correct_index']
    correct_meaning = meanings[correct_index]

    # Ghi lại thống kê theo ngày
    today = datetime.now().strftime('%Y-%m-%d')
    if user_id not in vocab_stats:
        vocab_stats[user_id] = {}
    if today not in vocab_stats[user_id]:
        vocab_stats[user_id][today] = {'correct': 0, 'wrong': 0}

    if selected_index == correct_index:
        vocab_stats[user_id][today]['correct'] += 1
    else:
        vocab_stats[user_id][today]['wrong'] += 1

    if selected_index == correct_index:
        data['correct'] += 1
        result = f"✅ *Chính xác!\nTừ:* `{word_full}`\nNghĩa: `{correct_meaning}`"
    else:
        data['wrong'] += 1
        selected_meaning = meanings[selected_index]
        result = f"❌ *Sai!*\nTừ: `{word_full}`\nChọn: `{selected_meaning}`\nĐúng: `{correct_meaning}`"
        data['target_count'][word_full] += data.get('priority_weight', 2)

    total = data['correct'] + data['wrong']
    percent = round(data['correct'] / total * 100, 2) if total else 0.0
    score = f"\n📊 Kết quả: {data['correct']} đúng / {data['wrong']} sai ({percent}%)"

    bot.edit_message_text(chat_id=chat_id,
                          message_id=call.message.message_id,
                          text=result + score,
                          parse_mode='Markdown')

    # Voice
    if not data.get('mute', False):
        try:
            tts = gTTS(text=word_en, lang='en')
            with tempfile.NamedTemporaryFile(delete=False, suffix='.mp3') as tmp:
                tts.save(tmp.name)
                msg = bot.send_voice(chat_id, voice=open(tmp.name, 'rb'))
            os.unlink(tmp.name)
            data['user_messages'].append(msg.message_id)
            if len(data['user_messages']) > 10:
                old = data['user_messages'].pop(0)
                try:
                    bot.delete_message(chat_id, old)
                except:
                    pass
        except Exception as e:
            bot.send_message(chat_id, f"Lỗi phát âm: {e}")

    send_next_question(chat_id)


# Webhook endpoint
@app.route(f"/{API_KEY}", methods=["POST"])
def webhook():
    json_str = request.get_data().decode('utf-8')
    update = telebot.types.Update.de_json(json_str)
    bot.process_new_updates([update])
    return "OK"
