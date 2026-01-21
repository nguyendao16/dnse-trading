import time
from dotenv import load_dotenv
import os
import logging
from logging.handlers import RotatingFileHandler
from dnse import DNSE
from orders.order_manager import OrderManager
from logic import Logic

# --- CẤU HÌNH LOGGING GIỮ NGUYÊN ---
load_dotenv()
username = os.getenv("usernameEntrade")
password = os.getenv("password")

logger = logging.getLogger()
logger.setLevel(logging.DEBUG)

file_handler = RotatingFileHandler('trading.log', maxBytes=1024*1024, backupCount=3, encoding='utf-8')
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))

console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))

logger.addHandler(file_handler)
logger.addHandler(console_handler)
logger = logging.getLogger(__name__)

def main():
    order_manager = None
    dnse = None
    
    try:
        logger.info('--- SETTING UP TRADING BOT ---')
        order_manager = OrderManager()
        dnse = DNSE(username, password, order_manager)
        order_manager.dnse = dnse
        
        dnse.trading_setup()
        logic = Logic(dnse=dnse, order_manager=order_manager, db_path='./cafeF/stock_history.db')

        my_portfolio = [
    'ACB', 'BCM', 'BID', 'CTG', 'DGC', 'FPT', 'GAS', 'GVR', 'HDB', 'HPG',
    'LPB', 'MBB', 'MSN', 'MWG', 'PLX', 'SAB', 'SHB', 'SSB', 'SSI', 'STB',
    'TCB', 'TPB', 'VCB', 'VHM', 'VIB', 'VIC', 'VJC', 'VNM', 'VPB', 'VRE'
]
        
        logger.info('Loading historical data from database...')
        logic.load_portfolio(my_portfolio)

        logger.info('Starting WebSocket...')
        # Pass logic.receive_data directly as callback
        dnse.start_websocket(on_message_callback=logic.receive_data) 
        time.sleep(2)
        
        if not dnse.mqtt_client or not dnse.mqtt_client.is_connected():
            logger.error("WebSocket failed to connect. Exiting...")
            return

        for symbol in my_portfolio:
            topic = f"plaintext/quotes/krx/mdds/stockinfo/v1/roundlot/symbol/{symbol}"
            dnse.subscribe_market_data(topic)
            logger.info(f"Subscribed to {symbol}")
            time.sleep(2)
        
        logger.info('BOT IS RUNNING & READY TO TRADE')
        while True:
            time.sleep(1)

    except KeyboardInterrupt:
        logger.info('Received Ctrl+C, shutting down...')
        if dnse:
            try:
                dnse.stop_websocket()
            except Exception: pass
        if order_manager:
            try:
                order_manager.conn.close()
            except Exception: pass
        logger.info('Shutdown complete')
        
    except Exception as e:
        logger.error(f'Critical error in main: {e}')
        # Cleanup code...
        raise

if __name__ == '__main__':
    main()