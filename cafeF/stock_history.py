import sqlite3
import pandas as pd
import time
from datetime import date
import logging
from cafe_scraper import fetch_cafef_history, data_filter

# Cấu hình logger chính
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('stock_history.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

SYMBOLS = ['GAS', 'FPT', 'ACB']

START_DATE = "01/01/2025"
END_DATE = date.today()

# Database config
DB_NAME = "stock_history.db"


def create_table_if_not_exists(conn, symbol):
    """Tạo bảng cho symbol nếu chưa có"""
    cursor = conn.cursor()
    table_name = symbol.lower()
    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
            symbol TEXT,
            date TEXT,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume REAL,
            change REAL,
            PRIMARY KEY (symbol, date)
        )
    """)
    conn.commit()
    logger.info(f"Đã tạo/kiểm tra bảng {table_name}")


def save_to_database(df, symbol, conn):
    """Lưu dữ liệu vào database"""
    if df.empty:
        logger.warning(f"Không có dữ liệu để lưu cho {symbol}")
        return
    
    table_name = symbol.lower()
    
    # Chuẩn bị dữ liệu
    df_insert = pd.DataFrame({
        'symbol': symbol,
        'date': df['Ngay'].dt.strftime('%Y-%m-%d'),
        'open': df['GiaMoCua'],
        'high': df['GiaCaoNhat'],
        'low': df['GiaThapNhat'],
        'close': df['GiaDongCua'],
        'volume': df['KhoiLuongKhopLenh'],
        'change': df['BienDong']
    })
    
    # Lưu vào database với replace để update nếu đã tồn tại
    try:
        df_insert.to_sql(table_name, conn, if_exists='append', index=False)
        logger.info(f"Đã lưu {len(df_insert)} dòng dữ liệu cho {symbol}")
    except sqlite3.IntegrityError as e:
        # Nếu có duplicate, update từng dòng
        logger.warning(f"Có dữ liệu trùng cho {symbol}, thực hiện update")
        cursor = conn.cursor()
        for _, row in df_insert.iterrows():
            cursor.execute(f"""
                INSERT OR REPLACE INTO {table_name} 
                (symbol, date, open, high, low, close, volume, change)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, tuple(row))
        conn.commit()
        logger.info(f"Đã update dữ liệu cho {symbol}")


def fetch_and_save_all_symbols():
    """Fetch dữ liệu cho tất cả symbols và lưu vào database"""
    conn = sqlite3.connect(DB_NAME)
    logger.info(f"=== BẮT ĐẦU LẤY DỮ LIỆU CHO {len(SYMBOLS)} SYMBOL ===")
    logger.info(f"Khoảng thời gian: {START_DATE} -> {END_DATE}")
    
    success_count = 0
    failed_symbols = []
    
    for idx, symbol in enumerate(SYMBOLS, 1):
        logger.info(f"\n{'='*50}")
        logger.info(f"Đang xử lý symbol [{idx}/{len(SYMBOLS)}]: {symbol}")
        logger.info(f"{'='*50}")
        
        try:
            # Tạo bảng nếu chưa có
            create_table_if_not_exists(conn, symbol)
            
            # Fetch dữ liệu
            df = fetch_cafef_history(symbol, START_DATE, END_DATE)
            
            if not df.empty:
                # Filter và xử lý dữ liệu
                df_filtered = data_filter(df)
                
                # Lưu vào database
                save_to_database(df_filtered, symbol, conn)
                logger.info(f"Hoàn thành {symbol}: {len(df_filtered)} dòng")
                success_count += 1
            else:
                logger.warning(f"Không lấy được dữ liệu cho {symbol}")
                failed_symbols.append(symbol)
        
        except Exception as e:
            logger.error(f"Lỗi khi xử lý {symbol}: {e}")
            failed_symbols.append(symbol)
        
        # Delay giữa các symbols để tránh rate limit
        if idx < len(SYMBOLS):
            delay = 2
            logger.info(f"Chờ {delay}s trước khi xử lý symbol tiếp theo...")
            time.sleep(delay)
        
    conn.close()
    logger.info(f"\n{'='*50}")
    logger.info("=== HOÀN THÀNH TẤT CẢ ===")
    logger.info(f"Thành công: {success_count}/{len(SYMBOLS)}")
    if failed_symbols:
        logger.warning(f"Thất bại: {', '.join(failed_symbols)}")
    logger.info(f"{'='*50}")


if __name__ == "__main__":
    fetch_and_save_all_symbols()
