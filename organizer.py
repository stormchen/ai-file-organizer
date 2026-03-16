import os
import shutil
import time
import logging
from pathlib import Path
from dotenv import load_dotenv
import google.generativeai as genai
from PyPDF2 import PdfReader
from docx import Document
from tqdm import tqdm

# 設定日誌
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("organizer.log", encoding='utf-8'),
        logging.StreamHandler()
    ]
)

# 載入設定
load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-1.5-pro")
SOURCE_DIR = Path(os.getenv("SOURCE_FOLDER", "./test_source"))
TARGET_DIR = Path(os.getenv("TARGET_FOLDER", "./test_organized"))

# 設定 Gemini
if API_KEY:
    genai.configure(api_key=API_KEY)
    model = genai.GenerativeModel(MODEL_NAME)
else:
    logging.warning("未偵測到 GEMINI_API_KEY，AI 功能將無法使用。")
    model = None

def extract_text_from_file(file_path):
    """讀取文件內容 (支援 txt, pdf, docx)"""
    ext = file_path.suffix.lower()
    text = ""
    
    try:
        if ext == '.txt':
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                text = f.read(2000) # 只讀前2000字以節省 Token
        elif ext == '.pdf':
            reader = PdfReader(file_path)
            if len(reader.pages) > 0:
                text = reader.pages[0].extract_text() + "\n"
                if len(reader.pages) > 1:
                    text += reader.pages[1].extract_text()
        elif ext == '.docx':
            doc = Document(file_path)
            text = "\n".join([para.text for para in doc.paragraphs[:20]]) # 前20段
            
    except Exception as e:
        logging.error(f"讀取檔案失敗 {file_path.name}: {e}")
        return None
        
    return text.strip() if text else None

def ask_gemini_category(filename, content_snippet):
    """詢問 AI 該檔案屬於哪個分類"""
    if not model:
        return "Unclassified"

    prompt = f"""
    你是檔案整理專家。請根據以下檔案名稱和內容摘要，建議一個合適的資料夾名稱。
    
    規則：
    1. 只回傳資料夾名稱 (例如: "發票", "合約", "技術文件", "個人照片")。
    2. 不要包含任何解釋或標點符號。
    3. 如果無法判斷，回傳 "其他"。
    4. 使用繁體中文。

    檔案名稱: {filename}
    內容摘要: {content_snippet[:1000]}
    """
    
    try:
        response = model.generate_content(prompt)
        category = response.text.strip()
        # 清理可能的多餘字符
        category = category.replace("\n", "").replace("folder:", "").strip()
        return category
    except Exception as e:
        logging.error(f"AI 分析失敗: {e}")
        return "AI_Error"

def organize_files():
    """主程式"""
    if not SOURCE_DIR.exists():
        logging.error(f"來源資料夾不存在: {SOURCE_DIR}")
        return

    # 建立目標資料夾
    TARGET_DIR.mkdir(parents=True, exist_ok=True)

    files = [f for f in SOURCE_DIR.iterdir() if f.is_file()]
    logging.info(f"掃描到 {len(files)} 個檔案，準備開始整理...")

    for file_path in tqdm(files, desc="Processing"):
        filename = file_path.name
        
        # 略過系統檔案
        if filename.startswith('.') or filename == 'desktop.ini':
            continue

        # 1. 內容識別 (AI)
        content = extract_text_from_file(file_path)
        category = "Unclassified"

        if content and len(content) > 10:
            logging.info(f"正在分析: {filename}")
            category = ask_gemini_category(filename, content)
            logging.info(f"AI 建議分類: {category}")
            time.sleep(1) # 避免 API Rate Limit
        else:
            # 2. 如果沒有內容 (如圖片或無法讀取)，退回到副檔名分類
            ext = file_path.suffix.lower().replace('.', '')
            category = f"FileType_{ext.upper()}"
            logging.info(f"無內容/非文件，使用類型分類: {category}")

        # 移動檔案
        target_path = TARGET_DIR / category
        target_path.mkdir(exist_ok=True)
        
        try:
            shutil.move(str(file_path), str(target_path / filename))
        except Exception as e:
            logging.error(f"移動檔案失敗: {e}")

if __name__ == "__main__":
    print("=== AI Windows 檔案整理助手 (By Master Storm's Agent) ===")
    organize_files()
    print("整理完成！")
