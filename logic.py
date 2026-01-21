import logging
import sqlite3  # Thư viện để kết nối database
import pandas as pd
import pandas_ta as ta
import csv
import os
from datetime import datetime, timedelta, date
from dnse import DNSE
from orders.order_manager import OrderManager

logger = logging.getLogger(__name__)

class Logic:
    def __init__(self, dnse: DNSE, order_manager: OrderManager, db_path='stock_data.db'):
        self.dnse = dnse
        self.order_manager = order_manager
        self.db_path = db_path
        self.data_store = {} 
        logger.info(f'Logic initialized - Using Database: {db_path}')
    
    def _auto_scrape_missing_data(self, symbol):
        """
        Tự động scrape dữ liệu từ CafeF khi phát hiện symbol chưa có data
        """
        try:
            logger.info(f"Auto-scraping data for missing symbol: {symbol}")
            
            # Import các hàm cần thiết từ module cafe_scraper
            import sys
            import os
            cafef_path = os.path.join(os.path.dirname(__file__), 'cafeF')
            if cafef_path not in sys.path:
                sys.path.insert(0, cafef_path)
            
            from cafeF.cafe_scraper import fetch_cafef_history, data_filter
            
            # Kiểm tra ngày mới nhất trong DB để quyết định start_date
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            table_name = symbol.lower()
            
            # Kiểm tra xem table có tồn tại không
            cursor.execute("""
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name=?
            """, (table_name,))
            
            if cursor.fetchone():
                # Table tồn tại, kiểm tra latest_date
                cursor.execute(f"""
                    SELECT MAX(date) FROM {table_name}
                    WHERE symbol = '{symbol}'
                """)
                latest_date_result = cursor.fetchone()
                
                if latest_date_result and latest_date_result[0]:
                    # Có dữ liệu, fetch từ ngày sau latest_date
                    latest_date = datetime.strptime(latest_date_result[0], '%Y-%m-%d')
                    start_date = (latest_date + timedelta(days=1)).strftime('%d/%m/%Y')
                else:
                    # Table rỗng, fetch từ 1 năm trước
                    start_date = "01/01/2025"
            else:
                # Table chưa tồn tại, fetch từ 1 năm trước
                start_date = "01/01/2025"
            
            conn.close()
            
            end_date = date.today().strftime('%d/%m/%Y')
            
            logger.info(f"Fetching {symbol} data from {start_date} to {end_date}")
            df = fetch_cafef_history(symbol, start_date, end_date)
            
            if df.empty:
                logger.error(f"Failed to fetch data for {symbol} from CafeF")
                return False
            
            # Filter và xử lý dữ liệu
            df_filtered = data_filter(df)
            
            # Lưu vào database
            conn = sqlite3.connect(self.db_path)
            try:
                # Tạo bảng nếu chưa có
                table_name = symbol.lower()
                cursor = conn.cursor()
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
                
                # Chuẩn bị dữ liệu
                df_insert = pd.DataFrame({
                    'symbol': symbol,
                    'date': df_filtered['Ngay'].dt.strftime('%Y-%m-%d'),
                    'open': df_filtered['GiaMoCua'],
                    'high': df_filtered['GiaCaoNhat'],
                    'low': df_filtered['GiaThapNhat'],
                    'close': df_filtered['GiaDongCua'],
                    'volume': df_filtered['KhoiLuongKhopLenh'],
                    'change': df_filtered['BienDong']
                })
                
                # Lưu vào database (append để giữ dữ liệu cũ, dùng INSERT OR REPLACE)
                cursor = conn.cursor()
                for _, row in df_insert.iterrows():
                    cursor.execute(f"""
                        INSERT OR REPLACE INTO {table_name} 
                        (symbol, date, open, high, low, close, volume, change)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, tuple(row))
                conn.commit()
                
                logger.info(f"Successfully scraped and saved {len(df_insert)} records for {symbol}")
                return True
                
            finally:
                conn.close()
                
        except Exception as e:
            logger.error(f"Error auto-scraping data for {symbol}: {e}", exc_info=True)
            return False

    def load_portfolio(self, symbol_list):
        """
        Khởi tạo dữ liệu lịch sử cho toàn bộ danh mục
        """
        self.watchlist = symbol_list
        logger.info(f"Initializing portfolio data for: {symbol_list}")
        
        for symbol in symbol_list:
            self.load_history_data(symbol)

    def load_history_data(self, symbol:str):
        """
        Tải dữ liệu lịch sử từ SQLite
        """
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            table_name = symbol.lower()
            
            # Kiểm tra xem bảng có tồn tại không
            cursor.execute("""
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name=?
            """, (table_name,))
            
            if not cursor.fetchone():
                logger.warning(f"Table '{table_name}' not found in database, attempting auto-scrape...")
                conn.close()
                conn = None
                
                # Tự động scrape dữ liệu
                if self._auto_scrape_missing_data(symbol):
                    logger.info(f"Retrying to load data for {symbol} after scraping...")
                    self.load_history_data(symbol)
                else:
                    logger.error(f"Failed to auto-scrape data for {symbol}")
                return
            
            # Kiểm tra ngày mới nhất trong database
            cursor.execute(f"""
                SELECT MAX(date) FROM {table_name}
                WHERE symbol = '{symbol}'
            """)
            latest_date_result = cursor.fetchone()
            
            if latest_date_result and latest_date_result[0]:
                latest_date_str = latest_date_result[0]
                latest_date = datetime.strptime(latest_date_str, '%Y-%m-%d').date()
                
                # Tìm ngày giao dịch gần nhất (bỏ qua thứ 7, chủ nhật)
                last_trading_day = (datetime.now() - timedelta(days=1)).date()
                while last_trading_day.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
                    last_trading_day -= timedelta(days=1)
                
                logger.info(f"{symbol}: Latest date in DB = {latest_date}, Last trading day = {last_trading_day}")
                
                # Nếu dữ liệu cũ hơn ngày giao dịch gần nhất, scrape lại
                if latest_date < last_trading_day:
                    logger.warning(f"{symbol}: Data is outdated (missing {(last_trading_day - latest_date).days} days), updating...")
                    conn.close()
                    conn = None
                    
                    if self._auto_scrape_missing_data(symbol):
                        logger.info(f"Retrying to load data for {symbol} after updating...")
                        self.load_history_data(symbol)
                    else:
                        logger.error(f"Failed to update data for {symbol}")
                    return
            else:
                logger.warning(f"{symbol}: No data found in table, scraping...")
                conn.close()
                conn = None
                
                if self._auto_scrape_missing_data(symbol):
                    logger.info(f"Retrying to load data for {symbol} after scraping...")
                    self.load_history_data(symbol)
                else:
                    logger.error(f"Failed to scrape data for {symbol}")
                return
            
            # Nếu table tồn tại và data mới, tiến hành query
            cutoff_date = (datetime.now() - timedelta(days=365)).strftime('%Y-%m-%d')
            
            query = f"""
                SELECT date, open, high, low, close, volume 
                FROM {table_name} 
                WHERE symbol = '{symbol}' AND date >= '{cutoff_date}'
                ORDER BY date ASC
            """
            
            df = pd.read_sql_query(query, conn)
            
            if df is None or df.empty:
                logger.warning(f"No history data found in DB for {symbol}")
                return

            # 5. Chuẩn hóa dữ liệu (Mapping cột cho khớp logic cũ)
            # Code cũ dùng index là time (datetime), ta cần convert
            
            df.rename(columns={'date': 'time'}, inplace=True)
            df['time'] = pd.to_datetime(df['time'])
            df.set_index('time', inplace=True)
            
            cols_to_float = ['open', 'high', 'low', 'close', 'volume']
            df[cols_to_float] = df[cols_to_float].astype(float)
            price_cols = ['open', 'high', 'low', 'close']
            for col in price_cols:
                # Kiểm tra xem giá trị trung bình có nhỏ hơn 1000 không để tránh nhân nhầm
                # Hoặc nhân trực tiếp các dòng < 1000
                df.loc[df[col] < 1000, col] *= 1000
            # ---------------------

            self._calculate_indicators(df)

            self.data_store[symbol] = df
            logger.info(f"Loaded {len(df)} candles for {symbol} from DB. Last close: {df.iloc[-1]['close']}")
            
        except Exception as e:
            logger.error(f'Error loading history for {symbol} from DB: {e}')
        finally:
            if conn:
                conn.close()

    def _calculate_indicators(self, df):
        """
        Tính toán các chỉ báo kỹ thuật: RSI, Bollinger Bands, MA20, MA50
        """
        if len(df) < 50: 
             return

        # 1. RSI (14)
        df['RSI'] = ta.rsi(df['close'], length=14)
        
        # 2. Bollinger Bands (20, 2)
        bb = ta.bbands(df['close'], length=20, std=2)
        if bb is not None:
            # Gán từng cột từ kết quả bb vào df gốc để giữ tham chiếu
            for col in bb.columns:
                df[col] = bb[col]
        
        # 3. MA20 (Xu hướng ngắn hạn)
        # Bây giờ df vẫn là object gốc, nên MA20 sẽ được lưu lại
        df['MA20'] = ta.sma(df['close'], length=20)
        
        # 4. MA50 (Xu hướng trung hạn)
        df['MA50'] = ta.sma(df['close'], length=50)

    def _check_signals(self, symbol, df, current_price):
        """
        Logic ra quyết định Mua/Bán
        """
        try:
            candle = df.iloc[-1]
            rsi = candle.get('RSI')
            lower_band_col = [c for c in df.columns if c.startswith('BBL_')][0]
            lower_band = candle.get(lower_band_col)
            ma20 = candle.get('MA20')
            #logger.info(f'{candle} {rsi} {lower_band} {ma20}')
            if rsi is None or lower_band is None or ma20 is None: return

            # --- LOGIC GIAO DỊCH ---
            # 1. RSI quá bán (<30)
            is_oversold = rsi < 30
            
            # 2. Giá chạm dải băng dưới (Bắt đáy)
            is_touching_support = current_price <= lower_band
            
            # 3. Bộ lọc xu hướng: Ví dụ chỉ muốn bắt đáy khi 
            # xu hướng ngắn hạn vẫn tốt (giá không cách quá xa MA20 hoặc một logic nào đó)
            # Ở đây ví dụ đơn giản: In ra thông tin MA20 để tham khảo
            
            active_orders = len(self.order_manager.active_orders)
            MAX_POSITIONS = 2

            if is_oversold and is_touching_support:
                logger.info(f"SIGNAL [{symbol}]: Price={current_price}, RSI={rsi:.2f}, BB_Lower={lower_band:.2f}, MA20={ma20:.2f}")
                
                # Ví dụ: Thêm điều kiện lọc (Tùy chọn)
                if current_price < ma20 * 0.9: # Nếu giá rớt quá sâu so với MA20 (10%) thì sợ dao rơi, không bắt
                     logger.warning(f"Price drop too sharp vs MA20, skip buying {symbol}")
                     return

                if active_orders < MAX_POSITIONS:
                    is_already_ordered = any(o['symbol'] == symbol for o in self.order_manager.active_orders.values())
                    if not is_already_ordered:
                        logger.info(f"PLACING BUY ORDER FOR {symbol}")
                        #self.dnse.order(symbol=symbol, side='NB', orderType='LO', price=current_price, quantity=100)
                        
                        # Ghi thông tin order vào CSV
                        order_data = {
                            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                            'symbol': symbol,
                            'side': 'NB',
                            'orderType': 'LO',
                            'price': current_price,
                            'quantity': 100
                        }
                        
                        csv_file = 'orders.csv'
                        file_exists = os.path.isfile(csv_file)
                        
                        try:
                            with open(csv_file, 'a', newline='', encoding='utf-8') as f:
                                writer = csv.DictWriter(f, fieldnames=['timestamp', 'symbol', 'side', 'orderType', 'price', 'quantity'])
                                if not file_exists:
                                    writer.writeheader()
                                writer.writerow(order_data)
                            logger.info(f"Order saved to {csv_file}")
                        except Exception as e:
                            logger.error(f"Failed to save order to CSV: {e}")
                        
                        
                        
        except Exception as e:
            logger.error(f"Error checking signals for {symbol}: {e}")

    def receive_data(self, data):
        try:
            symbol = data.get('symbol')
            session_id = data.get('tradingSessionId', '')
            if session_id in ['TRADING_SESSION_ID_10', 'TRADING_SESSION_ID_30']: return 

            raw_price = data.get('matchPrice')
            if raw_price is None: raw_price = data.get('lastPrice')
            if raw_price is None: return 

            current_price = float(raw_price)
            if current_price < 1000: current_price = current_price * 1000

            if symbol in self.data_store:
                df = self.data_store[symbol]
                last_idx = df.index[-1]
                df.at[last_idx, 'close'] = current_price
                if current_price > df.at[last_idx, 'high']: df.at[last_idx, 'high'] = current_price
                if current_price < df.at[last_idx, 'low']: df.at[last_idx, 'low'] = current_price

                self._calculate_indicators(df)
                if session_id == 'TRADING_SESSION_ID_40':
                    self._check_signals(symbol, df, current_price)
        except Exception as e:
            logger.error(f"Error processing data for {data.get('symbol')}: {e}")
