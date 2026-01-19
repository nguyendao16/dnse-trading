import time
from dotenv import load_dotenv
import os
import logging
from logging.handlers import RotatingFileHandler
from dnse import DNSE
from orders.order_manager import OrderManager
from logic import Logic

load_dotenv()
username = os.getenv("usernameEntrade")
password = os.getenv("password")

logger = logging.getLogger()
logger.setLevel(logging.DEBUG)

file_handler = RotatingFileHandler(
    'trading.log', 
    maxBytes=1024*1024,
    backupCount=3,
    encoding='utf-8'
)
file_handler.setLevel(logging.DEBUG)
file_format = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
file_handler.setFormatter(file_format)

console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_format = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
console_handler.setFormatter(console_format)

logger.addHandler(file_handler)
logger.addHandler(console_handler)

logger = logging.getLogger(__name__)

def main():
    order_manager = None
    dnse = None
    
    try:
        logger.info('SETTING UP...')
        order_manager = OrderManager()
        
        dnse = DNSE(username, password, order_manager)
        order_manager.dnse = dnse
        dnse.trading_setup()

        dnse.start_websocket(on_message_callback=lambda data: data)
        target_topic = "plaintext/quotes/krx/mdds/tick/v1/roundlot/symbol/ACB"
        time.sleep(2)
        dnse.subscribe_market_data(target_topic)
        
        logic = Logic(dnse=dnse, order_manager=order_manager)
        dnse.mqtt_client.on_message = lambda client, userdata, msg: logic.receive_data(
            __import__('json').loads(msg.payload.decode())
        )
        logger.info('THE SETUP IS COMPELETED')
        """dnse.order(symbol='ACB',
                   side='NB',
                   orderType='LO',
                   price=25000,
                   quantity=10
                   )"""
        
        while True:
            time.sleep(1)
        

    except KeyboardInterrupt:
        logger.info('Received Ctrl+C, shutting down gracefully...')
        if dnse:
            try:
                dnse.stop_websocket()
                logger.info('WebSocket stopped')
            except Exception as e:
                logger.error(f'Error stopping websocket: {e}')
        
        if order_manager:
            try:
                order_manager.conn.close()
                logger.info('Database connection closed')
            except Exception as e:
                logger.error(f'Error closing database: {e}')
        
        logger.info('Shutdown complete')
        
    except Exception as e:
        logger.error(f'Unexpected error in main: {e}')
        if dnse:
            try:
                dnse.stop_websocket()
            except:
                pass
        if order_manager:
            try:
                order_manager.conn.close()
            except:
                pass
        raise

if __name__ == '__main__':
    main()