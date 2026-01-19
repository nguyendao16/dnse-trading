from dnse import DNSE
from orders.order_manager import OrderManager
import logging

logger = logging.getLogger(__name__)

class Logic:
    def __init__(self, 
                 dnse: DNSE, 
                 order_manager: OrderManager
                ):
        self.dnse = dnse
        self.order_manager = order_manager
        logger.info('Logic initialized')
    
    def receive_data(self, data):
        """Process market data received from websocket"""
        try:
            logger.debug(f'Received market data: {data}')
            pass
        except Exception as e:
            logger.error(f'Error processing market data: {e}')