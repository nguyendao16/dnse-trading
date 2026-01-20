import requests
import pandas as pd
import time
from datetime import date, datetime
from tqdm import tqdm
import logging

# Logger sẽ được config từ file gọi nó
logger = logging.getLogger(__name__)

# Headers giả lập y hệt trình duyệt đang xem file HTML của bạn
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://cafef.vn/",
    "X-Requested-With": "XMLHttpRequest", # Đánh dấu request Ajax
}

def fetch_cafef_history(symbol, start_date, end_date):
    """
    Lấy dữ liệu từ API mới của CafeF (phát hiện từ file HTML source).
    URL: https://cafef.vn/du-lieu/Ajax/PageNew/DataHistory/PriceHistory.ashx
    """
    base_url = "https://cafef.vn/du-lieu/Ajax/PageNew/DataHistory/PriceHistory.ashx"
    
    all_data = []
    page = 1
    page_size = 20
    max_pages = 100  # Giới hạn số trang tối đa để tránh loop vô hạn
    
    # Parse start_date và end_date để so sánh
    if isinstance(start_date, str):
        start_dt = datetime.strptime(start_date, '%d/%m/%Y')
    else:
        start_dt = datetime.combine(start_date, datetime.min.time())
    
    if isinstance(end_date, str):
        end_dt = datetime.strptime(end_date, '%d/%m/%Y')
    else:
        end_dt = datetime.combine(end_date, datetime.min.time())
    
    logger.info(f"=== Bắt đầu cào dữ liệu {symbol} (API Mới) ===")
    logger.info(f"Khoảng thời gian: {start_date} -> {end_date}")
    
    while page <= max_pages:
        params = {
            "Symbol": symbol,
            "StartDate": start_date,
            "EndDate": end_date,
            "PageIndex": page,
            "PageSize": page_size
        }
        
        try:
            # Lưu ý: Dùng GET thay vì POST
            logger.debug(f"Trang {page}: Gửi request với params: {params}")
            
            # Retry mechanism
            max_retries = 3
            retry_delay = 2
            
            for attempt in range(max_retries):
                try:
                    r = requests.get(base_url, params=params, headers=HEADERS, timeout=30)
                    break  # Success, thoát khỏi retry loop
                except requests.exceptions.Timeout:
                    if attempt < max_retries - 1:
                        logger.warning(f"Timeout lần {attempt + 1}/{max_retries}, retry sau {retry_delay}s...")
                        time.sleep(retry_delay)
                        retry_delay *= 2  # Exponential backoff
                    else:
                        raise  # Lần cuối vẫn lỗi thì raise exception
            
            if r.status_code != 200:
                logger.error(f"Lỗi HTTP {r.status_code} tại trang {page}")
                break
                
            data_json = r.json()
            logger.debug(f"Trang {page}: Response JSON keys: {data_json.keys()}")
            
            # Cấu trúc JSON mới thường là:
            # { "Data": { "TotalCount": 1234, "Data": [ {item1}, {item2}... ] } }
            if 'Data' not in data_json or not data_json['Data']:
                logger.warning("API trả về dữ liệu rỗng (không có key 'Data').")
                break
                
            inner_data = data_json['Data']
            logger.debug(f"Trang {page}: Inner data keys: {inner_data.keys() if isinstance(inner_data, dict) else 'Not a dict'}")
            
            if 'Data' not in inner_data or not inner_data['Data']:
                logger.warning("Không còn dữ liệu trong danh sách (inner_data['Data'] rỗng).")
                break
                
            items = inner_data['Data']
            total_count = inner_data.get('TotalCount', 0)
            
            logger.info(f"Trang {page}: Lấy được {len(items)} dòng | TotalCount={total_count} | Đã có={len(all_data)}")
            
            # Nếu không có dữ liệu trong trang này, dừng ngay
            if len(items) == 0:
                logger.info("-> Trang rỗng (items=0), dừng lại.")
                break
            
            # Lọc các dòng dữ liệu trong khoảng thời gian yêu cầu
            filtered_items = []
            found_data_outside_range = False
            
            for item in items:
                if 'Ngay' in item:
                    item_date = datetime.strptime(item['Ngay'], '%d/%m/%Y')
                    if start_dt <= item_date <= end_dt:
                        filtered_items.append(item)
                    elif item_date < start_dt:
                        # Nếu gặp dữ liệu cũ hơn start_date, dừng luôn
                        logger.info(f"-> Gặp dữ liệu cũ hơn start_date ({item['Ngay']}), dừng lại.")
                        found_data_outside_range = True
                        break
            
            logger.info(f"-> Lọc được {len(filtered_items)} dòng trong khoảng thời gian yêu cầu")
            
            if filtered_items:
                all_data.extend(filtered_items)
            
            # Nếu gặp dữ liệu ngoài khoảng, dừng ngay
            if found_data_outside_range:
                break
            
            # Nếu không còn dữ liệu hợp lệ trong trang này, dừng
            if len(filtered_items) == 0:
                logger.info("-> Không còn dữ liệu hợp lệ trong khoảng thời gian, dừng lại.")
                break
            
            # Logic dừng: Nếu số dòng lấy được < page_size
            logger.debug(f"Kiểm tra điều kiện dừng: len(items)={len(items)} < page_size={page_size}? {len(items) < page_size}")
            
            if len(items) < page_size:
                logger.info(f"-> Trang này có ít hơn {page_size} dòng, đã hết dữ liệu.")
                break
            
            page += 1
            time.sleep(0.5)
            
        except Exception as e:
            logger.error(f"Lỗi Exception: {e}", exc_info=True)
            try:
                logger.error(f"Nội dung response (nếu có): {r.text[:200]}")
            except:
                pass
            break
    
    if page > max_pages:
        logger.warning(f"Đã vượt quá giới hạn {max_pages} trang, dừng lại để tránh loop vô hạn!")

    if all_data:
        logger.info(f"Tổng cộng lấy được {len(all_data)} dòng dữ liệu")
        df = pd.DataFrame(all_data)

        desired_cols = [
            "Ngay", "GiaDongCua", "GiaDieuChinh", "ThayDoi", 
            "KhoiLuongKhopLenh", "GiaTriKhopLenh", 
            "GiaMoCua", "GiaCaoNhat", "GiaThapNhat"
        ]
        
        final_cols = [c for c in desired_cols if c in df.columns]
        df = df[final_cols]
        
        return df
    
    logger.warning("Không có dữ liệu nào được lấy về")
    return pd.DataFrame()

def data_filter(df):
    df['Ngay'] = pd.to_datetime(df['Ngay'], format='%d/%m/%Y', dayfirst=True)
    df = df.sort_values('Ngay', ascending=True).reset_index(drop=True)
    def clean_change(val):
        try:
            return float(str(val).split('(')[0])
        except:
            return 0.0
    
    df['BienDong'] = df['ThayDoi'].apply(clean_change)
    df.drop(columns=['ThayDoi'], inplace=True)
    print(df)
    return df
    

if __name__ == "__main__":
    symbol = "GAS"
    start_date = "01/01/2026"
    end_date = date.today()
    
    df = fetch_cafef_history(symbol, start_date, end_date)
    
    if not df.empty:
        print("\n--- KẾT QUẢ ---")
        print(df.head())
        print(f"Tổng: {len(df)} dòng")
        filename = f"cafef_{symbol}_new_api.csv"
        df.to_csv(filename, index=False, encoding='utf-8-sig')
        print(f"Đã lưu file: {filename}")
        data_filter(df)

    else:
        print("Không lấy được dữ liệu. Có thể IP bị chặn hoặc tham số sai.")